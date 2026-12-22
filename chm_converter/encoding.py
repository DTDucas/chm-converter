"""Turn the bytes of a help page into text."""

import asyncio
import codecs
import re
from typing import Optional

import chardet

_BOMS = (
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)
_DECLARED = re.compile(rb"""(?:charset|encoding)\s*=\s*["']?\s*([\w:.\-]+)""", re.IGNORECASE)
_NON_ASCII = re.compile(rb"[\x80-\xff]")

# Pages declare the narrow name but use the Windows superset, as browsers assume.
_SUPERSETS = {
    "ascii": "cp1252",
    "iso8859-1": "cp1252",
    "gb2312": "gb18030",
    "gbk": "gb18030",
    "shift_jis": "cp932",
    "euc_kr": "cp949",
    "big5": "cp950",
}
_CJK = {"gb18030", "cp932", "cp949", "cp950", "euc_jp", "johab"}


def _codec(name: Optional[str]) -> Optional[str]:
    """Return the Python codec to use for charset *name*, or *None* if unknown."""
    if not name:
        return None
    try:
        codec = codecs.lookup(name).name
    except LookupError:
        return None
    return _SUPERSETS.get(codec, codec)


def _decodes(raw: bytes, codec: str) -> bool:
    try:
        raw.decode(codec)
        return True
    except (UnicodeDecodeError, LookupError):
        return False


def detect_encoding(raw: bytes) -> str:
    """Return the encoding of an HTML page.

    Order: byte-order mark, valid UTF-8, the declared charset, then detection.
    """
    for bom, name in _BOMS:
        if raw.startswith(bom):
            return name

    match = _DECLARED.search(raw[:4096])
    declared = _codec(match[1].decode("ascii", "ignore")) if match else None
    if declared and declared.startswith(("utf-16", "utf-32")):
        declared = None  # the declaration was readable as ASCII, so this is wrong

    first = _NON_ASCII.search(raw)
    if not first:
        return declared or "utf-8"
    if _decodes(raw, "utf-8"):
        return "utf-8"

    # Detect from the first non-ASCII byte: a long ASCII start says nothing.
    guess = chardet.detect(raw[first.start():first.start() + 20_000])
    detected, confidence = _codec(guess.get("encoding")), guess.get("confidence") or 0
    likely = [detected] if detected and confidence >= 0.7 else []

    if declared is None:
        candidates = likely + ["gb18030"]
    elif declared == "cp1252" and detected in _CJK and confidence >= 0.9:
        candidates = likely + [declared]  # CJK pages are often mislabelled as Western
    else:
        candidates = [declared] + likely
    for codec in candidates:
        if _decodes(raw, codec):
            return codec
    return declared or detected or "cp1252"


def decode_html(raw: bytes) -> str:
    """Decode an HTML page; undecodable bytes become U+FFFD."""
    return raw.decode(detect_encoding(raw), errors="replace")


async def read_html(path: str) -> str:
    """Read and decode the HTML page at *path*."""
    def _read() -> str:
        with open(path, "rb") as f:
            return decode_html(f.read())
    return await asyncio.to_thread(_read)
