"""CHM to Markdown converter — command line.

Usage examples
--------------
  chm-converter docs.chm                       # one or more files
  chm-converter docs.chm --output out
  chm-converter --all                          # all CHM in resources/
  chm-converter --all --profile revit          # Revit API docs preset
  chm-converter                                # interactive menu for resources/

From a source checkout, use ``python chm_to_markdown.py`` instead of ``chm-converter``.
"""

import argparse
import asyncio
import os
import sys
import tempfile
from typing import List, Optional

from .config import PROFILES
from .pipeline import process_all_chm_files, process_chm_file

_BANNER = (
    "CHM to Markdown Converter\n"
    "Author : Duong Tran Quang (DTDucas) — baymax.contact@gmail.com\n"
    "GitHub : https://github.com/DTDucas/chm-converter\n"
    "License: MIT\n"
)

RESOURCES_FOLDER = "resources"
EXTRACTED_FOLDER = "extracted"
OUTPUT_FOLDER = "output"


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="chm-converter",
        description="Convert CHM files to Markdown format",
    )
    p.add_argument("files", nargs="*", metavar="FILE",
                   help="CHM files to convert")
    p.add_argument("--single", "-s", metavar="FILE",
                   help="Process a single CHM file (same as giving FILE)")
    p.add_argument("--all", "-a", action="store_true",
                   help=f"Process all CHM files in the {RESOURCES_FOLDER} folder")
    p.add_argument("--output", "-o", metavar="DIR", default=OUTPUT_FOLDER,
                   help=f"Folder for the Markdown files (default: {OUTPUT_FOLDER})")
    p.add_argument("--profile", "-p", choices=list(PROFILES.keys()),
                   default="generic",
                   help="Conversion profile: 'generic' (default) or 'revit'")
    p.add_argument("--keep-html", "-k", action="store_true",
                   help=f"Keep the extracted HTML in {EXTRACTED_FOLDER}/")
    p.add_argument("--workers", "-w", type=int, default=8,
                   help="Worker threads for CPU-bound conversion (default: 8)")
    p.add_argument("--batch-size", "-b", type=int, default=50,
                   help="Files per async batch (default: 50)")
    p.add_argument("--semaphore", type=int, default=20,
                   help="Max concurrent I/O operations (default: 20)")
    p.add_argument("--preserve-structure", action="store_true",
                   help=(
                       "Mirror the CHM's internal folder hierarchy in the output data/ "
                       "directory. Default is to put all pages into a single data/ directory."
                   ))
    p.add_argument("--no-remote-images", action="store_true",
                   help="Do not download images that pages load from the web")
    return p


def _find(chm_path: str) -> Optional[str]:
    for candidate in (chm_path, os.path.join(RESOURCES_FOLDER, chm_path)):
        if os.path.isfile(candidate):
            return candidate
    print(f"CHM file not found: {chm_path}")
    return None


def _choose() -> Optional[List[str]]:
    """Ask which CHM in resources/ to convert. *None* means all of them."""
    names = os.listdir(RESOURCES_FOLDER) if os.path.isdir(RESOURCES_FOLDER) else []
    chm_files = sorted(f for f in names if f.lower().endswith(".chm"))
    if not chm_files:
        print(f"No CHM files found in '{RESOURCES_FOLDER}/'. "
              "Add CHM files there, or run: chm-converter FILE")
        return []

    print("Available CHM files:")
    for i, name in enumerate(chm_files, 1):
        print(f"  {i}. {name}")
    choice = input("\nEnter number to convert, or 'a' for all: ").strip().lower()
    if choice in ("a", "all"):
        return None
    if choice.isdigit() and 1 <= int(choice) <= len(chm_files):
        return [os.path.join(RESOURCES_FOLDER, chm_files[int(choice) - 1])]
    print("Invalid selection.")
    return []


async def _convert(args: argparse.Namespace, html_folder: str) -> bool:
    options = dict(
        cfg=PROFILES[args.profile],
        max_workers=args.workers,
        semaphore_limit=args.semaphore,
        batch_size=args.batch_size,
        keep_html=args.keep_html,
        preserve_structure=args.preserve_structure,
        remote_images=not args.no_remote_images,
    )
    files: Optional[List[str]] = args.files + ([args.single] if args.single else [])
    if args.all:
        files = None
    elif not files:
        files = _choose()

    if files is None:
        if not os.path.isdir(RESOURCES_FOLDER):
            print(f"Folder not found: {RESOURCES_FOLDER}/")
            return False
        return await process_all_chm_files(RESOURCES_FOLDER, html_folder, args.output, **options)

    ok = bool(files)
    for name in files:
        path = _find(name)
        if not path or not await process_chm_file(path, html_folder, args.output, **options):
            ok = False
    return ok


def main(argv: Optional[List[str]] = None) -> int:
    """Run the command line. Returns 0 only when every page was converted."""
    args = _build_parser().parse_args(argv)
    print(_BANNER)
    print(f"Profile: {args.profile}")
    os.makedirs(args.output, exist_ok=True)

    if args.keep_html:
        ok = asyncio.run(_convert(args, EXTRACTED_FOLDER))
    else:
        with tempfile.TemporaryDirectory(prefix="chm-converter-") as html_folder:
            ok = asyncio.run(_convert(args, html_folder))
    print("Done." if ok else "Finished with errors.")
    return 0 if ok else 1


def run() -> None:
    """Console entry point."""
    for stream in (sys.stdout, sys.stderr):
        # A Windows console with a legacy code page cannot print every page title.
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    sys.exit(main())
