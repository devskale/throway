"""Public listing — `listed=1` (1.76.0) — behavior tests.

Contract under test:
- DEFAULT IS UNLISTED. An ordinary upload is a secret URL: nothing
  enumerates it — not /browse (JSON for agents, page for browsers), not
  any other route. (Before 1.76.0 /browse listed every live file.)
- `?listed=1` at upload (raw, multipart, ?url= import; bundles) publishes
  the object in /browse; responses carry `listed`.
- `POST /<id>?listed=1|0` publishes / withdraws a file or bundle
  (idempotent; retained objects need the token); `listed=<junk>` is a 400
  that stores nothing; `listed=1&share=` is a 400 (a share is a dir).
- /browse filters: tag (AND), q (name/tag), type (family); sort/order.
- The browser page escapes names; the dir listing /d is unaffected.

HTTP-level against the real store.py (conftest.Server).
"""
import json
import urllib.parse as u

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}
BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15"}
RETAIN = {"Authorization": "Bearer pubtok"}


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "pub", env_extra={"THROWAWAY_RETAIN_TOKEN": "pubtok",
                                            "THROWAWAY_ALLOW_PRIVATE_FETCH": "1"})   # ?url= loopback imports
    yield s
    s.stop()


def _up(s, name, data=b"x", qs="", headers=None):
    st, body = s.jpost(f"/?name={name}" + (f"&{qs}" if qs else ""), data=data, headers=headers)
    return st, body


def _listing(s, qs="", headers=AGENT):
    st, _, raw = s.get(f"/browse{'?' + qs if qs else ''}", headers=headers)
    return st, raw


def _ids(s, qs=""):
    st, raw = _listing(s, qs)
    assert st == 200, raw
    return {e["id"]: e for e in json.loads(raw)["files"]}, json.loads(raw)["total"]


# --- the default is unlisted --------------------------------------------------

def test_ordinary_uploads_are_never_enumerated(srv):
    """The privacy core: raw, multipart and ?url= imports without the flag
    appear in no listing — JSON for agents, page for browsers."""
    a = _up(srv, "secret-a.txt")[1]["id"]
    b, ct = multipart([("secret-b.txt", b"b", "text/plain")])
    b_id = srv.jpost("/", data=b, headers={"Content-Type": ct})[1]["id"]
    c = _up(srv, "c.bin", data=b"c")[1]["id"]                      # a source to import from
    st, imp = srv.jpost("/?name=secret-c.bin&url=" + u.quote(f"{srv.base}/{c}", safe=""), data=b"")
    assert st == 200 and imp["id"] not in (a, b_id)
    files, total = _ids(srv)
    assert total == 0 and files == {}
    assert a not in files and b_id not in files and imp["id"] not in files and c not in files
    st, page = _listing(srv, headers=BROWSER)
    assert st == 200 and b"secret-a" not in page and b"secret-b" not in page
    for fid in (a, b_id, imp["id"]):                              # the URL itself still works
        assert srv.get(f"/{fid}")[0] == 200


def test_upload_response_carries_the_flag(srv):
    st, body = _up(srv, "plain.txt")
    assert st == 200 and body["listed"] is False
    st, body = _up(srv, "pub.txt", qs="listed=1")
    assert st == 200 and body["listed"] is True
    st, body = _up(srv, "off.txt", qs="listed=0")
    assert st == 200 and body["listed"] is False


@pytest.mark.parametrize("how", ["raw", "multipart", "url"])
def test_every_upload_path_publishes_with_listed_1(srv, how):
    if how == "raw":
        st, body = _up(srv, "pub-raw.txt", qs="listed=1")
        assert st == 200
        fid = body["id"]
    elif how == "multipart":
        b, ct = multipart([("pub-mp.txt", b"m", "text/plain")])
        st, body = srv.jpost("/?listed=1", data=b, headers={"Content-Type": ct})
        assert st == 200 and body["listed"] is True
        fid = body["id"]
    else:
        src = _up(srv, "src.txt")[1]["id"]
        st, body = srv.jpost("/?name=pub-import.txt&listed=1&url=" + u.quote(f"{srv.base}/{src}", safe=""), data=b"")
        assert st == 200 and body["listed"] is True
        fid = body["id"]
    files, total = _ids(srv)
    assert total == 1 and fid in files and files[fid]["name"].startswith("pub-")
    st, page = _listing(srv, headers=BROWSER)
    assert st == 200 and b"pub-" in page and f"/{fid}".encode() in page


def test_bundle_publishes_with_count(srv):
    b, ct = multipart([("i.html", b"<h1>hi</h1>", "text/html"), ("s.css", b"body{}", "text/css")])
    st, body = srv.jpost("/?listed=1", data=b, headers={"Content-Type": ct})
    assert st == 200 and body["bundle"] is True and body["listed"] is True
    files, total = _ids(srv)
    assert total == 1 and files[body["id"]]["bundle"] is True and files[body["id"]]["files"] == 2
    assert "content_type" not in files[body["id"]]
    b, ct = multipart([("j.html", b"<h1>x</h1>", "text/html")])
    st, body = srv.jpost("/", data=b, headers={"Content-Type": ct})   # default bundle: unlisted
    assert body["listed"] is False and _ids(srv)[1] == 1


# --- publish / withdraw later -------------------------------------------------

def test_flip_publishes_and_withdraws(srv):
    fid = _up(srv, "later.txt")[1]["id"]
    assert _ids(srv)[1] == 0
    st, body = srv.jpost(f"/{fid}?listed=1", data=b"")
    assert st == 200 and body["listed"] is True
    assert fid in _ids(srv)[0]
    st, body = srv.jpost(f"/{fid}?listed=1", data=b"")              # idempotent
    assert st == 200 and body["listed"] is True and _ids(srv)[1] == 1
    st, body = srv.jpost(f"/{fid}?listed=0", data=b"")
    assert st == 200 and body["listed"] is False and _ids(srv)[1] == 0
    assert srv.get(f"/{fid}")[0] == 200                             # the URL is untouched
    b, ct = multipart([("k.html", b"<h1>k</h1>", "text/html"), ("k.css", b"body{}", "text/css")])   # 2 parts = bundle
    bid = srv.jpost("/", data=b, headers={"Content-Type": ct})[1]["id"]
    st, body = srv.jpost(f"/{bid}?listed=1", data=b"")
    assert st == 200 and body["bundle"] is True and body["listed"] is True
    assert _ids(srv)[0][bid]["bundle"] is True
    assert srv.jpost(f"/{bid}?listed=0", data=b"")[1]["listed"] is False and _ids(srv)[1] == 0


def test_flip_gates_and_validation(srv):
    kept = _up(srv, "kept.txt", headers=RETAIN)[1]["id"]
    st, body = srv.jpost(f"/{kept}?listed=1", data=b"")            # retained: token needed
    assert st == 401 and body["code"] == "write_denied"
    st, body = srv.jpost(f"/{kept}?listed=1", data=b"", headers=RETAIN)
    assert st == 200 and body["listed"] is True
    assert srv.jpost("/deadbeef00000000?listed=1", data=b"")[0] == 404
    st, body = srv.jpost(f"/{kept}?listed=maybe", data=b"", headers=RETAIN)
    assert st == 400 and body["code"] == "bad_request"
    st, body = _up(srv, "junk.txt", qs="listed=maybe")             # upload: nothing stored
    assert st == 400 and body["code"] == "bad_request"
    assert _ids(srv)[0].keys() == {kept}
    st, body = srv.jpost("/?name=sh.txt&share=pubshare&listed=1", data=b"s")
    assert st == 400 and "dir" in body["error"]
    assert srv.get("/d/pubshare")[0] == 404                        # the share was not created


# --- filters ------------------------------------------------------------------

def test_filters_and_sort(srv):
    vid = _up(srv, "clip.mp4", data=b"v" * 10, qs="listed=1&tag=demo")[1]["id"]
    aud = _up(srv, "book.mp3", data=b"a" * 20, qs="listed=1&tag=demo&tag=voice")[1]["id"]
    txt = _up(srv, "note.txt", data=b"n" * 30, qs="listed=1&tag=text")[1]["id"]
    b, ct = multipart([("i.html", b"<h1>hi</h1>", "text/html"), ("i.css", b"body{}", "text/css")])   # 2 parts = bundle
    bun = srv.jpost("/?listed=1", data=b, headers={"Content-Type": ct})[1]["id"]
    _up(srv, "hidden.txt", data=b"h")                              # stays out
    assert set(_ids(srv)[0]) == {vid, aud, txt, bun}
    assert set(_ids(srv, "type=video")[0]) == {vid}
    assert set(_ids(srv, "type=audio")[0]) == {aud}
    assert set(_ids(srv, "type=text")[0]) == {txt}
    assert set(_ids(srv, "type=bundle")[0]) == {bun}
    assert set(_ids(srv, "type=image")[0]) == set()
    assert set(_ids(srv, "tag=demo")[0]) == {vid, aud}
    assert set(_ids(srv, "tag=demo&tag=voice")[0]) == {aud}
    assert set(_ids(srv, "q=BOOK")[0]) == {aud}
    assert set(_ids(srv, "q=voice")[0]) == {aud}
    names = [e["name"] for e in _ids(srv, "sort=size&order=asc")[0].values()]
    assert names.index("clip.mp4") < names.index("book.mp3") < names.index("note.txt")
    entries = _ids(srv)[0]
    for e in entries.values():
        assert {"id", "url", "name", "size", "tags", "created_at", "expires_at"} <= set(e)


def test_page_escapes_names_and_keeps_dirs_apart(srv):
    _up(srv, "ev<b>il.txt", qs="listed=1")                          # no "/" — _safe_name strips path separators
    st, page = _listing(srv, headers=BROWSER)
    assert st == 200
    assert b"ev&lt;b&gt;il.txt" in page and b"ev<b>il.txt" not in page
    assert b"Public uploads" in page and b"<option value='video'>" in page and b"/d" in page
    st, _, raw = srv.get("/d", headers=AGENT)                         # the dir index is unchanged
    assert st == 200 and json.loads(raw).get("dirs") == []
    st, _, raw = srv.get("/browse?json=1", headers=BROWSER)         # ?json=1 forces the agent view
    assert st == 200 and json.loads(raw)["total"] == 1


def test_api_help_and_homepage_carry_the_flag(srv):
    spec = json.loads(srv.get("/api")[2])
    ep = spec["endpoints"]
    assert "list_file" in ep and ep["list_file"]["ns"] == "core" and ep["list_file"]["help"].endswith("/help/files")
    assert "&listed=1" in ep["upload"]["url"] and "listed" in ep["upload"]["response"]
    assert "PUBLIC index" in ep["browse_files"]["note"]
    st, _, body = srv.get("/help/files")
    assert st == 200 and "PUBLIC LISTING" in body.decode() and "UNLISTED" in body.decode()
    st, _, page = srv.get("/", headers=BROWSER)
    assert st == 200
    h = page.decode()
    assert "id='pubSel'" in h and "id='createPub'" in h and "/browse'>Public uploads" in h
