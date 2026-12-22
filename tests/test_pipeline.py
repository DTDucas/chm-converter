import json
import re
from urllib.parse import unquote

import pytest

from chm_converter import pipeline
from chm_converter.image_processor import ImageStore
from chm_converter.source_tree import SourceTree

from .helpers import convert, write

PNG = b"\x89PNG\r\n\x1a\n fake"


@pytest.mark.parametrize("preserve", [False, True])
def test_every_page_is_written_and_every_link_works(tmp_path, preserve):
    ok, out = convert(tmp_path, {
        "index.htm": '<title>Home</title><a href="api/index.htm#top">API</a>',
        "api/index.htm": '<title>API [x]</title><a href="../GUIDE/a b.htm">Guide</a>'
                         '<img src="../img/i.png">',
        "guide/a b.htm": '<title>Guide</title><a href="..\\index.htm">Home</a>',
        "img/i.png": PNG,
    }, preserve_structure=preserve)
    assert ok
    files = list((out / "data").rglob("*.md"))
    assert len(files) == 3
    checked = 0
    for file in [*files, out / "core" / "index.md"]:
        for target in re.findall(r"\]\(([^)\s#]+)", file.read_text("utf-8")):
            assert (file.parent / unquote(target)).is_file(), (file.name, target)
            checked += 1
    assert checked == 7


def test_index_files(tmp_path):
    _, out = convert(tmp_path, {"html/a.htm": "<title>Alpha Page</title>"})
    index = json.loads((out / "core" / "file_index.json").read_text("utf-8"))
    assert index == {"a": {"title": "Alpha Page", "filename": "a.md", "version": "docs"}}
    lookup = json.loads((out / "core" / "id_lookup.json").read_text("utf-8"))
    assert lookup["a"]["keywords"] == ["alpha", "page", "alpha page"]


def test_no_pages_is_a_failure(tmp_path):
    assert convert(tmp_path, {"readme.txt": "x"})[0] is False


def test_a_failed_page_is_reported(tmp_path, monkeypatch, capsys):
    real = pipeline.convert_html_to_markdown

    def broken(html, *args):
        if "BOOM" in html:
            raise ValueError("bad page")
        return real(html, *args)

    monkeypatch.setattr(pipeline, "convert_html_to_markdown", broken)
    ok, out = convert(tmp_path, {"a.htm": "BOOM", "b.htm": "fine"})
    assert not ok
    assert (out / "data" / "b.md").is_file()
    assert "1 of 2 pages could not be converted" in capsys.readouterr().out


def test_images_cannot_reach_files_outside_the_chm(tmp_path):
    write(tmp_path, {"private.txt": "SECRET"})
    root = write(tmp_path / "extracted", {"p/page.htm": "x", "p/pic.PNG": PNG})
    store = ImageStore(str(tmp_path / "images"), SourceTree(str(root)), allow_remote=False)
    for src in ("../../private.txt", str(tmp_path / "private.txt"),
                (tmp_path / "private.txt").as_uri(), "https://example.com/a.png"):
        assert store.process(src, "p/page.htm") is None
    assert store.process("PIC.png?x=1", "p/page.htm").endswith(".png")
    assert len(list((tmp_path / "images").iterdir())) == 1
