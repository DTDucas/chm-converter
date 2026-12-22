"""Keeps finished Markdown blocks out of reach of later text clean-up."""

import re
from typing import List

from bs4 import BeautifulSoup
from bs4.element import Tag

_TOKEN = re.compile("\ue000(\\d+)\ue001")


class BlockStore:
    """Replaces elements with a token and puts the finished block back at the end."""

    def __init__(self) -> None:
        self._blocks: List[str] = []

    def replace(self, soup: BeautifulSoup, element: Tag, block: str) -> None:
        """Swap *element* for a paragraph holding a token for *block*."""
        paragraph = soup.new_tag("p")
        paragraph.string = f"\ue000{len(self._blocks)}\ue001"
        self._blocks.append(block)
        element.replace_with(paragraph)

    def restore(self, text: str) -> str:
        """Return *text* with every token replaced by its block.

        A block inside a list item or a quotation keeps that prefix on each line.
        """
        out: List[str] = []
        for line in text.split("\n"):
            end = 0
            for match in _TOKEN.finditer(line):
                prefix = line[end:match.start()]
                first = prefix if prefix.strip() else ""
                rest = re.sub(r"[^\s>]", " ", first)
                block = self._blocks[int(match[1])].split("\n")
                out.append(first + block[0])
                out.extend(rest + b if b else rest.rstrip() for b in block[1:])
                end = match.end()
            if not end or line[end:].strip():
                out.append(line[end:])
        return "\n".join(out)
