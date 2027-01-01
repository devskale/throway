"""1.82.0 — warning page before anonymous HTML, sandboxed dir HTML, reports.

Gate off (THROWAWAY_HTML_RENDER_AUTH=0): a browser navigation to anonymous
HTML gets the warning page until the per-object cookie is set. Agents,
fetch(), downloads and HTML with identity never see it.
"""
import json
import os
import re

import pytest

from conftest import Server, multipart

TOK = "warn-test-token"
AUTH = {"Authorization": f"Bearer {TOK}"}
AGENT = {"User-Agent": "curl/8.0"}
BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh) Chrome/143.0",
           "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
FETCH = {**BROWSER, "Accept": "*/*"}
PAGE = b"<html><body><h1>UPLOADED</h1><script>1</script></body></html>"
WARN = b"Uploaded by an anonymous user"


def _low(headers):
    return {k.lower(): v for k, v in headers.items()}


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(str(tmp_path_factory.mktemp("warn")),
               env_extra={"THROWAWAY_RETAIN_TOKEN": TOK, "THROWAWAY_HTML_RENDER_AUTH": "0"})
    yield s
    s.stop()


def _cookie(page):
    return {"Cookie": re.search(rb"throway_seen_[0-9a-f]{16}=1", page).group().decode()}


def _dir(srv, name, headers=AGENT):
    body, ct = multipart([("index.html", PAGE, "text/html"), ("p.html", PAGE, "text/html"),
                          ("data.json", b"{}", "application/json")])
    st, d = srv.jpost(f"/?dir=1&name={name}", data=body, headers={"Content-Type": ct, **headers})
    assert st in (200, 201)
    return d


def _bundle(srv):
    body, ct = multipart([("index.html", PAGE, "text/html"), ("p.html", PAGE, "text/html")])
    return srv.jpost("/", data=body, headers={"Content-Type": ct, **AGENT})[1]["id"]


def test_every_html_url_warns_until_the_cookie_is_set(srv):
    fid = srv.upload_raw(PAGE, name="a.html")[1]["id"]
    bid = _bundle(srv)
    _dir(srv, "warn-dir")
    for path in (f"/{fid}", f"/{fid}?raw=1", f"/{fid}?view=1&seen=1", f"/{bid}", f"/{bid}/p.html",
                 "/d/warn-dir", "/d/warn-dir/p.html", "/d/warn-dir/p.html?raw=1&comments=0"):
        st, hd, page = srv.get(path, headers=BROWSER)
        hd = _low(hd)
        assert st == 200 and WARN in page and b"UPLOADED" not in page, path
        assert hd["cache-control"] == "no-store" and "frame-ancestors 'none'" in hd["content-security-policy"]
        # the choice counts for this object only
        assert b"UPLOADED" in srv.get(path, headers={**BROWSER, **_cookie(page)})[2], path
    other = srv.upload_raw(PAGE, name="b.html")[1]["id"]
    c = _cookie(srv.get(f"/{fid}", headers=BROWSER)[2])
    assert WARN in srv.get(f"/{other}", headers={**BROWSER, **c})[2]


def test_agents_fetch_downloads_and_identity_skip_it(srv):
    d = srv.upload_raw(PAGE, name="a.html")[1]
    assert d["warning_page"] is True and d["renderable"] is True and "render_hint" in d
    for path, h in ((f"/{d['id']}", AGENT), (f"/{d['id']}", FETCH), (f"/{d['id']}?download=1", BROWSER)):
        assert srv.get(path, headers=h)[2] == PAGE
    st, own = srv.jpost("/?name=o.html", data=PAGE, headers={**AGENT, **AUTH})
    assert "warning_page" not in own
    assert srv.get(f"/{own['id']}?raw=1", headers=BROWSER)[2] == PAGE
    assert WARN not in srv.get(f"/{own['id']}", headers=BROWSER)[2]
    txt = srv.upload_raw(b"hello", name="n.txt")[1]
    assert "warning_page" not in txt
    assert srv.get(f"/{txt['id']}?raw=1", headers=BROWSER)[2] == b"hello"
    page = srv.get(f"/{txt['id']}", headers=BROWSER)[2]                     # 1.99.5: text has its own page
    assert b"<pre class=txt>hello</pre>" in page and b"mdEditBtn" in page


def test_once_file_survives_the_warning_and_burns_after_it(srv):
    fid = srv.jpost("/?name=o.html&once=1", data=PAGE, headers=AGENT)[1]["id"]
    page = srv.get(f"/{fid}", headers=BROWSER)[2]
    assert WARN in page and b"only once" in page
    st, hd, body = srv.get(f"/{fid}", headers={**BROWSER, **_cookie(page)})
    assert body == PAGE and "sandbox" in _low(hd)["content-security-policy"]
    assert srv.get(f"/{fid}", headers=AGENT)[0] == 404


def test_overwritten_link_document_loses_its_trust(srv):
    fid = srv.jpost("/?url=https://example.com/x&link=1", headers=AGENT)[1]["id"]
    assert b"example.com" in srv.get(f"/{fid}", headers=BROWSER)[2]
    assert WARN not in srv.get(f"/{fid}", headers=BROWSER)[2]
    assert srv.put(f"/{fid}", data=PAGE, headers=AGENT)[0] == 200
    assert WARN in srv.get(f"/{fid}", headers=BROWSER)[2]
    fid = srv.jpost("/?url=https://example.com/x&link=1", headers=AGENT)[1]["id"]
    assert srv.patch(f"/{fid}", data=PAGE, headers=AGENT)[0] == 200
    assert WARN in srv.get(f"/{fid}", headers=BROWSER)[2]


@pytest.mark.parametrize("gate", ["0", "1"])
def test_no_unprotected_side_doors(tmp_path, gate):
    """?thumb=1, once=1 and XML served active content without any CSP."""
    s = Server(str(tmp_path / "side"), env_extra={"THROWAWAY_HTML_RENDER_AUTH": gate})
    try:
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>'
        html = s.upload_raw(PAGE, name="a.html")[1]["id"]
        hd = _low(s.get(f"/{html}?thumb=1", headers=BROWSER)[1])
        assert hd["content-disposition"].startswith("attachment") and "sandbox" in hd["content-security-policy"]
        for name, qs in (("a.svg", "?raw=1"), ("a.svg", "?thumb=1"), ("a.xml", "")):
            fid = s.upload_raw(svg, name=name)[1]["id"]
            csp = _low(s.get(f"/{fid}{qs}", headers=BROWSER)[1])["content-security-policy"]
            assert "sandbox" in csp and "allow-scripts" not in csp, (name, qs)
        if gate == "1":
            fid = s.jpost("/?name=o.html&once=1", data=PAGE, headers=AGENT)[1]["id"]
            hd = _low(s.get(f"/{fid}", headers=BROWSER)[1])
            assert hd["content-disposition"].startswith("attachment")
    finally:
        s.stop()


def test_dir_html_is_sandboxed_but_comments_and_reads_work(srv):
    _dir(srv, "box-anon")
    _dir(srv, "box-own", {**AGENT, **AUTH})
    for path in ("/d/box-anon", "/d/box-anon/p.html"):
        c = _cookie(srv.get(path, headers=BROWSER)[2])
        st, hd, page = srv.get(path, headers={**BROWSER, **c})
        csp = _low(hd)["content-security-policy"]
        assert csp.startswith("sandbox ") and "allow-same-origin" not in csp
        assert b"assets/comments.js" in page
    assert _low(srv.get("/d/box-own/p.html", headers=BROWSER)[1])["content-security-policy"].startswith("sandbox ")
    # what the opaque origin still needs
    null = {**FETCH, "Origin": "null"}
    st, hd, _ = srv.request("OPTIONS", "/d/box-anon/comments", headers=null)
    hd = _low(hd)
    assert st == 204 and hd["access-control-allow-origin"] == "*"
    assert "If-Match" in hd["access-control-allow-headers"]
    st, hd, _ = srv.post("/d/box-anon/comments", data=b'{"target":"#a","text":"hi"}',
                         headers={**null, "Content-Type": "application/json"})
    assert st == 201 and _low(hd)["access-control-allow-origin"] == "*"
    assert _low(srv.get("/d/box-anon/data.json", headers=null)[1])["access-control-allow-origin"] == "*"


def test_cors_stays_closed_elsewhere(srv):
    for path in ("/api", "/", "/admin", "/api/auth/whoami", "/browse"):
        hd = _low(srv.get(path, headers={**FETCH, "Origin": "https://evil.example"})[1])
        assert "access-control-allow-origin" not in hd, path
    assert srv.request("OPTIONS", "/d/box-anon/p.html", headers=FETCH)[0] == 501
    st, hd, _ = srv.put("/d/box-anon/new.txt", data=b"x", headers={**FETCH, "Origin": "null"})
    assert "access-control-allow-origin" not in _low(hd)
    hd = _low(srv.get("/d/box-anon/data.json", headers=FETCH)[1])
    assert "access-control-allow-credentials" not in hd


def test_report_any_link_and_find_it_in_the_queue(srv):
    fid = srv.upload_raw(PAGE, name="phish.html")[1]["id"]
    bid = _bundle(srv)
    _dir(srv, "bad-dir")
    warn = srv.get(f"/{fid}", headers=BROWSER)[2]
    assert f"/report?url=%2Fthroway%2F{fid}".encode() in warn
    page = srv.get(f"/report?url=%2Fthroway%2F{fid}", headers=BROWSER)[2]
    assert f"/throway/{fid}'".encode() in page
    base = "https://skale.dev/throway"
    for url, kind, oid in ((f"{base}/{fid}?x=1", "file", fid), (f"/throway/{bid}/p.html", "bundle", bid),
                           (f"{base}/d/bad-dir/p.html", "dir", "bad-dir")):
        st, r = srv.jpost("/browse/flag", data=json.dumps({"url": url, "reason": "phishing"}).encode(),
                          headers={"Content-Type": "application/json", **AGENT})
        assert st == 200 and (r["kind"], r["id"]) == (kind, oid)
    q = json.loads(srv.get("/admin", headers={**AGENT, **AUTH})[2])
    assert {fid, bid, "bad-dir"} <= {f["id"] for f in q["flagged"]}
    st, _ = srv.jpost("/admin/action", data=json.dumps({"action": "delete", "kind": "file", "id": fid}).encode(),
                      headers={"Content-Type": "application/json", **AGENT, **AUTH})
    assert st == 200 and srv.get(f"/{fid}", headers=AGENT)[0] == 404


def test_report_rejects_nonsense_and_escapes(srv):
    for url in ("", "https://skale.dev/throway/", "/throway/..%2F..%2Fetc", "/throway/.users-auth.json",
                "/throway/d", "/throway/x.meta"):
        st, _ = srv.jpost("/browse/flag", data=json.dumps({"url": url}).encode(),
                          headers={"Content-Type": "application/json", **AGENT})
        assert st in (400, 404), url
    page = srv.get("/report?url=%27%3E%3Cscript%3Ealert(1)%3C/script%3E", headers=BROWSER)[2]
    assert b"<script>alert" not in page
    fid = srv.jpost("/?name=%3Cimg%20src=x%3E.html", data=PAGE, headers=AGENT)[1]["id"]
    assert b"<img" not in srv.get(f"/{fid}", headers=BROWSER)[2]
    assert os.path.isfile(os.path.join(str(srv.root), fid))


def test_warning_opens_by_itself_after_a_visible_countdown(srv):
    fid = srv.upload_raw(PAGE, name="a.html")[1]["id"]
    page = srv.get(f"/{fid}", headers=BROWSER)[2]
    assert b"id=bar" in page and b"id=stop" in page and b"AUTO=3" in page
    # a once link is deleted by opening it: only a click may do that
    once = srv.jpost("/?name=o.html&once=1", data=PAGE, headers=AGENT)[1]["id"]
    page = srv.get(f"/{once}", headers=BROWSER)[2]
    assert WARN in page and b"id=bar" not in page and b"AUTO=0" in page


@pytest.fixture
def fresh(tmp_path):
    """Own server: the shared one is close to its request limit by now."""
    s = Server(str(tmp_path / "blur"), env_extra={"THROWAWAY_HTML_RENDER_AUTH": "0"})
    yield s
    s.stop()


NAV = {**BROWSER, "Sec-Fetch-Dest": "document", "Sec-Fetch-Site": "none"}
FRAME = {**BROWSER, "Sec-Fetch-Dest": "iframe", "Sec-Fetch-Site": "same-origin"}


def test_preview_behind_the_warning_runs_no_scripts(fresh):
    srv = fresh
    fid = srv.upload_raw(PAGE, name="a.html")[1]["id"]
    bid = _bundle(srv)
    _dir(srv, "blur-dir")
    for path in (f"/{fid}", f"/{bid}", f"/{bid}/p.html", "/d/blur-dir", "/d/blur-dir/p.html"):
        st, hd, warn = srv.get(path, headers=NAV)
        assert WARN in warn and b"src='?preview=1'" in warn and b"sandbox=''" in warn, path
        assert "frame-src 'self'" in _low(hd)["content-security-policy"]
        st, hd, page = srv.get(path + "?preview=1", headers=FRAME)
        hd = _low(hd)
        assert st == 200 and b"UPLOADED" in page and b"comments.js" not in page, path
        assert hd["content-security-policy"] == "sandbox; form-action 'none'; frame-ancestors 'self'", path
        assert hd["cache-control"] == "no-store" and "etag" not in hd, path
        # afterwards the page is the stored one again, with its normal headers
        hd = _low(srv.get(path, headers={**NAV, **_cookie(warn)})[1])
        assert "frame-ancestors 'none'" in hd["content-security-policy"], path


def test_preview_is_no_way_around_the_warning(fresh):
    srv = fresh
    fid = srv.upload_raw(PAGE, name="a.html")[1]["id"]
    for h in (NAV, BROWSER, {**FRAME, "Sec-Fetch-Site": "cross-site"}, {**FRAME, "Sec-Fetch-Site": "same-site"}):
        assert WARN in srv.get(f"/{fid}?preview=1", headers=h)[2], h
    assert WARN in srv.get(f"/{fid}", headers=FRAME)[2]
    # without Sec-Fetch headers the frame could only show an error: leave it out
    assert b"<iframe" not in srv.get(f"/{fid}", headers=BROWSER)[2]
    q = srv.get(f"/{fid}?x='><script>1</script>", headers=NAV)[2]
    assert b"<script>1" not in q
    once = srv.jpost("/?name=o.html&once=1", data=PAGE, headers=AGENT)[1]["id"]
    assert b"<iframe" not in srv.get(f"/{once}", headers=NAV)[2]
    assert WARN in srv.get(f"/{once}?preview=1", headers=FRAME)[2]
    assert srv.get(f"/{once}", headers=AGENT)[2] == PAGE          # not burned by the preview


def test_preview_does_not_count_as_a_view(fresh):
    srv = fresh
    fid = srv.jpost("/?name=a.html&listed=1", data=PAGE, headers=AGENT)[1]["id"]

    def views():
        return json.loads(srv.get("/browse", headers=AGENT)[2])["items"][0].get("views")
    before = views()
    srv.get(f"/{fid}?preview=1", headers=FRAME)
    assert views() == before
