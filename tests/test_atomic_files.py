"""1.86.1 — readers see whole versions: body, length and ETag belong together."""
import hashlib
import http.client
import os
import threading
import time

import pytest
from conftest import Server

from throway import storage

AGENT = {"User-Agent": "curl/8", "Content-Type": "text/plain"}


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(tmp_path_factory.mktemp("atomic"), env_extra={"THROWAWAY_RATE_LIMIT": "1000000"})
    yield s
    s.stop()


def _tag(b):
    return '"' + hashlib.sha256(b).hexdigest()[:20] + '"'


@pytest.mark.parametrize("where", ["file", "dir"])
def test_parallel_readers_only_see_whole_versions(srv, where):
    if where == "file":
        path = "/" + srv.upload_raw(b"start" * 100, name="a.txt")[1]["id"]
    else:
        srv.jpost("/?dir=1&name=atomic-dir", headers=AGENT)
        path = "/d/atomic-dir/a.txt"
        srv.put(path, data=b"start" * 100, headers=AGENT)
    end, bad, count = time.time() + 4, [], {"r": 0, "w": 0}

    def run(kind, n):
        c = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=10)
        i = 0
        while time.time() < end:
            i += 1
            try:
                if kind == "w":
                    body = (b"%d-%d " % (n, i)) * (1 + i * 37 % 30000)
                    c.request("PUT", path, body, AGENT)
                    r = c.getresponse()
                    r.read()
                    if r.status != 200 or r.getheader("ETag") != _tag(body):
                        bad.append(("write", r.status, r.getheader("ETag")))
                else:
                    c.request("GET", path, headers=AGENT)
                    r = c.getresponse()
                    body = r.read()
                    if r.status != 200 or not body or r.getheader("ETag") != _tag(body):
                        bad.append(("read", r.status, len(body)))
            except Exception as e:
                bad.append((kind, type(e).__name__, str(e)[:80]))
                c.close()
            count[kind] += 1
    ts = [threading.Thread(target=run, args=a) for a in (("w", 1), ("w", 2), ("r", 1), ("r", 2), ("r", 3))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not bad, (len(bad), count, bad[:5])
    assert count["r"] > 50 and count["w"] > 50


def test_append_and_prepend_return_the_etag_of_the_result(srv):
    fid = srv.upload_raw(b"b", name="p.txt")[1]["id"]
    srv.jpost("/?dir=1&name=atomic-app", headers=AGENT)
    srv.put("/d/atomic-app/p.txt", data=b"b", headers=AGENT)
    for path in (f"/{fid}", "/d/atomic-app/p.txt"):
        for q, add, want in (("", b"c", b"bc"), ("?mode=prepend", b"a", b"abc")):
            st, hd, _ = srv.request("PATCH", path + q, data=add, headers=AGENT)
            assert st == 200 and {k.lower(): v for k, v in dict(hd).items()}["etag"] == _tag(want)
            assert srv.get(path, headers=AGENT)[2] == want


def test_atomic_bytes_long_name_mode_and_failure(tmp_path, monkeypatch):
    p = tmp_path / ("ü" * 120 + ".txt")
    storage.atomic_bytes(str(p), b"1")
    assert p.read_bytes() == b"1" and os.stat(p).st_mode & 0o777 == 0o644
    monkeypatch.setattr(os, "replace", lambda *a: (_ for _ in ()).throw(OSError("full")))
    with pytest.raises(OSError):
        storage.atomic_bytes(str(p), b"2")
    assert p.read_bytes() == b"1" and len(os.listdir(tmp_path)) == 1
