import pytest

from chm_converter.source_tree import PageMap, SourceTree

from .helpers import write


def tree(tmp_path, *names):
    return SourceTree(str(write(tmp_path, {n: "x" for n in names})), "Docs")


def test_flat_names_never_overwrite_each_other(tmp_path):
    pages = PageMap(tree(tmp_path, "index.htm", "a/Index.htm", "b/index.html", "b/only.htm",
                         "a-index.htm", "b/only.txt"))
    names = [n.casefold() for n in pages.outputs.values()]
    assert len(names) == len(set(names)) == 5
    assert pages.outputs["index.htm"] == "index.md"
    assert pages.outputs["b/index.html"] == "b-index.md"
    assert pages.outputs["b/only.htm"] == "only.md"


def test_htm_and_html_with_the_same_name(tmp_path):
    for keep in (False, True):
        outputs = PageMap(tree(tmp_path, "a.htm", "a.html"), keep).outputs
        assert len(set(outputs.values())) == 2


def test_only_a_common_html_folder_is_left_out(tmp_path):
    assert PageMap(tree(tmp_path / "1", "html/a.htm", "html/x/b.htm"), True).outputs == {
        "html/a.htm": "a.md", "html/x/b.htm": "x/b.md"}
    assert PageMap(tree(tmp_path / "2", "html/a.htm", "guide/b.htm"), True).outputs == {
        "guide/b.htm": "guide/b.md", "html/a.htm": "html/a.md"}


@pytest.mark.parametrize("href, expected", [
    ("other.htm", ("x/other.htm", "")),
    ("OTHER.HTM#Sec", ("x/other.htm", "Sec")),
    ("..\\top page.htm", ("top page.htm", "")),
    ("../top%20page.htm?a=1#b", ("top page.htm", "b")),
    ("/x/other.htm", ("x/other.htm", "")),
    ("../../../../x/other.htm", ("x/other.htm", "")),
    ("ms-its:docs.chm::/x/other.htm#s", ("x/other.htm", "s")),
    ("mk:@MSITStore:C:\\Help\\Docs.chm::/x/other.htm", ("x/other.htm", "")),
    ("ms-its:another.chm::/x/other.htm", None),
    ("https://example.com/x/other.htm", None),
    ("//example.com/other.htm", None),
    ("#here", None),
    ("missing.htm", None),
    ("", None),
])
def test_resolve(tmp_path, href, expected):
    assert tree(tmp_path, "x/page.htm", "x/other.htm", "top page.htm").resolve(
        href, "x/page.htm") == expected


def test_link_is_relative_to_the_output(tmp_path):
    source = tree(tmp_path, "x/page.htm", "y/a b.htm")
    assert PageMap(source).link("../y/a b.htm#s", "x/page.htm") == ("a%20b.md#s", "a b")
    assert PageMap(source, True).link("../y/a b.htm", "x/page.htm") == ("../y/a%20b.md", "y/a b")
