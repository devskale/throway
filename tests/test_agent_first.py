"""1.99.19 — was ein Agent ohne Vorwissen falsch macht, darf nicht still durchgehen."""
import json

import pytest
from conftest import Server

AGENT = {"User-Agent": "curl/8"}
WEB = {"User-Agent": "Mozilla/5.0 AppleWebKit/537.36 (compatible; Fetcher-User/1.0)"}


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(tmp_path_factory.mktemp("agent"), env_extra={"THROWAWAY_RATE_LIMIT": "5000"})
    yield s
    s.stop()


def _up(srv, q="name=a.txt", data=b"hi", **headers):
    st, _, b = srv.post("/?" + q, data=data, headers={**AGENT, **headers})
    return st, json.loads(b)


@pytest.mark.parametrize("q,use", [("expires=1h", "ttl="), ("public=1", "listed=1"), ("view=2", "views="),
                                   ("Filename=x", "name="), ("foo=1", "known:"),
                                   ("url=https://example.com/?a=1&w=2", "percent-encoded")])
def test_unknown_options_are_refused_with_a_way_out(srv, q, use):
    st, j = _up(srv, "name=a.txt&" + q)
    assert st == 400 and "unknown option" in j["error"] and use in j["hint"]


def test_changes_are_never_dropped(srv):
    fid = _up(srv)[1]["id"]
    for q, st in (("foo=1", 400), ("listed=0&foo=1", 400), ("name=b.txt&ttl=1h", 400), ("listed=1&comments=1", 400),
                  ("name=b.txt", 200), ("ttl=1h&views=3", 200)):
        assert srv.post(f"/{fid}?{q}", headers=AGENT)[0] == st, q
    j = json.loads(srv.get(f"/{fid}/comments", headers=AGENT)[2])
    assert j["comments"] == []


def test_write_protection_is_not_pretended(srv):
    assert srv.post("/?dir=1&name=open-dir", headers=AGENT)[0] == 200
    st, _, b = srv.post("/?dir=1&name=open-dir&write=1", headers=AGENT)
    assert st == 400 and b"without write protection" in b
    assert srv.post("/?dir=1&name=safe-dir&write=1", headers=AGENT)[0] == 200
    assert srv.post("/?dir=1&name=safe-dir&write=1", headers=AGENT)[0] == 200


def test_bundle_comments_and_flat_folders(srv):
    body = b"".join(b'--x\r\nContent-Disposition: form-data; name="f"; filename="%s"\r\n\r\nhi\r\n' % n
                    for n in (b"a.txt", b"b.txt")) + b"--x--\r\n"
    b = json.loads(srv.post("/", data=body, headers={**AGENT, "Content-Type": "multipart/form-data; boundary=x"})[2])
    st, _, c = srv.get(f"/{b['id']}/comments", headers=AGENT)
    assert b["bundle"] and st == 200 and json.loads(c)["comments"] == []
    srv.post("/?dir=1&name=flat-dir", headers=AGENT)
    srv.put("/d/flat-dir/n.md", data=b"# x", headers=AGENT)
    for call in (srv.get, srv.post):
        st, _, c = call("/d/flat-dir/n.md/comments", headers=AGENT)
        assert st == 404 and b"/d/flat-dir/comments" in c
    h = {k.lower(): v for k, v in srv.get("/d/flat-dir", headers=AGENT)[1].items()}
    assert 0 < int(h["x-expires"]) <= 15 * 86400


def test_accept_decides_what_a_web_fetcher_gets(srv):
    srv.post("/?dir=1&name=accept-dir&listed=1", headers=AGENT)
    srv.put("/d/accept-dir/n.md", data=b"# x", headers=AGENT)
    md = {**WEB, "Accept": "text/markdown, text/html, */*"}
    for path in ("/", "/help/files", "/d/accept-dir/n.md", "/llms.txt"):
        st, h, b = srv.get(path, headers=md)
        assert st == 200 and b"<html" not in b and "html" not in h["Content-Type"], path
    for path in ("/help", "/d", "/d/accept-dir", "/browse", "/d/accept-dir/history"):
        json.loads(srv.get(path, headers={**WEB, "Accept": "application/json"})[2])
    for accept in ("text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "*/*"):
        assert b"<html" in srv.get("/", headers={**WEB, "Accept": accept})[2]


def test_plain_curl_d_is_text(srv):
    st, j = _up(srv, "", b"hi", **{"Content-Type": "application/x-www-form-urlencoded"})
    assert st == 200 and j["editable"] and j["content_type"] == "text/plain"


def test_limited_file_has_an_etag_and_notes_are_read_only(srv):
    fid = _up(srv, "name=a.txt&views=2")[1]["id"]
    st, h, _ = srv.request("HEAD", f"/{fid}", headers=AGENT)
    tag = {k.lower(): v for k, v in h.items()}["etag"]
    assert srv.put(f"/{fid}", data=b"new", headers={**AGENT, "If-Match": tag})[0] == 200
    assert _up(srv, "secret=1", b"0" * 40)[1]["writable"] is False
