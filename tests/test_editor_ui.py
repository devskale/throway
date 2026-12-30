"""1.65.0 — der Editor: sticky Toolbar, Zeilennummern, Statuszeile, Draft-
Autosave, Tab, Markdown-Preview (POST /render), Konflikt-Pane, Format-
Buttons, Fullscreen/Schrift; Create-Modus per ?edit=1 auf fehlende Datei;
Dir-Seite mit new file + rename. JS-Verhalten beweisen die Browser-Flows
(scripts/browser-probe.py); hier Markup + HTTP-Vertrag + node --check."""
import json
import re
import subprocess
import tempfile

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}
NAV = {"User-Agent": "Mozilla/5.0 Chrome/131",
       "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}


def _node_check(html):
    for s in re.findall(r"<script(?: nonce=[^>]*)?>(.*?)</script>", html, flags=re.S):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
            f.write(s)
        r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "main")
    yield s
    s.stop()


@pytest.fixture
def ws(srv):
    srv.post("/?dir=1&name=editor-ui-1")
    body, ctype = multipart([("doc.md", b"# T\n\ntext\n", "text/markdown"),
                             ("n.txt", b"plain\n", "text/plain")])
    assert srv.post("/d/editor-ui-1", data=body, headers={"Content-Type": ctype})[0] == 200
    return srv


# Editor-Marker: (id/substring, Markdown-Editor, Text-Editor)
EDITOR_MARKERS = [
    ("id=save", True, True), ("id=append", True, True), ("id=gutter", True, True),
    ("id=conflict", True, True), ("id=theirs", True, True), ("id=overwrite", True, True),
    ("id=reload", True, True), ("id=fs", True, True), ("id=fontplus", True, True),
    ("throway-draft:", True, True), ("insert('  ')", True, True), ("If-Match", True, True),
    ("/render", True, True), ("class=fmtdesk", True, True), ("data-wrap='**'", True, True),
    ("discard", True, True), ("id=pv ", True, False), ('"md": true', True, False),
]


def test_editor_markup_markdown_vs_text(ws):
    srv = ws
    pages = {}
    for key, path in (("md", "/d/editor-ui-1/doc.md?edit=1"), ("txt", "/d/editor-ui-1/n.txt?edit=1")):
        st, _, body = srv.get(path, headers=NAV)
        assert st == 200
        _node_check(body.decode())
        pages[key] = body.decode()
    for marker, in_md, in_txt in EDITOR_MARKERS:
        assert (marker in pages["md"]) == in_md, marker
        assert (marker in pages["txt"]) == in_txt, marker
    assert "preview" in pages["md"] and "view" in pages["md"] and "/history" in pages["md"]
    assert "# T" in pages["md"] and "body.editor" in pages["md"]


def test_single_file_editor_has_history_link_and_markdown_flag(srv):
    st, _, raw = srv.post("/?name=s.md", data=b"# s\n", headers={"User-Agent": "curl/8.0", "Content-Type": "text/markdown"})
    fid = json.loads(raw)["id"]
    st, _, body = srv.get(f"/{fid}?edit=1", headers=NAV)
    h = body.decode()
    assert f"/{fid}/history" in h and '"md": true' in h and "id=pv " in h
    _node_check(h)
    srv.delete(f"/{fid}", headers=AGENT)


def test_create_mode_for_missing_dir_file(ws):
    srv = ws
    st, _, body = srv.get("/d/editor-ui-1/new.md?edit=1", headers=NAV)
    assert st == 200
    h = body.decode()
    assert "new <span class=fname>new.md</span>" in h and '"etag": null' in h and 'id=pv ' in h
    _node_check(h)
    # ohne edit=1 und fuer Agents weiterhin 404 (Vertrag unveraendert)
    assert srv.get("/d/editor-ui-1/new.md", headers=NAV)[0] == 404
    assert srv.get("/d/editor-ui-1/new.md?edit=1", headers=AGENT)[0] == 404
    assert srv.get("/d/editor-ui-1/evil.meta?edit=1", headers=NAV)[0] == 404


def test_dir_page_has_new_file_and_rename(ws):
    srv = ws
    st, _, body = srv.get("/d/editor-ui-1", headers=NAV)
    h = body.decode()
    _node_check(h)
    assert "id=newfile" in h and h.count("data-ren=") == 2 and "?rename=" in h and "?edit=1" in h
    assert ".btn.ghost{" in h
