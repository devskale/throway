"""A restart keeps every object that is still alive; only expired ones go."""
import json
import os
import time

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}


def test_restart_keeps_everything_that_is_not_expired(tmp_path):
    a = Server(str(tmp_path / "a"))
    try:
        keep = a.jpost("/?name=keep.txt", data=b"keep", headers=AGENT)[1]["id"]
        old = a.jpost("/?name=old.txt", data=b"old", headers=AGENT)[1]["id"]
        body, ct = multipart([("x.txt", b"1", "text/plain"), ("y.txt", b"2", "text/plain")])
        form = {"data": body, "headers": {**AGENT, "Content-Type": ct}}
        bundle = a.jpost("/", **form)[1]["id"]
        assert a.jpost("/?dir=1&name=keep-dir", **form)[0] == 200
        gallery = a.jpost("/pics?create=1&name=keep-gal", data=b"", headers=AGENT)[1]["id"]
    finally:
        a.stop()
    meta = os.path.join(a.root, old + ".meta")
    with open(meta, encoding="utf-8") as f:
        m = json.load(f)
    with open(meta, "w", encoding="utf-8") as f:
        json.dump({**m, "expires": time.time() - 1}, f)
    b = Server(str(tmp_path / "b"), env_extra={"THROWAWAY_ROOT": a.root})
    try:
        assert b.get(f"/{keep}", headers=AGENT)[2] == b"keep"
        for path in (f"/{bundle}/x.txt", "/d/keep-dir/y.txt", f"/pics/g/{gallery}"):
            assert b.get(path, headers=AGENT)[0] == 200, path
        assert b.get(f"/{old}", headers=AGENT)[0] == 404
    finally:
        b.stop()
