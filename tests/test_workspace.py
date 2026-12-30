"""1.60.0 workspace — Browser-Flaechen zeigen die Affordanzen, die die API hat.

Review 2026-12-09: die Dir-Seite war read-only (0 Buttons), Textdateien
liefen roh, der Browser-404 war 43 Bytes JSON, die History zeigte
"added ? bytes", die Homepage hatte kein No-JS-Fallback.
Quelle: .work/issues/active/workspace.md.

Diese Tests sind das Sicherheitsnetz (Markup + HTTP-Verhalten); der
Beweis der JS-Flows (Klick, fetch, Reload) laeuft ueber
scripts/browser-probe.py gegen ein echtes Chrome (CODING_RULES).
"""
import json
import re
import subprocess
import tempfile

import pytest

from conftest import Server, multipart

BROWSER = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
NAV = {"User-Agent": BROWSER,
       "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
FETCH = {"User-Agent": BROWSER, "Accept": "*/*"}
AGENT = {"User-Agent": "curl/8.0"}

# was die Dir-Seite je Datei an Actions tragen muss: (Typ, edit?, not-text-Seite?)
FILE_CASES = [("text/plain", True, False), ("image/png", False, False)]


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "main")
    yield s
    s.stop()


@pytest.fixture
def ws(srv):
    """Dir mit einer Text- und einer Binaerdatei."""
    srv.post("/?dir=1&name=ws-dir-1")
    body, ctype = multipart([("note.txt", b"hello\n", "text/plain"),
                             ("pic.png", b"\x89PNG\r\n\x1a\nxxxx", "image/png")])
    st, _, _ = srv.post("/d/ws-dir-1", data=body, headers={"Content-Type": ctype})
    assert st == 200
    return srv


def _node_check(html):
    """Jedes Inline-<script> der Seite muss parsen (wie test_pics)."""
    for s in re.findall(r"<script(?: nonce=[^>]*)?>(.*?)</script>", html, flags=re.S):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
            f.write(s)
        r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


# ---------------------------------------------------------------- Dir-Seite

def test_dir_page_is_a_workspace(ws):
    st, _, body = ws.get("/d/ws-dir-1", headers=NAV)
    assert st == 200
    h = body.decode()
    _node_check(h)
    assert "<form class=add" in h and "enctype=multipart/form-data" in h
    assert "name=f multiple" in h and "add files" in h
    for needle in ("?edit=1'>edit</a>", "?download=1'>raw</a>", "data-del='note.txt'",
                   "data-del='pic.png'", "data-del='.'", "delete dir", "copy link",
                   "<time datetime=", "expires ", "download as zip", "history"):
        assert needle in h, needle
    # edit nur fuer Text, raw/delete fuer alle
    assert h.count("?edit=1") >= 1 and h.count("data-del='") == 3
    assert "2 files" in h and "·" in h


def test_dir_page_write_protected_explains_and_takes_token(srv):
    st, _, raw = srv.post("/?dir=1&name=locked-ws&write=1")
    tok = json.loads(raw)["write_token"]
    st, _, body = srv.get("/d/locked-ws", headers=NAV)
    h = body.decode()
    assert "write-protected" in h and "id=wt" in h and "write token" in h
    _node_check(h)
    # 1.60.1: Token per Header, nie in der URL (Query-Strings landen in Logs)
    assert "X-Throway-Write" in h and "'?write='" not in h and "action=''" in h
    # der Header-Weg ist der, den die Seite per fetch nimmt — ohne ?write= in der URL
    body, ctype = multipart([("hdr.txt", b"h", "text/plain")])
    st, h3, _ = srv.post("/d/locked-ws", data=body,
                         headers={**NAV, "Content-Type": ctype, "X-Throway-Write": tok})
    assert st == 303 and h3["Location"].endswith("/d/locked-ws")
    body, ctype = multipart([("a.txt", b"a", "text/plain")])
    st, _, _ = srv.post("/d/locked-ws", data=body, headers={**NAV, "Content-Type": ctype})
    assert st == 401                              # ohne Token: Guard wie immer
    st, h2, _ = srv.post("/d/locked-ws?write=" + tok, data=body,
                         headers={**NAV, "Content-Type": ctype})
    assert st == 303 and h2["Location"].endswith("/d/locked-ws")   # mit Token: PRG
    srv.delete("/d/locked-ws", headers={"X-Throway-Write": tok})


def test_form_post_redirects_browser_navigations_only(ws):
    """PRG: Formular-Navigation (Accept: text/html) -> 303 zurueck zur Dir-Seite;
    fetch (Accept: */*) und Agenten bekommen JSON wie immer."""
    body, ctype = multipart([("second.txt", b"2", "text/plain")])
    st, h, _ = ws.post("/d/ws-dir-1", data=body, headers={**NAV, "Content-Type": ctype})
    assert st == 303 and h["Location"].endswith("/d/ws-dir-1")
    body, ctype = multipart([("third.txt", b"3", "text/plain")])
    st, _, raw = ws.post("/d/ws-dir-1", data=body, headers={**FETCH, "Content-Type": ctype})
    assert st == 200 and json.loads(raw)["dir"] is True
    body, ctype = multipart([("fourth.txt", b"4", "text/plain")])
    st, _, raw = ws.post("/d/ws-dir-1", data=body, headers={"Content-Type": ctype, **AGENT})
    assert st == 200 and json.loads(raw)["dir"] is True
    for f in ("second.txt", "third.txt", "fourth.txt"):
        st, _, got = ws.get(f"/d/ws-dir-1/{f}", headers=AGENT)
        assert st == 200, f
    # der Redirect fuehrt zu einer Seite, die die neue Datei listet
    st, _, body = ws.get("/d/ws-dir-1", headers=NAV)
    assert "second.txt" in body.decode() and "5 files" in body.decode()


def test_history_lists_bytes_for_adds(ws):
    st, _, body = ws.get("/d/ws-dir-1/history", headers=NAV)
    h = body.decode()
    assert "added 6 bytes" in h and "added 12 bytes" in h and "added ?" not in h


# ---------------------------------------------------------------- ?edit=1

def test_edit_page_for_dir_file_and_single_file(ws):
    st, _, body = ws.get("/d/ws-dir-1/note.txt?edit=1", headers=NAV)
    assert st == 200
    h = body.decode()
    _node_check(h)
    assert "<textarea id=t" in h and "hello\n" in h
    assert "'put':" in h.replace('"put":', "'put':") or '"put":' in h
    assert "ws-dir-1/note.txt" in h and "/history" in h and ">Save</button>" in h and "Append</button>" in h
    # die Stockierung bleibt unveraendert: roh weiter verfuegbar
    st, _, got = ws.get("/d/ws-dir-1/note.txt", headers=AGENT)
    assert st == 200 and got == b"hello\n"
    # Einzeldatei
    st, _, raw = ws.post("/?name=single.md", data=b"# hi\n")
    fid = json.loads(raw)["id"]
    st, _, body = ws.get(f"/{fid}?edit=1", headers=NAV)
    assert st == 200 and "<textarea id=t" in body.decode() and "# hi" in body.decode()
    _node_check(body.decode())
    ws.delete(f"/{fid}")


def test_editor_offers_token_field_only_for_protected_dirs(ws):
    st, _, body = ws.get("/d/ws-dir-1/note.txt?edit=1", headers=NAV)
    assert "id=wt" not in body.decode()
    st, _, raw = ws.post("/?dir=1&name=locked-ed&write=1")
    tok = json.loads(raw)["write_token"]
    body, ctype = multipart([("a.txt", b"a", "text/plain")])
    ws.post("/d/locked-ed?write=" + tok, data=body, headers={"Content-Type": ctype})
    st, _, body = ws.get("/d/locked-ed/a.txt?edit=1", headers=NAV)
    h = body.decode()
    assert "id=wt" in h and "X-Throway-Write" in h
    _node_check(h)
    # und der Server nimmt den Header fuer PUT (das, was der Editor schickt)
    st, _, _ = ws.put("/d/locked-ed/a.txt", data=b"b", headers={**FETCH, "X-Throway-Write": tok})
    assert st == 200
    assert ws.delete("/d/locked-ed", headers={"X-Throway-Write": tok})[0] == 200


def test_edit_page_flow_put_then_read(ws):
    """Editor-Semantik = PUT/PATCH-Contract: ersetzen, anhaengen, History."""
    st, _, _ = ws.put("/d/ws-dir-1/note.txt", data=b"replaced\n", headers=FETCH)
    assert st == 200
    st, _, _ = ws.patch("/d/ws-dir-1/note.txt", data=b"more\n", headers=FETCH)
    assert st == 200
    st, _, got = ws.get("/d/ws-dir-1/note.txt", headers=AGENT)
    assert got == b"replaced\nmore\n"
    st, _, body = ws.get("/d/ws-dir-1/history", headers=AGENT)
    actions = [e["action"] for e in json.loads(body)["history"]]
    assert "put" in actions and "append" in actions


def test_edit_flag_ignores_binaries_and_agents(ws):
    st, _, body = ws.get("/d/ws-dir-1/pic.png?edit=1", headers=NAV)
    assert st == 200 and "is not a text file" in body.decode() and "editable: false" in body.decode()
    st, _, got = ws.get("/d/ws-dir-1/pic.png?edit=1", headers=AGENT)
    assert st == 200 and got.startswith(b"\x89PNG")
    st, _, raw = ws.post("/?name=bin.png", data=b"\x89PNG\r\n\x1a\nxx")
    fid = json.loads(raw)["id"]
    st, _, body = ws.get(f"/{fid}?edit=1", headers=NAV)
    assert "is not a text file" in body.decode()
    st, _, got = ws.get(f"/{fid}?edit=1", headers=AGENT)
    assert got.startswith(b"\x89PNG")
    ws.delete(f"/{fid}")


# ---------------------------------------------------------------- HTML-404

def test_404_is_html_for_navigations_and_json_for_everyone_else(srv):
    for path in ("/0123456789abcdef", "/d/no-such-dir-xyz", "/no-such-page"):
        st, _, body = srv.get(path, headers=NAV)
        assert st == 404 and body.startswith(b"<!doctype html>"), path
        h = body.decode()
        assert "Link expired or not found" in h and "upload something new" in h
        _node_check(h)
        st, _, body = srv.get(path, headers=FETCH)
        assert st == 404 and json.loads(body)["code"] == "not_found", path
        st, _, body = srv.get(path, headers=AGENT)
        assert st == 404 and json.loads(body)["code"] == "not_found", path


def test_expired_object_gives_html_page_for_browsers(srv, tmp_path):
    """Der haeufigste menschliche 404: ein expiretes Objekt."""
    st, _, raw = srv.post("/?name=gone.txt", data=b"bye")
    fid = json.loads(raw)["id"]
    mp = srv.root + "/" + fid + ".meta"
    with open(mp, "r", encoding="utf-8") as f:
        m = json.load(f)
    m["expires"] = 1
    with open(mp, "w", encoding="utf-8") as f:
        json.dump(m, f)
    st, _, body = srv.get(f"/{fid}", headers=NAV)
    assert st == 404 and body.startswith(b"<!doctype html>") and b"Link expired" in body
    st, _, raw = srv.post("/?name=gone2.txt", data=b"bye")
    fid = json.loads(raw)["id"]
    mp = srv.root + "/" + fid + ".meta"
    with open(mp, "r", encoding="utf-8") as f:
        m = json.load(f)
    m["expires"] = 1
    with open(mp, "w", encoding="utf-8") as f:
        json.dump(m, f)
    st, _, body = srv.get(f"/{fid}", headers=AGENT)
    assert st == 404 and body == b"expired\n"        # Agenten: knapper Text wie seit jeher


# ---------------------------------------------------------------- Homepage

def store_version(srv):
    return json.loads(srv.get("/api")[2])["version"]


def test_polish_161(srv):
    """1.61.0: Taxonomie/Copy der Homepage, Dir-Seite (nowrap, File-Button,
    Danger, Icon), Editor (Save/Append, ⌘S, Ungespeichert-Warnung), 404."""
    st, _, body = srv.get("/", headers=NAV)
    h = body.decode()
    assert ">Photos</button>" in h                                    # 1.84.0: Alltagswort statt "Pics"
    import re as _re
    human = _re.sub(r"<details class='agents'>.*?</details>", "", h, flags=_re.S)
    assert "ttl=" not in human                                        # kein Jargon in Menschen-Text
    assert h.count(">v" + store_version(srv)) == 1 and h.index("class='status'") > h.index("<nav class='links'")
    assert "Choose files — or drop them here" in h and "class='pastehint'" in h
    assert "all galleries" in h
    srv.post("/?dir=1&name=polish-1")
    body, ctype = multipart([("n.txt", b"hi", "text/plain"), ("p.png", b"\x89PNG", "image/png")])
    srv.post("/d/polish-1", data=body, headers={"Content-Type": ctype})
    st, _, body = srv.get("/d/polish-1", headers=NAV)
    h = body.decode()
    _node_check(h)
    assert "white-space:nowrap;overflow-wrap:normal" in h      # „edit" bricht nicht mehr
    assert "class=filebtn" in h and "choose files<input type=file" in h   # natives Input hinter dem Button
    assert "class='lnk danger'" in h and "class='btn danger'" in h        # Delete rot
    assert "class=fico" in h                                           # Icon fuer Nicht-Bilder
    assert "file'+(n>1?'s':'')+' chosen'" in h                          # Datei-Zaehler im Label
    st, _, body = srv.get("/d/polish-1/n.txt?edit=1", headers=NAV)
    h = body.decode()
    _node_check(h)
    assert ">Save</button>" in h and "Append</button>" in h and "id=back" in h
    assert "e.metaKey||e.ctrlKey" in h                       # ⌘S dokumentweit
    assert "beforeunload" not in h and "confirm(" not in h  # 1.65: keine Leave-site-Dialogs mehr (Draft-Autosave)
    assert "height:100%" in h   # 1.65: Editor fuellt den Viewport
    st, _, body = srv.get("/nope-161", headers=NAV)
    h = body.decode()
    assert "Link expired or not found" in h and "how throway works" in h
    assert "<details class=agenthint" in h and "For scripts &amp; AI agents" in h


def test_dark_and_qr_163(srv):
    """1.63.0: Dark Mode per prefers-color-scheme (Variablen statt Hartfarben)
    und QR im Ergebnis (qrcodejs, progressive enhancement)."""
    st, _, css = srv.get("/assets/index.css", headers=NAV)
    c = css.decode()
    assert "prefers-color-scheme: dark" in c and "--tab-active:#1b2740" in c and "accent-color:var(--accent)" in c
    assert "background:var(--okbg)" in c and "#result .acts .btn{" in c and "color:#fff}" in c
    assert "#result .acts [data-del]{background:var(--bg);color:var(--danger)" in c and "#result .qrrow{" in c
    assert "#eff6ff" not in c.replace("--okbg:#eff6ff", "")          # Hartfarbe nur noch als Variable
    st, _, js = srv.get("/assets/index.js", headers=NAV)
    j = js.decode()
    assert "new QRCode(" in j and 'class=qr id=qr' in j and j.count('class=qr id=qr') == 1   # genau ein QR-Div
    assert '<div class=qrrow>\' + share + qr + \'</div>' in j
    st, _, h = srv.get("/", headers=NAV)
    assert "/assets/qrcode.min.js" in h.decode() and "cdn." not in h.decode()
    # Kern-Seiten: Basis-CSS traegt Dark + Danger-Variable, keine Hartfarben mehr
    srv.post("/?dir=1&name=dark-1")
    body, ctype = multipart([("n.txt", b"x", "text/plain")])
    srv.post("/d/dark-1", data=body, headers={"Content-Type": ctype})
    for p in ("/d/dark-1", "/d/dark-1/n.txt?edit=1", "/nope-dark"):
        st, _, body = srv.get(p, headers=NAV)
        t = body.decode()
        assert "prefers-color-scheme: dark" in t and "--danger:#f87171" in t, p
        assert t.count("#dc2626") == 1 and "--danger:#dc2626" in t and "background:#fff" not in t, p
    # /releases ist im Test-Fixture nicht renderbar (keine RELEASES.md im App-Copy)


def test_homepage_has_no_js_fallback_and_css_rules(srv):
    st, _, body = srv.get("/", headers=NAV)
    h = body.decode()
    assert st == 200
    assert "<form class='plain' method='post' enctype='multipart/form-data'" in h
    assert "no-JavaScript fallback" in h
    assert "index.js" in h and "dropzone" in h.lower()
    st, _, css = srv.get("/assets/index.css", headers=NAV)
    assert st == 200 and b"html.js .plain{display:none}" in css
    assert b"#result .acts" in css
    st, _, js = srv.get("/assets/index.js", headers=NAV)
    assert b"classList.add('js')" in js and b"copied" in js and b"data-del" in js
    assert b"fehler:" not in js and b"lade von" not in js   # Sprache einheitlich
