"""Public spam flagging & admin moderation (1.78.0) — behavior tests.

Contract under test:
- POST /browse/flag reports live files, bundles, dirs and galleries, listed
  or not (since 1.82.0); missing objects return 404;
  invalid kind/id returns 400.
- Deduplicated per reporter (pseudonymous IP hash; raw IP never stored);
  auto-hides at THROWAWAY_SPAM_HIDE_THRESHOLD across /, /browse, /d, /pics.
- Retained (operator-pinned) objects are exempt from auto-hide.
- Admin auth via THROWAWAY_ADMIN_TOKEN or THROWAWAY_RETAIN_TOKEN (Bearer,
  X-Throway-Admin, or HttpOnly cookie after POST /admin/login).
- GET /admin (JSON for agents, login/dashboard for browsers, noindex).
- POST /admin/action: delete, unlist, dismiss across ALL 4 kinds;
  HTML escaping on reasons/names; POST /admin never creates a file.
- /api endpoints + /help/moderation + node --check on rendered JS.
"""
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import urllib.parse as u
import zlib

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}
BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15"}
ADMIN = {"Authorization": "Bearer admintok", **AGENT}
RETAIN = {"Authorization": "Bearer retaintok", **AGENT}


def _tiny_png(rgb=(255, 0, 0)):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    raw = zlib.compress(b"\x00" + bytes(rgb))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "mod", env_extra={
        "THROWAWAY_ADMIN_TOKEN": "admintok",
        "THROWAWAY_RETAIN_TOKEN": "retaintok",
        "THROWAWAY_SPAM_HIDE_THRESHOLD": "2",
    })
    yield s
    s.stop()


def _flag(srv, kind, obj_id, reason="", ip="10.0.0.1"):
    body = json.dumps({"kind": kind, "id": obj_id, "reason": reason}).encode()
    return srv.jpost("/browse/flag", data=body, headers={
        "Content-Type": "application/json",
        "X-Forwarded-For": ip,
        **AGENT,
    })


def _action(srv, action, kind, obj_id, headers=ADMIN):
    body = json.dumps({"action": action, "kind": kind, "id": obj_id}).encode()
    return srv.jpost("/admin/action", data=body, headers={
        "Content-Type": "application/json",
        **headers,
    })


def test_flag_dedup_and_no_raw_ip_stored(srv):
    pub = srv.jpost("/?name=spam.txt&listed=1", data=b"buy now")[1]
    priv = srv.jpost("/?name=secret.txt", data=b"private")[1]

    # Unlisted is reportable since 1.82.0, missing -> 404
    assert _flag(srv, "file", priv["id"])[0] == 200
    assert _flag(srv, "file", "nonexistent1234")[0] == 404
    # Invalid kind / traversal -> 400
    assert _flag(srv, "bogus", pub["id"])[0] == 400
    assert _flag(srv, "file", "../etc/passwd")[0] == 400

    # First flag from reporter A
    st, r1 = _flag(srv, "file", pub["id"], reason="casino spam", ip="203.0.113.42")
    assert st == 200 and r1["flagged"] is True and r1["already_flagged"] is False
    assert r1["flags"] == 1 and r1["hidden"] is False

    # Same reporter again -> idempotent, count stays 1
    st, r2 = _flag(srv, "file", pub["id"], reason="still spam", ip="203.0.113.42")
    assert st == 200 and r2["already_flagged"] is True and r2["flags"] == 1

    # Raw IP must never appear in .flags.meta
    raw_flags = (Path(srv.root) / ".flags.meta").read_text(encoding="utf-8")
    assert "203.0.113.42" not in raw_flags


def test_auto_hide_across_all_surfaces_and_retained_exempt(srv):
    f_pub = srv.jpost("/?name=spam-file.txt&listed=1", data=b"x")[1]
    f_ret = srv.jpost("/?name=pinned.txt&listed=1", data=b"ok", headers=RETAIN)[1]
    d_pub = srv.jpost("/?dir=1&name=spam-dir&listed=1", data=b"")[1]
    g_pub = srv.jpost("/pics?create=1&name=spam-gal&listed=1", data=b"")[1]

    # Flag each from 2 distinct reporters (threshold=2)
    for kind, oid in (("file", f_pub["id"]), ("file", f_ret["id"]),
                      ("dir", d_pub["id"]), ("gallery", g_pub["id"])):
        st1, r1 = _flag(srv, kind, oid, reason="spam", ip="198.51.100.1")
        st2, r2 = _flag(srv, kind, oid, reason="spam", ip="198.51.100.2")
        assert st1 == 200 and st2 == 200 and r2["flags"] == 2
        if oid == f_ret["id"]:
            assert r2["hidden"] is False, "retained objects must never auto-hide"
        else:
            assert r2["hidden"] is True

    # Auto-hidden items disappear from /browse, /d, /pics, and homepage /
    browse_ids = {e["id"] for e in json.loads(srv.get("/browse", headers=AGENT)[2])["items"]}
    assert browse_ids == {f_ret["id"]}
    assert json.loads(srv.get("/d", headers=AGENT)[2])["dirs"] == []
    assert json.loads(srv.get("/pics", headers=AGENT)[2])["galleries"] == []
    home_html = srv.get("/", headers=BROWSER)[2].decode("utf-8")
    assert "pinned.txt" in home_html
    assert "spam-file.txt" not in home_html and "spam-dir" not in home_html and "spam-gal" not in home_html

    # Admin still sees all 4 in /admin queue
    st, _, raw = srv.get("/admin", headers=ADMIN)
    assert st == 200
    adm = json.loads(raw)
    assert adm["counts"]["flagged"] == 4 and adm["counts"]["hidden"] == 3

    # Dismissing spam-file restores it to /browse immediately
    st, act = _action(srv, "dismiss", "file", f_pub["id"])
    assert st == 200 and act["ok"] is True
    browse_ids2 = {e["id"] for e in json.loads(srv.get("/browse", headers=AGENT)[2])["items"]}
    assert f_pub["id"] in browse_ids2


def test_admin_unlist_and_delete_across_all_four_kinds(srv):
    # Create one public object of each kind for unlist, and one of each kind for delete
    f_u = srv.jpost("/?name=u-file.txt&listed=1", data=b"u")[1]
    f_d = srv.jpost("/?name=d-file.txt&listed=1", data=b"d")[1]

    b_data, b_ct = multipart([("a.txt", b"a", "text/plain"), ("b.txt", b"b", "text/plain")])
    bun_u = srv.jpost("/?listed=1", data=b_data, headers={"Content-Type": b_ct})[1]
    bun_d = srv.jpost("/?listed=1", data=b_data, headers={"Content-Type": b_ct})[1]

    d_u = srv.jpost("/?dir=1&name=u-dir-one&listed=1", data=b"")[1]
    d_d = srv.jpost("/?dir=1&name=d-dir-two&listed=1", data=b"")[1]

    g_u = srv.jpost("/pics?create=1&name=u-gal-one&listed=1", data=b"")[1]
    g_d = srv.jpost("/pics?create=1&name=d-gal-two&listed=1", data=b"")[1]
    pic = srv.jpost(f"/pics/g/{g_d['id']}?name=p.png", data=_tiny_png(),
                    headers={"Content-Type": "image/png"})[1]

    # Retain token also works as admin credential!
    for kind, oid in (("file", f_u["id"]), ("bundle", bun_u["id"]),
                      ("dir", d_u["id"]), ("gallery", g_u["id"])):
        st, res = _action(srv, "unlist", kind, oid, headers=RETAIN)
        assert st == 200 and res["ok"] is True

    # Unlisted items are gone from /browse, but their direct URLs still resolve
    browse_ids = {e["id"] for e in json.loads(srv.get("/browse", headers=AGENT)[2])["items"]}
    for oid in (f_u["id"], bun_u["id"], d_u["id"], g_u["id"]):
        assert oid not in browse_ids
    assert srv.get(f"/{f_u['id']}", headers=AGENT)[0] == 200
    assert srv.get(f"/d/{d_u['id']}", headers=AGENT)[0] == 200
    assert srv.get(f"/pics/g/{g_u['id']}", headers=AGENT)[0] == 200

    # Delete permanently removes all 4 kinds (including gallery images)
    for kind, oid in (("file", f_d["id"]), ("bundle", bun_d["id"]),
                      ("dir", d_d["id"]), ("gallery", g_d["id"])):
        st, res = _action(srv, "delete", kind, oid, headers=ADMIN)
        assert st == 200 and res["ok"] is True

    assert srv.get(f"/{f_d['id']}", headers=AGENT)[0] == 404
    assert srv.get(f"/{bun_d['id']}", headers=AGENT)[0] == 404
    assert srv.get(f"/d/{d_d['id']}", headers=AGENT)[0] == 404
    assert srv.get(f"/pics/g/{g_d['id']}", headers=AGENT)[0] == 404
    assert srv.get(f"/pics/i/{pic['id']}", headers=AGENT)[0] == 404
    assert json.loads(srv.get("/browse", headers=AGENT)[2])["total"] == 0


def test_admin_auth_browser_cookie_xss_noindex_and_post_guard(srv):
    # Agent without / with wrong token -> 401
    assert srv.get("/admin", headers=AGENT)[0] == 401
    assert srv.get("/admin", headers={"Authorization": "Bearer wrong", **AGENT})[0] == 401
    assert _action(srv, "delete", "file", "abc", headers=AGENT)[0] == 401

    # POST /admin or /admin/bogus -> 404 and stores nothing
    st, _, _ = srv.post("/admin", data=b"junk", headers=AGENT)
    assert st == 404
    st, _, _ = srv.post("/admin/bogus", data=b"junk", headers=AGENT)
    assert st == 404

    # Seed a flagged item with XSS payloads in name and reason
    f = srv.jpost("/?name=bad<img>.txt&listed=1", data=b"x")[1]
    assert _flag(srv, "file", f["id"], reason="<script>alert(1)</script>")[0] == 200

    # Browser GET /admin without cookie -> login form + noindex
    st, hdrs, raw = srv.get("/admin", headers=BROWSER)
    assert st == 200
    assert "noindex" in {k.lower(): v for k, v in hdrs.items()}.get("x-robots-tag", "").lower()
    assert b"id='adminToken'" in raw

    # Wrong token login -> 401
    st, _, _ = srv.post("/admin/login", data=b"token=nope",
                        headers={"Content-Type": "application/x-www-form-urlencoded", **BROWSER})
    assert st == 401

    # Valid login -> 303 + HttpOnly cookie
    st, hdrs, _ = srv.post("/admin/login", data=b"token=admintok",
                           headers={"Content-Type": "application/x-www-form-urlencoded", **BROWSER})
    assert st == 303
    sc = {k.lower(): v for k, v in hdrs.items()}.get("set-cookie", "")
    assert "ta_admin_session=" in sc and "HttpOnly" in sc and "admintok" not in sc
    cookie = sc.split(";", 1)[0]

    # Dashboard renders escaped name & reason
    st, _, raw = srv.get("/admin", headers={"Cookie": cookie, **BROWSER})
    assert st == 200
    html = raw.decode("utf-8")
    assert "bad&lt;img&gt;.txt" in html and "bad<img>.txt" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html and "<script>alert(1)</script>" not in html

    # Browser form action (unlist) -> 303 redirect back to /admin
    form_body = u.urlencode({"action": "unlist", "kind": "file", "id": f["id"]}).encode()
    st, hdrs, _ = srv.post("/admin/action", data=form_body, headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "Cookie": cookie,
        **BROWSER,
    })
    assert st == 303 and "/admin" in {k.lower(): v for k, v in hdrs.items()}.get("location", "")
    assert json.loads(srv.get("/browse", headers=AGENT)[2])["total"] == 0

    # Logout clears cookie
    st, hdrs, _ = srv.post("/admin/logout", data=b"", headers={"Cookie": cookie, **BROWSER})
    assert st == 303 and "Max-Age=0" in {k.lower(): v for k, v in hdrs.items()}.get("set-cookie", "")


def test_admin_status_line_only_for_the_admin(srv):
    """1.83.0: small status on our overview pages, never on uploads."""
    body, ct = multipart([("a.txt", b"<main>mine</main>", "text/plain")])
    srv.jpost("/?dir=1&name=bar-dir", data=body, headers={"Content-Type": ct, **AGENT})
    page = srv.jpost("/?name=p.html", data=b"<html><body><main>x</main></body></html>", headers=RETAIN)[1]["id"]
    nav = {**BROWSER, "Accept": "text/html"}
    st, hd, _ = srv.post("/admin/login", data=b"token=admintok",
                         headers={"Content-Type": "application/x-www-form-urlencoded", **BROWSER})
    sc = {k.lower(): v for k, v in hd.items()}["set-cookie"]
    assert "Path=/throway;" in sc and "SameSite=Lax" in sc
    adm = {**nav, "Cookie": sc.split(";", 1)[0]}
    ours = ("/", "/browse", "/d", "/pics", "/d/bar-dir")
    for path in ours:
        assert b"adminbar" not in srv.get(path, headers=nav)[2], path
        assert b"adminbar" not in srv.get(path, headers={**nav, "Cookie": "ta_admin_session=nope"})[2]
        assert "currently 0 items flagged for review" in srv.get(path, headers=adm)[2].decode(), path
    assert b"adminbar" not in srv.get(f"/{page}", headers=adm)[2]
    f = srv.jpost("/?name=x.txt", data=b"x")[1]["id"]
    assert _flag(srv, "file", f)[0] == 200
    for path in (*ours, "/admin"):
        assert "Logged in as admin · currently 1 item flagged for review" in srv.get(path, headers=adm)[2].decode()
    srv.delete(f"/{f}")
    assert "currently 0 items" in srv.get("/", headers=adm)[2].decode()


def test_api_help_and_js_syntax(srv):
    spec = json.loads(srv.get("/api", headers=AGENT)[2])
    ep = spec["endpoints"]
    for name in ("flag_public", "admin_queue", "admin_action"):
        assert name in ep and ep[name]["help"].endswith("/help/moderation")
    st, _, body = srv.get("/help/moderation", headers=AGENT)
    assert st == 200 and b"POST" in body and b"/browse/flag" in body and b"/admin/action" in body

    # Verify /browse inline JS parses cleanly with node --check
    srv.jpost("/?name=ok.txt&listed=1", data=b"hi")
    page = srv.get("/browse", headers=BROWSER)[2].decode("utf-8")
    assert "class='flagbtn'" in page
    if shutil.which("node"):
        scripts = re.findall(r"<script(?: nonce=[^>]*)?>(.*?)</script>", page, re.S)
        assert scripts
        for js in scripts:
            r = subprocess.run(["node", "--check"], input=js.encode("utf-8"),
                               capture_output=True, timeout=10)
            assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
