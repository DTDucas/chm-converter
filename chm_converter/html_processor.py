import re
from typing import Callable, Optional, Tuple

from bs4 import BeautifulSoup
from bs4.element import Tag

from .blocks import BlockStore
from .config import ConversionConfig


def extract_page_title(soup: BeautifulSoup) -> Optional[str]:
    """Return the best available page title from *soup*, or *None*."""
    tag = soup.find("title")
    if tag and tag.string:
        return tag.string.strip()
    for level in range(1, 7):
        heading = soup.find(f"h{level}")
        if heading:
            text = heading.get_text(strip=True)
            if text:
                return text
    return None


def extract_keywords(title: Optional[str]) -> list:
    """Return a list of significant words from *title* for search indexing."""
    if not title:
        return []
    stopwords = {
        "a", "an", "the", "and", "or", "of", "to", "in",
        "for", "with", "on", "at", "by", "is", "are", "was", "were",
    }
    words = re.findall(r"\b\w+\b", title.lower())
    keywords = [w for w in words if w not in stopwords and len(w) > 2]
    if title.lower() not in keywords:
        keywords.append(title.lower())
    return keywords


def remove_unwanted_elements(soup: BeautifulSoup, cfg: ConversionConfig) -> BeautifulSoup:
    """Strip the tags, classes and IDs listed in *cfg*."""
    for tag_name in cfg.tags_to_remove:
        for el in soup.find_all(tag_name):
            el.decompose()

    if cfg.classes_to_remove:
        for el in soup.find_all(
            lambda t: t.has_attr("class")
            and any(c in t.get("class") for c in cfg.classes_to_remove)
        ):
            el.decompose()

    for elem_id in cfg.ids_to_remove:
        for el in soup.find_all(id=elem_id):
            el.decompose()

    # A script link cannot work in Markdown, but its text may be part of a sentence
    for a in soup.find_all("a", href=lambda h: h and "javascript:" in str(h).lower()):
        a.unwrap()

    return soup


def fill_language_text(soup: BeautifulSoup) -> None:
    """Fill in words that .NET help pages (Sandcastle) add with a script.

    ``<span data-languageSpecificText="vb=Nothing|nu=null"></span>`` is empty until
    the viewer runs. Uses the C# text, else the language-neutral one.
    """
    for span in soup.find_all(attrs={"data-languagespecifictext": True}):
        pairs = (p.partition("=") for p in span["data-languagespecifictext"].split("|"))
        values = {key: value for key, _, value in pairs}
        if not span.get_text(strip=True):
            span.string = values.get("cs", values.get("nu", ""))


def promote_headings(soup: BeautifulSoup, cfg: ConversionConfig) -> None:
    """Turn elements styled as section titles into real headings."""
    for name, level in cfg.heading_classes.items():
        for el in soup.find_all(class_=name):
            el.name = f"h{level}"


def update_links(
    soup: BeautifulSoup,
    resolve_link: Callable[[str], Optional[Tuple[str, Optional[str]]]],
) -> None:
    """Point links between pages at the Markdown files.

    *resolve_link* takes an href and returns ``(new href, title)``, or *None* to
    leave the link as written.
    """
    for a in soup.find_all("a", href=True):
        if a["href"] == "#PageHeader":
            a.decompose()
            continue
        resolved = resolve_link(a["href"])
        if resolved:
            a["href"], title = resolved
            if title:
                a["title"] = title


def update_images(soup: BeautifulSoup, resolve_image: Callable[[str], Optional[str]]) -> None:
    """Point ``<img>`` tags at the stored copies.

    *resolve_image* takes a src and returns the new one, or *None* to leave the
    image as written.
    """
    for img in soup.find_all("img", src=True):
        resolved = resolve_image(img["src"])
        if resolved:
            img["src"] = resolved


_LANGUAGES = {
    "csharp": "csharp", "cs": "csharp", "c#": "csharp",
    "vb": "vb", "vbnet": "vb", "visualbasic": "vb",
    "c": "c", "cpp": "cpp", "c++": "cpp",
    "fsharp": "fsharp", "fs": "fsharp",
    "xml": "xml", "html": "xml",
    "json": "json",
    "python": "python", "python3": "python", "py": "python", "pycon": "python", "pycon3": "python",
    "java": "java",
    "javascript": "javascript", "js": "javascript",
    "typescript": "typescript", "ts": "typescript",
    "bash": "bash", "shell": "bash", "sh": "bash", "console": "bash",
    "sql": "sql",
}
_LANGUAGE_CLASS = re.compile(r"(?:language|lang|highlight|brush)[-:](.+)")


def detect_language(pre: Tag) -> str:
    """Return the fenced-code language for *pre*, or ``"text"``.

    Reads the classes of the block and its ``<code>`` child, then prefixed classes
    such as ``highlight-python3`` on the two elements around it.
    """
    code = pre.find("code")
    for el in filter(None, (pre, code)):
        for name in el.get("class") or []:
            match = _LANGUAGE_CLASS.fullmatch(name.lower())
            language = _LANGUAGES.get(match[1] if match else name.lower())
            if language:
                return language
    for el in list(pre.parents)[:2]:
        for name in el.get("class") or []:
            match = _LANGUAGE_CLASS.fullmatch(name.lower())
            if match and match[1] in _LANGUAGES:
                return _LANGUAGES[match[1]]
    return "text"


def _fence(element: Tag, language: str) -> str:
    for br in element.find_all("br"):
        br.replace_with("\n")
    code = element.get_text().replace("\r\n", "\n").strip("\n")
    longest = max((len(run) for run in re.findall(r"`+", code)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{language}\n{code}\n{fence}"


def replace_code_snippets(
    soup: BeautifulSoup,
    cfg: ConversionConfig,
    blocks: BlockStore,
) -> None:
    """Move code blocks into *blocks* as fenced Markdown.

    Two passes:
      1. Named divs from ``cfg.code_div_lang_map`` (e.g. Revit viewer divs).
      2. Every other ``<pre>``, with the language read from class names.
    """
    for div_id, language in cfg.code_div_lang_map.items():
        for div in soup.find_all("div", id=div_id):
            blocks.replace(soup, div, _fence(div.find("pre") or div, language))
    for pre in soup.find_all("pre"):
        if pre.get_text(strip=True):
            blocks.replace(soup, pre, _fence(pre, detect_language(pre)))
        else:
            pre.unwrap()
