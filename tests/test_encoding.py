import pytest

from chm_converter.encoding import decode_html, detect_encoding


def page(body: str, charset: str = "") -> str:
    meta = f'<meta http-equiv="Content-Type" content="text/html; charset={charset}">'
    return f"<html><head>{meta if charset else ''}</head><body>{body}</body></html>"


def test_utf8_after_a_long_ascii_start():
    text = page("ascii " * 5000 + "tiếng Việt – “quoted”")
    assert decode_html(text.encode("utf-8")) == text


@pytest.mark.parametrize("charset, codec, body", [
    ("windows-1252", "cp1252", "café – naïve “x”"),
    ("iso-8859-1", "cp1252", "café – naïve “x”"),
    ("shift_jis", "cp932", "設定を変更する①"),
    ("gb2312", "gb18030", "中文帮助文件"),
    ("windows-1251", "cp1251", "Справка"),
    ("windows-1258", "cp1258", "Đà"),
])
def test_declared_charset(charset, codec, body):
    text = page(body, charset)
    assert decode_html(text.encode(codec)) == text


def test_utf8_wins_over_a_wrong_declaration():
    text = page("tiếng Việt", "windows-1252")
    assert decode_html(text.encode("utf-8")) == text


def test_chinese_without_a_declaration():
    text = page("这是一个中文帮助文件，用于测试编码检测。" * 3)
    assert decode_html(text.encode("gbk")) == text


def test_byte_order_marks():
    assert decode_html("é".encode("utf-8-sig")) == "é"
    assert decode_html("é".encode("utf-16")) == "é"


def test_unknown_declaration_is_ignored():
    assert detect_encoding(b'<meta charset="x-nonsense">abc') == "utf-8"
