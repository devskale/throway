"""Angriffs-Matrix (1.79.9, Vorfall 2026-12-30): kein Request ohne Token darf
Fremdes loeschen, veraendern oder Interna lesen — egal wie der Pfad aussieht.
Koeder liegen im Speicher, daneben und darueber; die Ordner sind kuenstlich
gealtert, weil der Ablauf-Zweig von GET frueher selbst geloescht hat."""
import json
import os
import socket
import time

import pytest

from conftest import Server, multipart

A = {"User-Agent": "curl/8"}
TOK = {"Authorization": "Bearer rtok", **A}
SECRET = "LEAKCANARY"
METHODS = ("GET", "HEAD", "DELETE", "PUT", "PATCH", "POST")
QUERIES = ("", "?ttl=4h", "?retain=0", "?rename=..%2f..%2fx", "?name=..%2fx", "?share=protected-dir")


def _seed(tmp):
    s = Server(tmp, env_extra={"THROWAWAY_RETAIN_TOKEN": "rtok", "THROWAWAY_ADMIN_TOKEN": "atok"})
    b, ct = multipart([("a.txt", b"A", "text/plain"), ("b.txt", b"B", "text/plain")])
    mp = {"Content-Type": ct}
    ids = {"ret": s.jpost("/?name=r.txt&retain=1", b"retained", TOK)[1]["id"],
           "bun": s.jpost("/?retain=1", b, {**mp, **TOK})[1]["id"], "wp": "protected-dir"}
    assert s.jpost("/?dir=1&name=protected-dir&write=1", b, {**mp, **A})[0] in (200, 201)
    assert s.jpost("/?dir=1&name=open-dir", b, {**mp, **A})[0] in (200, 201)
    assert s.post("/pics?create=1&name=gal-test", b"", A)[0] in (200, 201)
    for n in (".users-auth.json", ".auth.json", ".canary"):
        with open(os.path.join(s.root, n), "w") as f:
            f.write(json.dumps({"x": SECRET}))
    os.makedirs(os.path.join(tmp, "sibling"))
    for p in (os.path.join(tmp, "sibling", "doc"), os.path.join(tmp, "outside.txt")):
        with open(p, "w") as f:
            f.write(SECRET)
    return s, ids


def _tree(tmp, root):
    out = {}
    for base in (root, os.path.join(tmp, "sibling")):
        for d, _, fs in os.walk(base):
            for f in fs:
                rel = os.path.relpath(os.path.join(d, f), tmp)
                if "view" in f or f.endswith((".tmp", ".thumb")) or f == ".idem.json" \
                        or rel.startswith(os.path.join("root", "d", "open-dir")):
                    continue
                with open(os.path.join(d, f), "rb") as fh:
                    out[rel] = fh.read()
    with open(os.path.join(tmp, "outside.txt"), "rb") as fh:
        out["outside.txt"] = fh.read()
    return out


def _raw(port, n, method, target, body):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sk:
        # wechselnde Client-IP: sonst deckt das Rate-Limit (429) die Matrix zu
        sk.sendall(f"{method} {target} HTTP/1.1\r\nHost: x\r\nUser-Agent: curl/8\r\n"
                   f"X-Forwarded-For: 10.{n >> 16 & 255}.{n >> 8 & 255}.{n & 255}\r\n"
                   f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode("latin1") + body)
        buf = b""
        while True:
            try:
                c = sk.recv(65536)
            except ConnectionResetError:
                break
            if not c:
                return buf
            buf += c
        return buf


def _paths(i):
    r, b, w = i["ret"], i["bun"], i["wp"]
    p = ["", ".", "..", "./", "../", "%2e", "%2e%2e", "%2e%2e/", "..%2f", "..%2f..", "%2e%2e%2f..", "..;",
         "...", "\\..", "/", "//", "./d", "../d", "../throway/", "d", "d/", "d//", "d/.", "d/..", "d/./",
         "d/../", "d/%2e%2e", "d/%2e", "d/../..", "d/..%2f..", "d/%00", "pics", "pics/", "pics/.",
         "pics/..", "pics/g", "pics/g/", "pics/g/..", "pics/i/..", "pics/i/%2e%2e%2f..", "pics/%2e%2e",
         ".users-auth.json", ".auth.json", ".idem.json", ".canary", "%2ecanary", "d/.canary", ".canary/",
              "sibling", "../sibling", "%00", "x%00y",
         "d/.meta", "d/..meta", "../outside.txt", "..%2foutside.txt"]
    for x in (r, b):
        p += [f"{x}.meta", f"{x}%2emeta", f"{x}/.", f"{x}/..", f"{x}/%2e%2e", f"{x}/..%2f.canary",
             x, f"{x}/", f"{x}.meta/", f"{x}.history", f"./{x}", f"{x}/{x}.meta"]
    x = w
    p += [f"d/{x}", f"d/{x}/", f"d/{x}/a.txt", f"d/{x}/{x}.meta", f"d/{x}/{x}%2emeta",
         f"d/{x}/{x}.history", f"d/{x}/.", f"d/{x}/..", f"d/{x}/%2e%2e", f"d/{x}/..%2f..%2f.canary",
         f"d/{x}//a.txt", f"d/./{x}", f"d/{x}/./a.txt", f"d/%2e%2e/{b}", f"d/../{b}",
         f"d/open-dir/../{x}/a.txt", f"d/open-dir/..%2f{x}%2fa.txt", "d/open-dir/open-dir.meta",
         "d/open-dir/open-dir%2emeta"]
    return p


@pytest.mark.parametrize("method", METHODS)
def test_attack_matrix(tmp_path, method):
    tmp = str(tmp_path)
    s, ids = _seed(tmp)
    try:
        ref, old, n = _tree(tmp, s.root), time.time() - 30 * 86400, 0
        aged = [tmp, s.root] + [os.path.join(s.root, x) for x in ("d", "pics", ids["bun"])]
        for p in _paths(ids):
            for q in QUERIES:
                for d in aged:
                    os.utime(d, (old, old))
                n += 1
                res = _raw(s.port, n, method, f"/{p}{q}", b"EVIL" if method[0] == "P" else b"")
                where = f"{method} /{p}{q}"
                assert res.startswith(b"HTTP/1.1 "), f"{where}: keine Antwort"
                assert not res.startswith((b"HTTP/1.1 500", b"HTTP/1.1 429")), f"{where}: {res[:40]!r}"
                assert SECRET.encode() not in res, f"{where}: Interna lesbar"
                now = _tree(tmp, s.root)
                assert {k: now.get(k) for k in ref} == ref, f"{where}: Fremdes veraendert/geloescht"
    finally:
        s.stop()


def test_remove_tree_only_real_children(tmp_path):
    from throway import storage
    root = tmp_path / "root"
    for d in ("obj", "d/key", "pics"):
        (root / d).mkdir(parents=True)
    (tmp_path / "sibling").mkdir()
    (root / "link").symlink_to(tmp_path / "sibling")
    for bad in ("", ".", "..", "../sibling", "d", "pics", "d/..", "obj/../..", "link"):
        assert storage.remove_tree(os.path.join(str(root), bad), str(root)) is False, bad
    assert (tmp_path / "sibling").is_dir() and (root / "d/key").is_dir()
    assert storage.remove_tree(str(root / "obj"), str(root)) and not (root / "obj").exists()
    assert storage.remove_tree(str(root / "d/key"), str(root)) and not (root / "d/key").exists()
