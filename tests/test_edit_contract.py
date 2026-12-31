"""1.64.0 Edit-Vertrag — create-on-PUT (201), prepend, rename, History fuer
Einzeldateien, POST /render, unbekannte Flags -> 400.

Review 2026-12-09 (live): PUT auf eine fehlende Dir-Datei -> 404, kein
Rename, keine Single-File-History (GET /<id>/history lieferte die Datei),
kein Render-Endpunkt, ?mode=prepend wurde still ignoriert.
Die Tabellen sind der Vertrag; der Code ist nur die Engine.
"""
import json

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}
TXT = {"User-Agent": "curl/8.0", "Content-Type": "text/plain"}
NAV = {"User-Agent": "Mozilla/5.0 Chrome/131",
       "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}


def hdr(h, name):
    for k, v in h.items():
        if k.lower() == name.lower():
            return v
    return None


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "main")
    yield s
    s.stop()


@pytest.fixture
def dir_with_file(srv):
    srv.post("/?dir=1&name=edit-dir-1")
    body, ctype = multipart([("a.txt", b"one\n", "text/plain")])
    assert srv.post("/d/edit-dir-1", data=body, headers={"Content-Type": ctype})[0] == 200
    return srv


# ---------------------------------------------------------------- create-on-PUT

def test_put_creates_missing_dir_file_with_201(dir_with_file):
    srv = dir_with_file
    st, h, raw = srv.put("/d/edit-dir-1/new.md", data=b"# hi\n",
                         headers={"User-Agent": "curl/8.0", "Content-Type": "text/markdown; charset=utf-8"})
    assert st == 201, raw
    d = json.loads(raw)
    assert d["dir"] is True and hdr(h, "ETag") and hdr(h, "Location").endswith("/d/edit-dir-1/new.md")
    names = {f["name"]: f for f in d["files"]}
    assert names["new.md"]["content_type"] == "text/markdown" and names["new.md"]["editable"] is True
    st, _, got = srv.get("/d/edit-dir-1/new.md", headers=AGENT)
    assert got == b"# hi\n"
    st, _, h = srv.get("/d/edit-dir-1/history", headers=AGENT)
    e = json.loads(h)["history"][0]
    assert e["action"] == "add" and e["file"] == "new.md" and e["via"] == "put" and e["added_bytes"] == 5
    # zweiter PUT auf die jetzt existierende Datei: 200 (kein 201)
    st, _, _ = srv.put("/d/edit-dir-1/new.md", data=b"# hi 2\n", headers=TXT)
    assert st == 200


# (Label, Anfrage-Erzeuger, erwarteter Status, erwarteter code)
CREATE_CASES = [
    ("if-match-star-on-missing", lambda s: s.put("/d/edit-dir-1/x.txt?_=" + "1", data=b"x", headers={**TXT, "If-Match": "*"}), 412, "precondition_failed"),
    ("reserved-suffix", lambda s: s.put("/d/edit-dir-1/evil.meta", data=b"x", headers=TXT), 404, "not_found"),
    ("patch-on-missing", lambda s: s.patch("/d/edit-dir-1/y.txt", data=b"x", headers=TXT), 404, "not_found"),
    ("unknown-flag", lambda s: s.put("/d/edit-dir-1/z.txt?foo=1", data=b"x", headers=TXT), 400, "bad_request"),
    ("bad-mode", lambda s: s.patch("/d/edit-dir-1/a.txt?mode=xyz", data=b"x", headers=TXT), 400, "bad_request"),
    ("too-large", lambda s: s.put("/d/edit-dir-1/big.txt", data=b"x" * (5 * 1024 * 1024 + 1), headers=TXT), 413, "too_large"),
]


def test_create_edge_cases_table(dir_with_file):
    srv = dir_with_file
    for label, call, code, err in CREATE_CASES:
        st, _, raw = call(srv)
        d = json.loads(raw)
        assert st == code, (label, st, raw[:120])
        assert d["code"] == err, (label, d)
        assert "hint" in d, label


def test_prepend_on_dir_file_and_single_file(dir_with_file):
    srv = dir_with_file
    st, _, _ = srv.patch("/d/edit-dir-1/a.txt?mode=prepend", data=b"top\n", headers=TXT)
    assert st == 200
    st, _, got = srv.get("/d/edit-dir-1/a.txt", headers=AGENT)
    assert got == b"top\none\n"
    st, _, raw = srv.post("/?name=s.txt", data=b"body\n", headers=TXT)
    fid = json.loads(raw)["id"]
    st, _, _ = srv.patch(f"/{fid}?mode=prepend", data=b"head\n", headers=TXT)
    assert st == 200
    st, _, got = srv.get(f"/{fid}", headers=AGENT)
    assert got == b"head\nbody\n"
    st, _, raw = srv.get(f"/{fid}/history", headers=AGENT)
    actions = [e["action"] for e in json.loads(raw)["history"]]
    assert actions == ["prepend"]


# ---------------------------------------------------------------- rename

def test_rename_dir_file_and_single_file(dir_with_file):
    srv = dir_with_file
    body, ctype = multipart([("b.txt", b"two\n", "text/plain")])
    srv.post("/d/edit-dir-1", data=body, headers={"Content-Type": ctype})
    st, _, raw = srv.post("/d/edit-dir-1/a.txt?rename=first.txt", headers=AGENT)
    assert st == 200
    assert {f["name"] for f in json.loads(raw)["files"]} == {"first.txt", "b.txt"}
    st, _, got = srv.get("/d/edit-dir-1/first.txt", headers=AGENT)
    assert got == b"one\n"
    st, _, raw = srv.get("/d/edit-dir-1/history", headers=AGENT)
    e = json.loads(raw)["history"][0]
    assert e["action"] == "rename" and e["file"] == "first.txt" and e["from"] == "a.txt"
    # Kollision -> 400, nichtsveraendert
    st, _, raw = srv.post("/d/edit-dir-1/first.txt?rename=b.txt", headers=AGENT)
    assert st == 400 and "already exists" in json.loads(raw)["error"]
    assert srv.get("/d/edit-dir-1/first.txt", headers=AGENT)[2] == b"one\n"
    # ungueltiger Name -> 400
    assert srv.post("/d/edit-dir-1/first.txt?rename=x.meta", headers=AGENT)[0] == 400
    # Einzeldatei
    st, _, raw = srv.post("/?name=old.txt", data=b"x", headers=TXT)
    fid = json.loads(raw)["id"]
    st, _, raw = srv.post(f"/{fid}?name=new%20name.txt", headers=AGENT)
    assert st == 200 and json.loads(raw)["name"] == "new name.txt"
    assert srv.get(f"/{fid}?edit=1", headers=NAV)[2].decode().count("new name.txt") >= 1


# ---------------------------------------------------------------- history single

def test_history_for_single_files(srv):
    st, _, raw = srv.post("/?name=h.txt", data=b"v1\n", headers=TXT)
    fid = json.loads(raw)["id"]
    st, _, raw = srv.get(f"/{fid}/history", headers=AGENT)
    assert st == 200 and json.loads(raw) == {"id": fid, "history": [], "total": 0}
    srv.put(f"/{fid}", data=b"v2\n", headers=TXT)
    srv.patch(f"/{fid}", data=b"v3\n", headers=TXT)
    srv.patch(f"/{fid}?mode=prepend", data=b"v0\n", headers=TXT)
    st, _, raw = srv.get(f"/{fid}/history", headers=AGENT)
    h = json.loads(raw)
    assert [e["action"] for e in h["history"]] == ["prepend", "append", "put"]
    assert h["history"][2]["old_bytes"] == 3 and h["history"][2]["new_bytes"] == 3
    st, _, body = srv.get(f"/{fid}/history", headers=NAV)
    assert body.startswith(b"<!doctype html>") and b"prepended" in body and b"History" in body
    srv.delete(f"/{fid}", headers=AGENT)
    st, _, _ = srv.get(f"/{fid}/history", headers=AGENT)
    assert st == 404                                   # Sidecar ist mit weg


# ---------------------------------------------------------------- render

# (Label, Markdown, muss enthalten, darf nicht enthalten)
RENDER_CASES = [
    ("heading", b"# Title\n\n**bold**", ["<h1", "<strong>bold</strong>"], []),
    ("script-escaped", b"<script>alert(1)</script>", ["&lt;script&gt;"], ["<script>"]),
    ("js-link-guarded", b"[x](javascript:alert(1))", [], ["href=\"javascript:"]),
    ("list+code", b"- a\n- b\n\n```\nprint(1)\n```", ["<li>", "<pre>"], []),
]


@pytest.mark.parametrize("label,md,must,mustnot", RENDER_CASES, ids=[c[0] for c in RENDER_CASES])
def test_render_endpoint(srv, label, md, must, mustnot):
    st, h, raw = srv.post("/render", data=md, headers={**TXT, "Accept": "application/json"})
    assert st == 200, label
    html = json.loads(raw)["html"]
    for m in must:
        assert m in html, (label, m)
    for m in mustnot:
        assert m not in html, (label, m)
    assert "/help/markdown" in hdr(h, "Link")


def test_render_limits_and_spec(srv):
    st, _, raw = srv.post("/render", data=b"x" * (256 * 1024 + 1), headers=TXT)
    assert st == 413
    st, _, raw = srv.get("/api", headers=AGENT)
    eps = json.loads(raw)["endpoints"]
    for k in ("render", "rename_file", "rename_dir_file"):
        assert k in eps and eps[k]["ns"] in ("core",) and eps[k]["help"], k
    assert eps["render"]["help"].endswith("/help/markdown")
    assert "201" in eps["edit_dir_file"]["note"] and "prepend" in eps["append_text"]["note"]


@pytest.mark.parametrize("path", ["/?name=file.txt", "/file.txt?name=file.txt"])
def test_put_upload_attempt_names_the_post_command(tmp_path, path):
    """curl -T sendet PUT (je nach curl-Version mit angehaengtem Dateinamen)."""
    s = Server(str(tmp_path))
    try:
        st, _, body = s.put(path, data=b"x", headers={"User-Agent": "curl/8"})
        assert st == 404 and "--data-binary @file.txt" in json.loads(body)["hint"]
    finally:
        s.stop()


@pytest.mark.parametrize("sent", ["application/x-www-form-urlencoded", "application/octet-stream", None])
@pytest.mark.parametrize("name", ["notes.md", "Makefile"])
def test_put_created_text_stays_editable_with_client_default_type(srv, name, sent):
    """1.87.11: curl's default type (--data-binary: form, -T: none) was stored
    as the file's type — created with 201, every later write was a 400."""
    d = f"ct-{name.split('.')[0].lower()}-{(sent or 'none').rsplit('/')[-1][:5]}"
    h = {**AGENT, **({"Content-Type": sent} if sent else {})}
    assert srv.post(f"/?dir=1&name={d}", headers=AGENT)[0] == 200
    assert srv.put(f"/d/{d}/{name}", b"eins", h)[0] == 201
    assert srv.put(f"/d/{d}/{name}", b"zwei", h)[0] == 200
    f = json.loads(srv.get(f"/d/{d}", headers=AGENT)[2])["files"][0]
    assert f["editable"] is True


def test_put_created_binary_and_explicit_types_are_kept(srv):
    assert srv.post("/?dir=1&name=ct-keep", headers=AGENT)[0] == 200
    raw = {**AGENT, "Content-Type": "application/octet-stream"}
    assert srv.put("/d/ct-keep/blob", b"\x00\xff\x01", raw)[0] == 201
    assert srv.put("/d/ct-keep/blob", b"x", raw)[0] == 400
    assert srv.put("/d/ct-keep/data", b"{}", {**AGENT, "Content-Type": "application/json"})[0] == 201
    assert srv.get("/d/ct-keep/data", headers=AGENT)[1]["Content-Type"].startswith("application/json")
