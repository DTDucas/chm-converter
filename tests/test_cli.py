import pytest

from chm_converter import cli, extractor, pipeline

from .helpers import write


@pytest.fixture(autouse=True)
def in_empty_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def fake_extract(files):
    async def _extract(chm_path, folder):
        from pathlib import Path
        write(Path(folder), files)
        return True
    return _extract


def test_converts_a_file(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "export_chm_to_htm", fake_extract({"a.htm": "<h1>A</h1>"}))
    write(tmp_path, {"docs.chm": "x", "extracted/mine/keep.txt": "x"})
    assert cli.main(["docs.chm", "--output", "out"]) == 0
    assert (tmp_path / "out" / "docs" / "data" / "a.md").is_file()
    assert (tmp_path / "extracted" / "mine" / "keep.txt").is_file()


def test_keep_html(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "export_chm_to_htm", fake_extract({"a.htm": "<h1>A</h1>"}))
    write(tmp_path, {"docs.chm": "x"})
    assert cli.main(["--single", "docs.chm", "--keep-html"]) == 0
    assert (tmp_path / "extracted" / "docs" / "a.htm").is_file()


def test_missing_7zip_is_an_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(extractor, "_find_7zip", lambda: None)
    write(tmp_path, {"docs.chm": "x"})
    assert cli.main(["docs.chm"]) == 1
    assert "not found" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [["missing.chm"], ["--all"], []])
def test_nothing_to_convert_is_an_error(argv):
    assert cli.main(argv) == 1
