import dataclasses

import pytest

from chm_converter.config import DEFAULT_CONFIG, REVIT_CONFIG
from chm_converter.md_converter import convert_html_to_markdown


def md(html: str, cfg=DEFAULT_CONFIG) -> str:
    return convert_html_to_markdown(html, cfg=cfg).strip()


def test_heading_levels():  # issue 13
    assert md("<h2>Two</h2><h3>Three</h3>") == "# Two\n\n## Two\n\n### Three"


def test_text_starting_with_a_hash_is_not_a_heading():
    assert md("<p>#Include is a directive</p>") == "#Include is a directive"


def test_line_break_keeps_words_apart():
    assert md("<p>first<br>second</p>").split() == ["first", "second"]


def test_script_link_keeps_its_text():
    assert md('<p>Open the <a href="javascript:x()">Options</a> dialog</p>') == (
        "Open the Options dialog")


def test_sphinx_heading_mark_is_removed():
    assert "¶" not in md('<h1>T<a class="headerlink" href="#t">¶</a></h1>')


def test_table():
    html = ("<table><tr><th>A</th><th>B</th></tr>"
            "<tr><td>one<br>two</td><td><code>x|y</code></td></tr>"
            "<tr><td><ul><li>i</li><li>j</li></ul></td><td><p>p</p><p>q</p></td></tr></table>")
    assert md(html).splitlines() == [
        "| A | B |",
        "| --- | --- |",
        "| one<br>two | `x\\|y` |",
        "| * i<br>* j | p<br>q |",
    ]


def test_table_with_unclosed_cells():
    assert md("<table><tr><th>A<th>B<tr><td>1<td>2</table>").splitlines() == [
        "| A | B |", "| --- | --- |", "| 1 | 2 |"]


def test_table_with_colspan_and_short_row():
    html = ("<table><tr><th colspan=2>AB</th><th>C</th></tr><tr><td>1</td></tr></table>")
    assert md(html).splitlines() == ["| AB |  | C |", "| --- | --- | --- |", "| 1 |  |  |"]


def test_code_in_a_data_table_stays_in_its_cell():
    html = ("<table><tr><th>A</th><th>B</th></tr>"
            "<tr><td><pre>a;\nb;</pre></td><td>x</td></tr></table>")
    assert md(html).splitlines()[-1] == "| `a;`<br>`b;` | x |"


def test_layout_table_becomes_plain_text():
    html = ("<table><tr><td>menu</td><td><h2>T</h2><p>body</p>"
            "<table><tr><th>k</th><th>v</th></tr><tr><td>1</td><td>2</td></tr></table></td></tr></table>")
    out = md(html)
    assert "## T" in out and "| k | v |\n| --- | --- |\n| 1 | 2 |" in out
    assert "---" not in out.replace("| --- | --- |", "")


def test_code_is_not_reformatted():
    code = "#region X  \n\n\n\nint a;<br>int b;\na | b\n--- | ---\n#endregion"
    assert md(f"<pre>\n{code}\n</pre>") == f"```text\n{code.replace('<br>', chr(10))}\n```"


def test_code_with_backticks_gets_a_longer_fence():
    assert md("<pre>```\nx\n```</pre>") == "````text\n```\nx\n```\n````"


def test_code_inside_a_list_item_is_indented():
    assert "  * ```text\n    a\n    b\n    ```" in "  " + md("<ul><li><pre>a\nb</pre></li></ul>")


def test_text_before_code_is_not_glued_to_the_fence():
    assert md("<div>Example:<pre>x</pre>after</div>").split("\n\n") == [
        "Example:", "```text\nx\n```", "after"]


@pytest.mark.parametrize("html, language", [
    ('<pre class="csharp">x</pre>', "csharp"),
    ('<pre class="brush: js">x</pre>', "javascript"),
    ('<pre><code class="language-python">x</code></pre>', "python"),
    ('<div class="highlight-python3 notranslate"><div class="highlight"><pre>x</pre></div></div>',
     "python"),
    ('<pre class="highlights docs">x</pre>', "text"),
])
def test_code_language(html, language):
    assert md(html) == f"```{language}\nx\n```"


def test_revit_page():
    html = """<title>App.Id Property</title>
    <div id="TopicContent"><h1>App<span data-languageSpecificText="cpp=::|nu=."></span>Id</h1>
    <strong>Namespace:</strong> N<br /><strong>Assembly:</strong> A
    <div class="collapsibleAreaRegion"><span class="collapsibleRegionTitle"><img
      class="collapseToggle" src="x.png" />Remarks</span></div>
    <div>It returns <span data-languageSpecificText="vb=Nothing|nu=null"></span>.</div></div>"""
    out = md(html, REVIT_CONFIG)
    assert "# App.Id" in out
    assert "\n## Remarks\n" in out
    assert "It returns null." in out
    assert "N**Assembly" not in out


def test_single_line_break_option_still_works():
    cfg = dataclasses.replace(DEFAULT_CONFIG, single_line_break=True)
    assert md("<p>a</p><p>b</p>", cfg) == "a\nb"
