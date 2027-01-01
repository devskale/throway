"""1.91.0: the upload options stay changeable after the upload."""
import json
import threading
import time
from datetime import datetime, timezone

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}
RETAIN = {**AGENT, "Authorization": "Bearer opttok"}


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "o", env_extra={"THROWAWAY_RETAIN_TOKEN": "opttok"})
    yield s
    s.stop()


def _post(s, path, headers=AGENT, data=b""):
    return s.jpost(path, data=data, headers=headers)


def _get(s, path):
    return json.loads(s.get(path, headers=AGENT)[2])


def _bundle(s, qs=""):
    body, ct = multipart([("x.txt", b"1", "text/plain"), ("y.txt", b"2", "text/plain")])
    return _post(s, "/" + qs, {**AGENT, "Content-Type": ct}, body)[1]


def _left(d):
    end = datetime.strptime(d["expires_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return end.timestamp() - time.time()


def test_listed_once_and_ttl_keep_the_link(srv):
    f = _post(srv, "/?name=a.txt", data=b"hi")[1]
    st, d = _post(srv, f"/{f['id']}?listed=1&once=1&ttl=4h")
    assert st == 200 and d["url"] == f["url"] and d["listed"] and d["once"] is True
    assert "once" not in _post(srv, f"/{f['id']}?once=0")[1]
    assert srv.get(f"/{f['id']}", headers=AGENT)[0] == srv.get(f"/{f['id']}", headers=AGENT)[0] == 200
    _post(srv, f"/{f['id']}?once=1")
    assert srv.get(f"/{f['id']}", headers=AGENT)[2] == b"hi"
    assert srv.get(f"/{f['id']}", headers=AGENT)[0] == 404


def test_bad_values_and_limits_change_nothing(srv):
    f = _post(srv, "/?name=a.txt", data=b"hi")[1]["id"]
    for qs, code in (("once=maybe", 400), ("ttl=soon", 400), ("ttl=", 400), ("ttl=7d", 403), ("listed=1&ttl=7d", 403),
                     ("move=abc", 400), ("move=UPPER-x", 400), ("move=../../etc", 400), ("move=good-name&listed=1", 400)):
        assert _post(srv, f"/{f}?{qs}")[0] == code, qs
    assert _post(srv, f"/{f}?listed=0")[1]["listed"] is False
    assert _post(srv, "/nosuchthing?once=1")[0] == 404 and _post(srv, "/d/nosuchthing?ttl=4h")[0] == 404
    b = _bundle(srv)["id"]
    assert _post(srv, f"/{b}?once=1")[0] == 400 and _post(srv, f"/{b}?ttl=4h")[0] == 200


def test_file_and_bundle_move_to_a_dir_and_keep_their_end(srv):
    f = _post(srv, "/?name=a.txt&listed=1&tag=news&comments=0", data=b"hi")[1]
    st, d = _post(srv, f"/{f['id']}?move=my-note")
    assert st == 200 and d["url"].endswith("/d/my-note") and d["listed"] and d["tags"] == ["news"]
    assert d["comments_enabled"] is False and d["expires_at"] == f["expires_at"]
    assert srv.get("/d/my-note/a.txt", headers=AGENT)[2] == b"hi"
    assert srv.get(f"/{f['id']}", headers=AGENT)[0] == 404
    b = _bundle(srv)
    d = _post(srv, f"/{b['id']}?move=1")[1]
    assert d["dir"] and [x["name"] for x in d["files"]] == ["x.txt", "y.txt"] and "name" not in d
    assert srv.get(f"/{b['id']}", headers=AGENT)[0] == 404
    body, ct = multipart([("z.txt", b"3", "text/plain")])
    assert len(_post(srv, f"/d/{d['id']}", {**AGENT, "Content-Type": ct}, body)[1]["files"]) == 3


def test_a_taken_name_is_refused_and_nothing_moves(srv):
    _bundle(srv, "?dir=1&name=taken-name")
    f = _post(srv, "/?name=a.txt", data=b"hi")[1]["id"]
    other = _bundle(srv, "?dir=1")["id"]
    assert _post(srv, f"/{f}?move=taken-name")[0] == 400 and _post(srv, f"/d/{other}?move=taken-name")[0] == 400
    assert srv.get(f"/{f}", headers=AGENT)[2] == b"hi" and srv.get(f"/d/{other}/x.txt", headers=AGENT)[0] == 200
    assert len(_get(srv, "/d/taken-name")["files"]) == 2


def test_once_or_commented_objects_do_not_move(srv):
    f = _post(srv, "/?name=a.md&once=1", data=b"# hi")[1]["id"]
    assert _post(srv, f"/{f}?move=my-note")[0] == 400
    _post(srv, f"/{f}?once=0")
    assert _post(srv, f"/{f}/comments", {**AGENT, "Content-Type": "application/json"}, b'{"target":"#a","text":"nice"}')[0] in (200, 201)
    assert _post(srv, f"/{f}?move=my-note")[0] == 400
    assert srv.get(f"/{f}", headers=AGENT)[0] == 200 and srv.get("/d/my-note", headers=AGENT)[0] == 404


def test_dir_options_and_rename(srv):
    d = _bundle(srv, "?dir=1")
    k = d["id"]
    st, r = _post(srv, f"/d/{k}?listed=1&ttl=12h")
    assert st == 200 and r["listed"] and r["max_age"] == 12 * 3600 and abs(_left(r) - 12 * 3600) < 30
    assert _post(srv, f"/d/{k}?ttl=15d")[0] == 403 and _post(srv, f"/d/{k}?once=1")[0] == 400
    assert _post(srv, f"/d/{k}/comments", {**AGENT, "Content-Type": "application/json"}, b'{"target":"#a","text":"x"}')[0] == 403
    _post(srv, f"/d/{k}?comments=1")
    assert _post(srv, f"/d/{k}/comments", {**AGENT, "Content-Type": "application/json"}, b'{"target":"#a","text":"x"}')[0] in (200, 201)
    st, r = _post(srv, f"/d/{k}?move=new-name")
    assert st == 200 and r["name"] == r["id"] == "new-name" and len(r["files"]) == 2 and r["listed"]
    assert r["comments_total"] == 1
    assert srv.get(f"/d/{k}", headers=AGENT)[0] == 404
    assert len(_get(srv, "/d/new-name/history")["history"]) == 3      # 2 files + 1 comment
    body, ct = multipart([("z.txt", b"3", "text/plain")])      # files in the body: still an upload
    r = _post(srv, "/d/new-name?listed=0", {**AGENT, "Content-Type": ct}, body)[1]
    assert len(r["files"]) == 3 and r["listed"]


def test_write_and_retain_gates_hold(srv):
    w = _bundle(srv, "?dir=1&write=1")
    for qs in ("listed=1", "ttl=4h", "move=stolen-dir"):
        assert _post(srv, f"/d/{w['id']}?{qs}")[0] == 401, qs
    tok = {**AGENT, "X-Throway-Write": w["write_token"]}
    assert _post(srv, f"/d/{w['id']}?move=mine-now", tok)[0] == 200
    assert _post(srv, "/d/mine-now?listed=1")[0] == 401      # the token moved along
    f = _post(srv, "/?name=a.txt", RETAIN, b"hi")[1]["id"]
    for qs in ("listed=1", "once=1", "ttl=4h", "move=stolen-file"):
        assert _post(srv, f"/{f}?{qs}")[0] == 401, qs
    assert _post(srv, f"/{f}?once=1", RETAIN)[0] == 400 and _post(srv, f"/{f}?ttl=4h", RETAIN)[0] == 400
    assert _post(srv, f"/{f}?move=kept-file", RETAIN)[1]["expires_at"] is None
    _post(srv, "/?dir=1&show=1&name=show-dir", RETAIN)
    assert _post(srv, "/d/show-dir?move=stolen-show")[0] == 401


def test_parallel_moves_to_one_name_have_one_winner(srv):
    ids = [_post(srv, f"/?name=f{i}.txt", data=b"%d" % i)[1]["id"] for i in range(6)]
    out = {}
    ts = [threading.Thread(target=lambda i=i: out.update({i: _post(srv, f"/{i}?move=one-name")[0]})) for i in ids]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(out.values()) == [200] + [400] * 5
    assert len(_get(srv, "/d/one-name")["files"]) == 1
    assert sum(srv.get(f"/{i}", headers=AGENT)[0] == 200 for i in ids) == 5
