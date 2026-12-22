import asyncio
import gc
import json
import os
import re
from typing import Dict, Optional
from urllib.parse import quote

import aiofiles
from bs4 import BeautifulSoup

from .encoding import read_html
from .html_processor import extract_keywords, extract_page_title
from .source_tree import PageMap, SourceTree


_TITLE_END = re.compile("</title>", re.IGNORECASE)


def _page_title(html: str) -> Optional[str]:
    """Return the page title, parsing only the start of the page when possible."""
    end = _TITLE_END.search(html)
    if end:
        title = extract_page_title(BeautifulSoup(html[:end.end()], "html.parser"))
        if title:
            return title
    return extract_page_title(BeautifulSoup(html, "html.parser"))


async def build_file_dictionary(
    tree: SourceTree,
    pages: PageMap,
    version: Optional[str] = None,
    batch_size: int = 100,
) -> Dict:
    """Return ``{page id: {title, filename, version}}`` for every page.

    Processing is batched to keep memory usage bounded on large CHM files.
    """
    file_list = list(pages.outputs)
    print(f"Building dictionary from {len(file_list)} HTML files...")

    semaphore = asyncio.Semaphore(20)
    file_dictionary: Dict = {}

    async def _process(page: str):
        try:
            async with semaphore:
                html = await read_html(tree.path(page))
            title = _page_title(html) or "Untitled Document"
        except Exception as exc:
            print(f"Error reading {page} for dictionary: {exc}")
            title = "Error Document"
        entry = {"title": title, "filename": pages.outputs[page]}
        if version:
            entry["version"] = version
        return pages.page_id(page), entry

    for i in range(0, len(file_list), batch_size):
        batch = file_list[i: i + batch_size]
        for key, info in await asyncio.gather(*[_process(f) for f in batch]):
            file_dictionary[key] = info
        if (i // batch_size + 1) % 10 == 0:
            gc.collect()

    print(f"Dictionary built: {len(file_dictionary)} entries")
    return file_dictionary


async def create_index_files(
    core_folder: str,
    file_dictionary: Dict,
    version: Optional[str] = None,
) -> None:
    """Write ``file_index.json``, ``id_lookup.json``, and ``index.md`` into *core_folder*."""

    # file_index.json — raw mapping
    index_path = os.path.join(core_folder, "file_index.json")
    async with aiofiles.open(index_path, "w", encoding="utf-8") as f:
        await f.write(json.dumps(file_dictionary, indent=4, ensure_ascii=False))
    print(f"Created file index: {index_path}")

    # id_lookup.json — lowercase keys + extracted keywords
    id_lookup: Dict = {}
    for file_id, info in file_dictionary.items():
        entry = {
            "title": info["title"],
            "filename": info["filename"],
            "keywords": extract_keywords(info["title"]),
        }
        v = version or info.get("version")
        if v:
            entry["version"] = v
        id_lookup[file_id.lower()] = entry

    lookup_path = os.path.join(core_folder, "id_lookup.json")
    async with aiofiles.open(lookup_path, "w", encoding="utf-8") as f:
        await f.write(json.dumps(id_lookup, indent=4, ensure_ascii=False))
    print(f"Created ID lookup: {lookup_path}")

    # index.md — alphabetical navigation
    md_path = os.path.join(core_folder, "index.md")
    sorted_entries = sorted(
        file_dictionary.items(),
        key=lambda x: x[1]["title"].lower(),
    )
    async with aiofiles.open(md_path, "w", encoding="utf-8") as f:
        heading = "# Documentation Index" + (f" — Version {version}" if version else "")
        await f.write(heading + "\n\n")

        first_letters = sorted(
            {e[1]["title"][0].upper() for e in sorted_entries if e[1]["title"]}
        )
        await f.write("## Quick Navigation\n\n")
        await f.write(" | ".join(f"[{lt}](#{lt.lower()})" for lt in first_letters))
        await f.write("\n\n")

        current_letter = None
        for _, info in sorted_entries:
            title = info["title"]
            if not title:
                continue
            letter = title[0].upper()
            if letter != current_letter:
                current_letter = letter
                await f.write(f"\n## {letter}\n<a id='{letter.lower()}'></a>\n\n")
            label = title.replace("[", "\\[").replace("]", "\\]")
            await f.write(f"- [{label}](../data/{quote(info['filename'])})\n")

    print(f"Created index: {md_path}")
