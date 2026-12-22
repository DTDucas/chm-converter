"""Compare converted Markdown with the HTML inside the CHM.

    python tools/check_conversion.py docs.chm [--profile revit] [--preserve-structure]

Prints counts only, never page content, so the result can be shared.
"""

import argparse
import asyncio
import contextlib
import io
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

from bs4 import BeautifulSoup, Comment

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from chm_converter.config import PROFILES  # noqa: E402
from chm_converter.extractor import export_chm_to_htm  # noqa: E402
from chm_converter.pipeline import convert_extracted  # noqa: E402

_WORD = re.compile(r"[^\W_]+")
_FENCED = re.compile(r"(`{3,}).*?\1", re.DOTALL)
_LINK = re.compile(r"(!?)\[(?:[^\[\]]|\[[^\]]*\])*\]\(([^)\s]+)")
_ELSEWHERE = re.compile(r"[a-z][a-z0-9+.\-]*:|#", re.IGNORECASE)
_PAGE = re.compile(r"\.html?(?:[#?].*)?$", re.IGNORECASE)


def source_text(path: Path) -> str:
    """Return the visible text, decoding with BeautifulSoup rather than our own reader."""
    soup = BeautifulSoup(path.read_bytes(), "html.parser")
    for tag in soup(["script", "style", "head", "object"]):
        tag.decompose()
    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()
    return soup.get_text(" ").replace("\xad", "")


def markdown_words(text: str) -> Counter:
    text = re.sub(r"\]\([^)\s]*(?:\s+\"[^\"]*\")?\)", "] ", text)
    text = re.sub(r"\\(?=[^\w\s])", "", text).replace("<br>", " ").replace("\xad", "")
    return Counter(_WORD.findall(text.casefold()))


def check(source: Path, output: Path) -> dict:
    pages = [p for p in source.rglob("*") if p.suffix.lower() in (".htm", ".html")]
    files = list((output / "data").rglob("*.md"))
    wanted, kept, counts = Counter(), Counter(), Counter()
    for page in pages:
        text = source_text(page)
        wanted.update(_WORD.findall(text.casefold()))
        # Some pages really contain this character, e.g. to document it.
        counts["pages with undecodable characters"] -= "\ufffd" in text
    for file in files:
        text = file.read_text("utf-8")
        kept.update(markdown_words(text))
        counts["pages with undecodable characters"] += "\ufffd" in text
        for image, target in _LINK.findall(_FENCED.sub("", text)):
            if _ELSEWHERE.match(target):
                continue
            exists = (file.parent / unquote(target.split("#")[0])).exists()
            if image:
                counts["images"] += 1
                counts["images missing"] += not exists
            elif _PAGE.search(target) or target.split("#")[0].endswith(".md"):
                counts["links to pages"] += 1
                counts["links to pages not found"] += not exists
    lost = sum((wanted - kept).values())
    total = sum(wanted.values())
    return {
        "pages in the CHM": len(pages),
        "pages written": len(files),
        "words kept": f"{100 * (1 - lost / total):.2f}%" if total else "no text",
        **{k: counts[k] for k in ("links to pages", "links to pages not found", "images",
                                  "images missing", "pages with undecodable characters")},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("chm")
    parser.add_argument("--profile", choices=list(PROFILES), default="generic")
    parser.add_argument("--preserve-structure", action="store_true")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="chm-check-") as folder:
        source, output = Path(folder, "source"), Path(folder, "output")
        if not asyncio.run(export_chm_to_htm(args.chm, str(source))):
            return 1
        with contextlib.redirect_stdout(io.StringIO()):
            ok = asyncio.run(convert_extracted(
                str(source), str(output), Path(args.chm).stem, PROFILES[args.profile],
                preserve_structure=args.preserve_structure, remote_images=False))
        report = check(source, output)
    print(f"every page converted: {'yes' if ok else 'NO'}")
    for name, value in report.items():
        print(f"{name}: {value}")
    return 0 if ok and report["pages in the CHM"] == report["pages written"] else 1


if __name__ == "__main__":
    sys.exit(main())
