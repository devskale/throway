"""1.99.7: private notes — the store keeps bytes it cannot read."""
import json

import pytest

from conftest import Server

AGENT = {"User-Agent": "curl/8"}
NAV = {"User-Agent": "Mozilla/5.0 Chrome/130", "Accept": "text/html,*/*"}
BLOB = bytes(range(40))


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "secret")
    yield s
    s.stop()


def _note(srv, qs=""):
    st, d = srv.jpost("/?secret=1" + qs, data=BLOB, headers={**AGENT, "Content-Type": "application/octet-stream"})
    assert st == 200, d
    return d


def test_only_raw_gets_the_bytes_and_only_raw_uses_it_up(srv):
    d = _note(srv, "&once=1&ttl=10m")
    url = "/" + d["id"]
    assert d["secret"] is True and d["once"] is True and d["editable"] is False and d["comments_enabled"] is False
    assert d["expires_in"] == 600
    for who in (AGENT, NAV, {"User-Agent": "Twitterbot/1.0", "Accept": "*/*"}, {"User-Agent": "WhatsApp/2", "Accept": "*/*"}):
        for path in (url, url + "?download=1", url + "?edit=1", url + "?thumb=1"):
            st, h, body = srv.get(path, headers=who)
            assert st == 200 and BLOB not in body and h["Cache-Control"] == "no-store", (who, path)
    assert json.loads(srv.get(url, headers=AGENT)[2])["raw"].endswith("?raw=1")
    page = srv.get(url, headers=NAV)
    assert b"Show note" in page[2] and "'nonce-" in page[1]["Content-Security-Policy"] and page[1]["Referrer-Policy"] == "no-referrer"
    assert srv.get(url + "?raw=1", headers=AGENT)[2] == BLOB
    assert srv.get(url + "?raw=1", headers=AGENT)[0] == 404 and srv.get(url, headers=NAV)[0] == 404


def test_it_stays_private_and_read_only(srv):
    url = "/" + _note(srv)["id"]
    assert srv.put(url, data=b"x", headers=AGENT)[0] == 400 and srv.patch(url, data=b"x", headers=AGENT)[0] == 400
    for qs in ("listed=1", "move=my-secret"):
        assert srv.post(f"{url}?{qs}", data=b"", headers=AGENT)[0] == 400, qs
    assert srv.get(url + "?raw=1", headers=AGENT)[2] == BLOB


def test_what_does_not_fit_is_refused(srv):
    for qs in ("&listed=1", "&share=secret-dir", "&dir=1", "&comments=1", "&tag=x"):
        assert srv.post("/?secret=1" + qs, data=BLOB, headers=AGENT)[0] == 400, qs
    assert srv.post("/?secret=1", data=b"hello", headers=AGENT)[0] == 400        # not encrypted


def test_minutes(srv):
    for ttl, want in (("10m", 600), ("1h", 3600), ("2", 7200)):
        assert srv.jpost(f"/?name=a.txt&ttl={ttl}", data=b"x", headers=AGENT)[1]["expires_in"] == want
    assert srv.jpost("/?name=a.txt&ttl=0m", data=b"x", headers=AGENT)[0] == 400


def test_help_explains_it(srv):
    for path in ("/help", "/help/secret", "/"):
        st, _, body = srv.get(path, headers=AGENT)
        assert st == 200 and b"secret" in body.lower(), path


def test_every_kind_of_upload_keeps_the_chosen_time(srv):
    """1.99.8: links ignored ttl= and once=, dirs never lived shorter than four hours."""
    st, d = srv.jpost("/?url=https%3A%2F%2Fexample.com%2F&link=1&ttl=20m&once=1", data=b"", headers=AGENT)
    assert st == 200 and d["expires_in"] == 1200 and d["once"] is True
    nav = srv.get("/" + d["id"], headers=NAV)
    assert nav[0] == 200 and b"example.com" in nav[2] and srv.get("/" + d["id"], headers=NAV)[0] == 404
    st, d = srv.jpost("/?name=n.md&share=short-dir&ttl=30m", data=b"# hi", headers=AGENT)
    assert st == 200 and d["persistence"]["max_age"] == 1800, d
