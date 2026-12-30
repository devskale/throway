"""1.85.1 — attacks from the 2026-12-30 review, kept as tests.

- uploaded HTML never runs in our origin, not even with an account
- no upload may occupy the process: patterns stay linear
- a code span cannot break out of a markdown link's href
"""
import re
import time

import pytest
from conftest import Server, multipart

from throway import comments, guard, htmlscan, mdrender, og

BROWSER = {"User-Agent": "Mozilla/5.0 Chrome/140 Safari/537.36", "Accept": "text/html"}
N = 1_000_000


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(tmp_path_factory.mktemp("sec"), env_extra={
        "THROWAWAY_RETAIN_TOKEN": "rt", "THROWAWAY_ADMIN_TOKEN": "adm"})
    yield s
    s.stop()


def test_dir_html_with_identity_never_gets_our_origin(srv):
    body, ct = multipart([("index.html", b"<html><body>x</body></html>", "text/html"),
                          ("p.html", b"<html><body>x</body></html>", "text/html")])
    st, _ = srv.jpost("/?dir=1&name=sec-own", data=body,
                      headers={"Content-Type": ct, "Authorization": "Bearer rt"})
    assert st in (200, 201)
    for path in ("/d/sec-own", "/d/sec-own/p.html", "/d/sec-own/p.html?raw=1"):
        for ua in (BROWSER, {"User-Agent": "Twitterbot/1.0"}, {"User-Agent": "curl/8"}):
            st, hd, got = srv.get(path, headers=ua)
            hd = {k.lower(): v for k, v in dict(hd).items()}
            if st != 200 or "text/html" not in hd["content-type"]:
                continue
            csp = hd["content-security-policy"]
            assert csp.startswith("sandbox ") and "allow-same-origin" not in csp, (path, ua)


def test_security_headers_sandbox_every_html_scope():
    for ct in ("text/html", "text/html; charset=utf-8", "application/xhtml+xml"):
        for scope in ("single", "bundle", "dir"):
            csp = guard.security_headers(ct, scope=scope)["Content-Security-Policy"]
            assert csp.startswith("sandbox ") and "allow-same-origin" not in csp


def _html(d):
    guard.check_html_abuse(d, "text/html")
    og.has_card(d), og.page_title(d), og.page_description(d), og.inject(d, "x")
    comments.inject_client(d, "/t")
    htmlscan.first_tag_end("head", d)


def _md(d):
    mdrender.render(d.decode(), og={"url": "u"})


HTML_CASES = [b"<form ", b"<input ", b"<meta ", b"<meta http-equiv=refresh ", b"<meta content='url= ",
              b"<meta name=description ", b"<title>", b"<title ", b"<head ", b"<html ", b"</body ",
              b"name=description ", b"http-equiv = "]
MD_CASES = [b"[", b"[a](", b"![", b"](", b"[a]([", b"[a](/x) ", b"`a ", b"*a ", b"**a", b"_a", b"http://.",
            b"|", b"> a\n", b"- a\n  b\n", b"- a\n    1. b\n", b"\n", b"a\n"]


@pytest.mark.parametrize("unit,fn", [(u, _html) for u in HTML_CASES] + [(u, _md) for u in MD_CASES],
                         ids=lambda v: repr(v)[:30] if isinstance(v, bytes) else v.__name__)
def test_hostile_repetition_stays_linear(unit, fn):
    data = unit * (N // len(unit))
    if unit == b"<meta http-equiv=refresh ":
        data = b"<meta " + data
    t = time.process_time()
    fn(data)
    assert time.process_time() - t < 12      # quadratic would take minutes to hours


def test_markdown_shapes_that_exploded():
    t = time.process_time()
    mdrender.render("|a|\n" + " " * 20000 + "-|x\n")                  # separator pattern was cubic
    out = mdrender.render("|" * 20000 + "\n|-|\n" + "|x|\n" * 20000)  # columns x rows
    assert len(out) < 5_000_000
    mdrender.render("\n".join("  " * i + "- a" for i in range(3000)))  # nesting depth
    assert time.process_time() - t < 12


def test_guard_still_blocks_what_it_blocked():
    bad = [b"<form method=post action='https://evil.example/x'>", b"<FORM ACTION = https://evil.example>",
           b"<input name=p type=\"password\">",
           b"<meta http-equiv='refresh' content='0;url=https://evil.example'>",
           b"<meta content=\"0; URL=https://evil.example\" http-equiv=refresh>",
           b"<meta content=\"0; url='https://evil.example'\" http-equiv=refresh>"]
    for doc in bad:
        assert guard.check_html_abuse(b"<html>" + doc, "text/html"), doc
    for doc in (b"<form action='/x'><input type=text>", b"<meta http-equiv=refresh content='5'>",
                b"<meta property=og:url content='https://a.example'>"):
        assert guard.check_html_abuse(doc, "text/html") is None, doc


def test_code_span_cannot_leave_a_link_attribute():
    for md in ('[x](/`"onmouseover="alert(1)"y`)', '[x](/`" onfocus="alert(1)" autofocus="`)',
               '[x](/\x000\x00)`" onclick="alert(1)`'):
        tags = re.findall(r"<[^>]*>", mdrender.fragment(md))
        assert not any("on" in t and "alert" in t for t in tags), tags
    assert mdrender.fragment("[u](/a_b_c?x=1&y=2)") == '<p><a href="/a_b_c?x=1&amp;y=2">u</a></p>'
    assert mdrender.fragment("[**b** `c`](https://a.example/)") == (
        '<p><a href="https://a.example/"><strong>b</strong> <code>c</code></a></p>')
    assert "javascript" in mdrender.fragment("[a](javascript:alert(1))")
    assert "<a" not in mdrender.fragment("[a](javascript:alert(1))")
