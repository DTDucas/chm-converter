import asyncio
import gc
import os
import posixpath
import shutil
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import Dict, List, Optional

import aiofiles

from .config import ConversionConfig, DEFAULT_CONFIG
from .encoding import read_html
from .extractor import export_chm_to_htm
from .image_processor import ImageStore
from .indexer import build_file_dictionary, create_index_files
from .md_converter import convert_html_to_markdown
from .source_tree import PageMap, SourceTree


# ---------------------------------------------------------------------------
# Single-file conversion
# ---------------------------------------------------------------------------

class _PageConverter:
    """Converts one page, with links and images resolved against the whole CHM."""

    def __init__(
        self,
        pages: PageMap,
        titles: Dict,
        images: ImageStore,
        version: str,
        cfg: ConversionConfig,
    ):
        self._pages = pages
        self._titles = titles
        self._images = images
        self._version = version
        self._cfg = cfg

    def __call__(self, page: str, html: str) -> str:
        return convert_html_to_markdown(
            html,
            self._version,
            self._cfg,
            partial(self._link, page),
            partial(self._image, page),
        )

    def _link(self, page: str, href: str):
        found = self._pages.link(href, page)
        if not found:
            return None
        url, target = found
        return url, self._titles.get(target, {}).get("title")

    def _image(self, page: str, src: str) -> Optional[str]:
        try:
            filename = self._images.process(src, page)
        except Exception as exc:
            print(f"Error processing image '{src}': {exc}")
            return None
        if not filename:
            return None
        folder = posixpath.join("data", posixpath.dirname(self._pages.outputs[page]))
        return posixpath.relpath(posixpath.join("images", filename), folder)


# ---------------------------------------------------------------------------
# Batch conversion
# ---------------------------------------------------------------------------

async def convert_extracted(
    input_folder: str,
    output_folder: str,
    version: str,
    cfg: ConversionConfig = DEFAULT_CONFIG,
    max_workers: int = 4,
    semaphore_limit: int = 20,
    batch_size: int = 10,
    preserve_structure: bool = False,
    remote_images: bool = True,
) -> bool:
    """Convert an already extracted CHM. Returns *True* if every page was converted."""
    data_folder = os.path.join(output_folder, "data")
    core_folder = os.path.join(output_folder, "core")

    tree = SourceTree(input_folder, version)
    pages = PageMap(tree, preserve_structure)
    total = len(pages)
    if not total:
        print(f"No HTML files found in: {input_folder}")
        return False
    for folder in (data_folder, core_folder):
        os.makedirs(folder, exist_ok=True)

    titles = await build_file_dictionary(tree, pages, version)
    images = ImageStore(
        os.path.join(output_folder, "images"), tree, allow_remote=remote_images
    )
    convert = _PageConverter(pages, titles, images, version, cfg)
    failed: List[str] = []

    print(f"Converting {total} HTML files to Markdown...")
    loop = asyncio.get_running_loop()
    semaphore = asyncio.Semaphore(semaphore_limit)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:

        async def _process(page: str) -> None:
            output_path = os.path.join(data_folder, *pages.outputs[page].split("/"))
            try:
                async with semaphore:
                    html = await read_html(tree.path(page))
                markdown = await loop.run_in_executor(executor, convert, page, html)
                os.makedirs(os.path.dirname(output_path), exist_ok=True)
                async with semaphore:
                    async with aiofiles.open(output_path, "w", encoding="utf-8") as f:
                        await f.write(markdown)
            except Exception as exc:
                failed.append(page)
                print(f"Error converting {page}: {exc}")

        queue = list(pages.outputs)
        for i in range(0, total, batch_size):
            batch = queue[i: i + batch_size]
            await asyncio.gather(*[_process(page) for page in batch])
            batch_no = i // batch_size + 1
            remaining = total - min(i + batch_size, total)
            print(f"Batch {batch_no}: {len(batch)} files processed. {remaining} remaining.")
            if batch_no % 50 == 0:
                gc.collect()

    await create_index_files(core_folder, titles, version)
    if failed:
        print(f"{len(failed)} of {total} pages could not be converted.")
    return not failed


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def process_chm_file(
    chm_file_path: str,
    base_input_folder: str,
    base_output_folder: str,
    cfg: ConversionConfig = DEFAULT_CONFIG,
    max_workers: int = 4,
    semaphore_limit: int = 20,
    batch_size: int = 10,
    keep_html: bool = False,
    preserve_structure: bool = False,
    remote_images: bool = True,
) -> bool:
    """Extract *chm_file_path*, convert to Markdown, write to *base_output_folder*.

    Args:
        keep_html:          Retain the extracted HTML tree after conversion.
        preserve_structure: Mirror the CHM's internal folder hierarchy in the
                            output ``data/`` directory.  Default is flat output.
        remote_images:      Download images that pages load from the web.

    Returns *True* when every page was converted.
    """
    version = os.path.splitext(os.path.basename(chm_file_path))[0]
    print(f"\n=== Processing {version} ===")

    input_folder = os.path.join(base_input_folder, version)
    output_folder = os.path.join(base_output_folder, version)
    os.makedirs(output_folder, exist_ok=True)

    print(f"Extracting {chm_file_path} -> {input_folder}")
    if not await export_chm_to_htm(chm_file_path, input_folder):
        print(f"Extraction failed for {chm_file_path}. Skipping.")
        return False

    ok = await convert_extracted(
        input_folder,
        output_folder,
        version,
        cfg,
        max_workers,
        semaphore_limit,
        batch_size,
        preserve_structure,
        remote_images,
    )

    if not keep_html:
        # Remove entire extraction folder — output is written to base_output_folder
        shutil.rmtree(input_folder, ignore_errors=True)

    print(f"=== {'Completed' if ok else 'Finished with errors:'} {version} ===")
    return ok


async def process_all_chm_files(
    resources_folder: str,
    base_input_folder: str,
    base_output_folder: str,
    cfg: ConversionConfig = DEFAULT_CONFIG,
    max_workers: int = 8,
    semaphore_limit: int = 20,
    batch_size: int = 50,
    keep_html: bool = False,
    preserve_structure: bool = False,
    remote_images: bool = True,
) -> bool:
    """Process every CHM file in *resources_folder*. Returns *True* if all succeeded."""
    chm_files = [
        os.path.join(resources_folder, f)
        for f in os.listdir(resources_folder)
        if f.lower().endswith(".chm")
    ]
    if not chm_files:
        print(f"No CHM files found in {resources_folder}.")
        return False

    print(f"Found {len(chm_files)} CHM file(s) to process.")
    results = []
    for chm_file in chm_files:
        ok = await process_chm_file(
            chm_file,
            base_input_folder,
            base_output_folder,
            cfg,
            max_workers,
            semaphore_limit,
            batch_size,
            keep_html,
            preserve_structure,
            remote_images,
        )
        results.append((chm_file, ok))

    success = sum(1 for _, ok in results if ok)
    print(f"\n=== Summary: {success}/{len(chm_files)} succeeded ===")
    for chm_file, ok in results:
        if not ok:
            print(f"  FAILED: {os.path.basename(chm_file)}")
    return success == len(chm_files)
