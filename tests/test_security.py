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


# --- 1.86.0: our own pages, login brake, URL import ---------------------------

def _hd(res):
    return {k.lower(): v for k, v in dict(res[1]).items()}


def test_own_pages_have_a_nonce_csp_and_cannot_be_framed(srv):
    fid = srv.upload_raw(b"# hi", name="a.md")[1]["id"]
    srv.jpost("/?dir=1&name=sec-page", headers={"User-Agent": "curl/8"})
    seen = set()
    for path in ("/", "/browse", "/admin", "/d", "/d/sec-page", "/pics", "/help", "/help/files",
                 "/copy_for_agents", f"/{fid}", f"/{fid}?edit=1", "/nope-nope"):
        res = srv.get(path, headers=BROWSER)
        csp = _hd(res)["content-security-policy"]
        assert "frame-ancestors 'none'" in csp and "default-src 'none'" in csp, path
        script_src = re.search(r"script-src ([^;]*)", csp).group(1)
        assert "unsafe" not in script_src and "http" not in script_src, path
        nonce = re.search(r"'nonce-([^']+)'", script_src).group(1)
        assert nonce not in seen
        seen.add(nonce)
        page = res[2].decode()
        for attrs in re.findall(r"<script([^>]*)>", page):
            assert "src=" in attrs or "application/" in attrs or nonce in attrs, (path, attrs)
        assert not re.search(r"<[a-z][^>]*\son[a-z]+=", page), path
        assert "strict-transport-security" in _hd(res)


def test_only_gallery_embeds_may_be_framed(srv):
    gid = srv.jpost("/pics?create=1&name=sec-gal", headers={"User-Agent": "curl/8"})[1]["id"]
    assert "frame-ancestors" not in _hd(srv.get(f"/pics/g/{gid}?embed=1", headers=BROWSER))["content-security-policy"]
    for path in (f"/pics/g/{gid}", "/admin?embed=1", "/pics?embed=1"):
        assert "frame-ancestors 'none'" in _hd(srv.get(path, headers=BROWSER))["content-security-policy"], path


def test_vendored_libraries_are_the_published_ones(srv):
    import hashlib
    for name, sha in (("dropzone.min.js", "b82753e852e463afbaf17ce6e1ff4ed2eb079c93dd2afd10d2bb285ef2dc84fe"),
                      ("dropzone.min.css", "9ff0aecab9bebf5e4d8a6d2627666b1251e50a4f2b689b3fe7b59e0ac2330ebe"), ("qrcode.min.js", "c541ef06327885a8415bca8df6071e14189b4855336def4f36db54bde8484f36")):
        st, _, body = srv.get("/assets/" + name)
        assert st == 200 and hashlib.sha256(body).hexdigest() == sha, name


def _login(s, mail, pw, ip):
    return s.post("/api/auth/login", data=('{"email":"%s","passphrase":"%s"}' % (mail, pw)).encode(),
                  headers={"X-Real-IP": ip})


def test_login_brake_per_address_and_account(tmp_path):
    s = Server(tmp_path, env_extra={"THROWAWAY_RATE_LIMIT": "5000", "THROWAWAY_ADMIN_TOKEN": "adm",
                                    "THROWAWAY_LOGIN_FAILS_PER_ACCOUNT": "14"})
    try:
        got = [_login(s, f"a{i}@example.org", "wrong-pw", "203.0.113.5")[0] for i in range(12)]
        assert got == [401] * 10 + [429] * 2
        res = _login(s, "a@example.org", "wrong-pw", "203.0.113.5")
        assert 0 < int(_hd(res)["retry-after"]) <= 901 and b"rate_limited" in res[2]
        # one account, many addresses
        got = [_login(s, "victim@example.org", "wrong-pw", f"198.51.100.{i}")[0] for i in range(16)]
        assert got == [401] * 14 + [429] * 2
        # admin: wrong tokens run dry, the right one from elsewhere still works
        form = {"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "curl/8"}
        def admin(tok, ip):
            return s.post("/admin/login", data=b"token=" + tok, headers={**form, "X-Real-IP": ip})[0]
        assert [admin(b"x", "203.0.113.9") for _ in range(11)] == [401] * 10 + [429]
        assert all(admin(b"adm", "203.0.113.10") == 200 for _ in range(15))
    finally:
        s.stop()


def test_throttle_rules():
    from throway import throttle
    assert throttle.net_key("2001:db8:1:2:3::4") == throttle.net_key("2001:db8:1:2:ffff::1")
    assert throttle.net_key("::ffff:192.0.2.1") == "192.0.2.1" and throttle.net_key("?") == "?"
    ip = "192.0.2.77"
    for _ in range(throttle.PER_NET - 1):
        assert throttle.attempt("t", ip) == 0
    assert throttle.attempt("t", ip) == 0
    throttle.forgive("t", ip)                    # own success: takes back one, not all
    assert throttle.attempt("t", ip) == 0
    assert throttle.attempt("t", ip) > 0


def test_broken_import_urls_answer_400(srv):
    from urllib.parse import quote
    for url in ("http://[::1", "http://example.com:abc/", "http://a:99999/", "http://" + "a" * 70 + ".example/"):
        for extra in ("", "&link=1"):
            st = srv.post("/?url=" + quote(url, safe="") + extra, data=b"", headers={"User-Agent": "curl/8"})[0]
            assert st == 400 or (extra and url.startswith("http://aaa")), (url, extra, st)


def test_addresses_is_global_misses(monkeypatch):
    import store
    monkeypatch.setattr(store, "ALLOW_PRIVATE_FETCH", False)
    for ip in ("64:ff9b::7f00:1", "fec0::1", "224.0.0.1", "127.0.0.1", "::ffff:10.0.0.1"):
        with pytest.raises(store._FetchError):
            store._assert_public_host(ip)
