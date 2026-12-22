"""The files a CHM contained, and the Markdown file each page becomes.

Links and images are looked up in the archive's own file list instead of being
opened by path, so a page cannot reach files outside the extracted CHM.
"""

import os
import posixpath
import re
from collections import Counter
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote, unquote

_PAGE_EXTENSIONS = (".htm", ".html")
_SCHEME = re.compile(r"[a-z][a-z0-9+.\-]*:", re.IGNORECASE)
# ms-its:docs.chm::/page.htm and mk:@MSITStore:C:\docs.chm::/page.htm
_ITS = re.compile(r"(?:ms-its:|its:|mk:@msitstore:)(?P<chm>.*?)::/*(?P<path>.*)", re.IGNORECASE)


class SourceTree:
    """Case-insensitive view of an extracted CHM."""

    def __init__(self, root: str, name: str = ""):
        self.root = root
        self.name = name
        self._files: Dict[str, str] = {}
        for folder, _, files in os.walk(root):
            for file in files:
                path = os.path.join(folder, file)
                if not os.path.islink(path):
                    rel = os.path.relpath(path, root).replace(os.sep, "/")
                    self._files[rel.casefold()] = rel

    def pages(self) -> List[str]:
        """Return every HTML page, relative to the root, in a stable order."""
        return sorted(f for f in self._files.values() if f.lower().endswith(_PAGE_EXTENSIONS))

    def path(self, rel: str) -> str:
        """Return the absolute path of a file in the tree."""
        return os.path.join(self.root, *rel.split("/"))

    def resolve(self, reference: str, from_page: str) -> Optional[Tuple[str, str]]:
        """Return ``(file, fragment)`` for *reference* as used on *from_page*.

        Returns *None* when it points outside this CHM.
        """
        reference = reference.strip().replace("\\", "/")
        its = _ITS.match(reference)
        if its:
            stem = posixpath.splitext(posixpath.basename(its["chm"]))[0]
            if stem.casefold() != self.name.casefold():
                return None
            reference = "/" + its["path"]
        elif _SCHEME.match(reference) or reference.startswith(("#", "//")):
            return None

        path, _, fragment = reference.partition("#")
        path = path.partition("?")[0]
        if not path:
            return None
        for candidate in (path, unquote(path)):
            if candidate.startswith("/"):
                full = candidate.lstrip("/")
            else:
                full = posixpath.join(posixpath.dirname(from_page), candidate)
            # Extra "../" steps stop at the root, as in a browser.
            full = posixpath.normpath("/" + full).lstrip("/")
            found = self._files.get(full.casefold())
            if found:
                return found, fragment
        return None


class PageMap:
    """Maps each source page to its Markdown file, relative to ``data/``.

    ``preserve_structure=True`` mirrors the CHM folders. Otherwise the output is
    flat: a page keeps its bare file name when no other page shares it, and is
    named after its folder path (``library-index.md``) when one does.
    """

    def __init__(self, tree: SourceTree, preserve_structure: bool = False):
        self._tree = tree
        self.outputs: Dict[str, str] = {}
        pages = tree.pages()
        # Many CHMs keep every page in html/; that folder adds nothing to the output.
        in_html = all(p.lower().startswith("html/") for p in pages)
        stems = {p: posixpath.splitext(p[len("html/"):] if in_html else p)[0] for p in pages}
        shared = Counter(posixpath.basename(s).casefold() for s in stems.values())

        used = set()
        for page, stem in stems.items():
            name = stem
            if not preserve_structure:
                base = posixpath.basename(stem)
                name = base if shared[base.casefold()] == 1 else stem.replace("/", "-")
            unique, n = name, 2
            while unique.casefold() in used:
                unique, n = f"{name}-{n}", n + 1
            used.add(unique.casefold())
            self.outputs[page] = unique + ".md"

    def __len__(self) -> int:
        return len(self.outputs)

    def page_id(self, page: str) -> str:
        """Return the index key of *page*: its output path without ``.md``."""
        return self.outputs[page][:-len(".md")]

    def link(self, href: str, from_page: str) -> Optional[Tuple[str, str]]:
        """Return ``(markdown href, target page id)``, or *None* if not a page here."""
        found = self._tree.resolve(href, from_page)
        if not found or found[0] not in self.outputs:
            return None
        target, fragment = found
        start = posixpath.dirname(self.outputs[from_page]) or "."
        url = quote(posixpath.relpath(self.outputs[target], start))
        if fragment:
            url += "#" + quote(fragment, safe="%/:;,.!$&'*+=@?~-_")
        return url, self.page_id(target)
