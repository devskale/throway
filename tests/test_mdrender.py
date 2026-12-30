"""Tests for throway/mdrender.py (issue: throway-md-render-browser)."""
from throway import mdrender


def r(text, **kw):
    return mdrender.render(text, **kw)


# --- inline ---------------------------------------------------------------

def test_headings_and_title_from_first_h1():
    page = r("# Mein Report\n\nText")
    assert "<h1>Mein Report</h1>" in page
    assert "<title>Mein Report</title>" in page


def test_title_falls_back_to_filename():
    page = r("nur text", title="report.md")
    assert "<title>report.md</title>" in page


def test_bold_italic_code():
    body = r("x **fett** und *kursiv* und `code *hier*` und __dick__")
    assert "<strong>fett</strong>" in body
    assert "<em>kursiv</em>" in body
    assert "<code>code *hier*</code>" in body          # protected
    assert "<strong>dick</strong>" in body


def test_links_and_autolink_and_scheme_guard():
    body = r("[klick](https://example.com) und https://foo.bar/baz und [evil](javascript:alert(1))")
    assert '<a href="https://example.com">klick</a>' in body
    assert '<a href="https://foo.bar/baz">' in body
    assert 'href="javascript:' not in body             # scheme guard
    assert "[evil](javascript:alert(1))" in body       # kept literal


def test_html_escaped():
    body = r("<script>alert(1)</script> & <b>bold</b>")
    assert "<script>" not in body
    assert "&lt;script&gt;" in body
    assert "&amp;" in body


def test_autolink_cannot_break_out_of_href_attribute():
    """P0 regression: quotes in bare URLs must never inject HTML attributes."""
    import re
    body = mdrender.fragment('https://example.com/"onmouseover="alert(1)')
    assert '<a href="https://example.com/">https://example.com/</a>' in body
    assert not any("onmouseover" in tag.lower() for tag in re.findall(r"<[^>]+>", body))

    body_sq = mdrender.fragment("https://example.com/'onclick='alert(1)")
    assert '<a href="https://example.com/">https://example.com/</a>' in body_sq
    assert not any("onclick" in tag.lower() for tag in re.findall(r"<[^>]+>", body_sq))


def test_script_config_escapes_closing_script_tag_and_supports_nonce():
    page = r("# Hi", edit_url="/</script><script>alert(1)</script>",
             raw_url="/x.md?raw=1", csp_nonce="abc123")
    assert '<script nonce="abc123">' in page
    assert "</script><script>alert(1)" not in page
    assert "\\u003c/script>" in page


# --- blocks ---------------------------------------------------------------

def test_lists_nested_and_ordered():
    body = r("- a\n- b\n  - b1\n  - b2\n1. eins\n2. zwei")
    assert "<ul>" in body and "<li>a</li>" in body
    assert "<ul><li>b1</li><li>b2</li></ul>" in body   # nested inside b
    assert "<ol><li>eins</li><li>zwei</li></ol>" in body


def test_table():
    body = r("| Name | Zahl |\n|---|---:|\n| capri | 3 |\n| Extra | Spalte |")
    assert "<table>" in body and "<th>Name</th>" in body and "<th>Zahl</th>" in body
    assert "<td>capri</td>" in body
    assert "<td>Extra</td><td>Spalte</td>" in body     # ragged row padded


def test_fence_escapes_html():
    body = r("```\n<b>not html</b>\n```")
    assert "<pre><code>" in body
    assert "&lt;b&gt;not html&lt;/b&gt;" in body


def test_blockquote_and_hr():
    body = r("> zitiert\n\n---\n\nweiter")
    assert "<blockquote><p>zitiert</p></blockquote>" in body
    assert "<hr>" in body


def test_raw_url_footer():
    page = r("text", raw_url="/throway/x.md?raw=1")
    assert 'href="/throway/x.md?raw=1"' in page
    assert "markdown" in page
