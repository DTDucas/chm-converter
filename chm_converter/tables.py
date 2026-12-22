"""HTML tables to Markdown tables."""

from typing import Callable, List

from bs4 import BeautifulSoup
from bs4.element import Tag

from .blocks import BlockStore

_HEADINGS = ["h1", "h2", "h3", "h4", "h5", "h6"]


def _rows(table: Tag) -> List[Tag]:
    return [r for r in table.find_all("tr") if r.find_parent("table") is table]


def _cells(row: Tag) -> List[Tag]:
    return [c for c in row.find_all(["td", "th"]) if c.find_parent("tr") is row]


def _span(cell: Tag) -> int:
    value = str(cell.get("colspan", "1")).strip()
    return min(int(value), 50) if value.isdigit() and int(value) > 0 else 1


def _is_layout(table: Tag, rows: List[List[Tag]]) -> bool:
    """Tell a table that only positions content from one that holds data."""
    if max((len(r) for r in rows), default=0) <= 1:
        return True
    if table.find(["table", *_HEADINGS]):
        return True
    return table.find("th") is None and table.find("pre") is not None


def _unwrap(table: Tag, rows: List[Tag]) -> None:
    for row in rows:
        for cell in _cells(row):
            cell.name = "div"
        row.name = "div"
    for part in table.find_all(["thead", "tbody", "tfoot", "caption"]):
        if part.find_parent("table") is table:
            part.name = "div"
    table.name = "div"


def _cell_text(soup: BeautifulSoup, cell: Tag, render: Callable[[str], str]) -> str:
    for pre in cell.find_all("pre"):
        lines = soup.new_tag("div")
        for line in pre.get_text().strip("\n").splitlines():
            code = soup.new_tag("code")
            code.string = line
            lines.append(code)
            lines.append(soup.new_tag("br"))
        pre.replace_with(lines)
    parts = [p.strip() for p in render(cell.decode_contents()).splitlines()]
    return "<br>".join(p for p in parts if p).replace("|", "\\|")


def render_tables(soup: BeautifulSoup, blocks: BlockStore, render: Callable[[str], str]) -> None:
    """Replace data tables by Markdown tables and layout tables by plain blocks.

    *render* converts the HTML inside one cell to Markdown.
    """
    for table in soup.find_all("table"):
        rows = _rows(table)
        cells = [_cells(r) for r in rows]
        if _is_layout(table, cells):
            _unwrap(table, rows)
            continue

        # Old pages often leave cells and rows unclosed, which nests them inside each
        # other. Taking them out last to first gives each cell only its own content.
        for row in reversed(cells):
            for cell in reversed(row):
                cell.extract()

        caption = table.find("caption")
        if caption:
            caption.name = "p"
            table.insert_before(caption.extract())

        grid = []
        for row in cells:
            line: List[str] = []
            for cell in row:
                line.append(_cell_text(soup, cell, render))
                line.extend([""] * (_span(cell) - 1))
            if any(line):
                grid.append(line)
        if not grid:
            table.decompose()
            continue
        width = max(len(r) for r in grid)
        lines = ["| " + " | ".join(r + [""] * (width - len(r))) + " |" for r in grid]
        lines.insert(1, "|" + " --- |" * width)
        blocks.replace(soup, table, "\n".join(lines))
