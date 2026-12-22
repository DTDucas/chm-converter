import re
from typing import Callable, Optional, Tuple

import html2text
from bs4 import BeautifulSoup

from .blocks import BlockStore
from .config import ConversionConfig, DEFAULT_CONFIG
from .html_processor import (
    extract_page_title,
    fill_language_text,
    promote_headings,
    remove_unwanted_elements,
    replace_code_snippets,
    update_images,
    update_links,
)
from .tables import render_tables


def _render(html: str, cfg: ConversionConfig) -> str:
    h = html2text.HTML2Text()
    h.body_width = cfg.body_width
    h.ignore_links = cfg.ignore_links
    h.ignore_images = cfg.ignore_images
    h.ignore_tables = cfg.ignore_tables
    h.single_line_break = cfg.single_line_break
    h.unicode_snob = cfg.unicode_snob
    return h.handle(html)


def clean_markdown_formatting(text: str, cfg: ConversionConfig = DEFAULT_CONFIG) -> str:
    """Apply generic cleanup then any profile-specific patterns from *cfg*."""
    # Collapse duplicate horizontal rules
    text = re.sub(r"---\s*---", "---", text)
    for pattern, replacement in cfg.cleanup_patterns:
        text = re.sub(pattern, replacement, text)
    # Collapse 3+ line breaks to 2, counting lines that hold only spaces
    return re.sub(r"\n(?:[ \t]*\n){2,}", "\n\n", text)


def convert_html_to_markdown(
    html_content: str,
    version: Optional[str] = None,
    cfg: ConversionConfig = DEFAULT_CONFIG,
    resolve_link: Optional[Callable[[str], Optional[Tuple[str, Optional[str]]]]] = None,
    resolve_image: Optional[Callable[[str], Optional[str]]] = None,
) -> str:
    """Convert one HTML page to Markdown using *cfg* for cleanup rules.

    Args:
        version:       Shown in brackets after the page title.
        resolve_link:  See :func:`~chm_converter.html_processor.update_links`.
        resolve_image: See :func:`~chm_converter.html_processor.update_images`.
    """
    soup = BeautifulSoup(html_content, "html.parser")
    fill_language_text(soup)
    remove_unwanted_elements(soup, cfg)
    title = extract_page_title(soup)
    promote_headings(soup, cfg)
    if resolve_link:
        update_links(soup, resolve_link)
    if resolve_image:
        update_images(soup, resolve_image)

    # Tables and code are finished here and put back after the text cleanup,
    # which would otherwise rewrite their contents.
    blocks = BlockStore()
    if not cfg.ignore_tables:
        render_tables(soup, blocks, lambda html: _render(html, cfg))
    replace_code_snippets(soup, cfg, blocks)

    markdown = _render(str(soup), cfg)
    if title:
        heading = f"# {title} ({version})\n\n" if version else f"# {title}\n\n"
        markdown = heading + markdown
    return blocks.restore(clean_markdown_formatting(markdown, cfg))
