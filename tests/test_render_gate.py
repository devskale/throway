"""1.71.0 — HTML rendert nur mit Identitaet (Issue html-render-identitaet).

Anonymes HTML ist eine Datei, keine Seite: ohne "renderable" im Manifest
liefern File, Bundle und Dir-Datei attachment. Identitaet (Retain-Token
oder Account-Session) setzt das Flag bei Erzeugung und bei jedem Write
("identity implies renderable"); POST …?render=1 flippt Bestand.
Non-HTML bleibt inline. THROWAWAY_HTML_RENDER_AUTH=0 schaltet das Gate ab.
"""
import json

import pytest

from conftest import Server, multipart
from test_authreg import AUTH_ENV, _auth_srv_user

TOK = "render-gate-test-token"
AUTH = {"Authorization": f"Bearer {TOK}"}
BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/143.0"}
PAGE = b"<html><body><h1>page</h1></body></html>"


def _h(headers, name):
    low = name.lower()
    for k, v in headers.items():
        if k.lower() == low:
            return v
    return None


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(str(tmp_path_factory.mktemp("render")),
               env_extra={"THROWAWAY_RETAIN_TOKEN": TOK})
    yield s
    s.stop()


# --- single files -----------------------------------------------------------

def test_anonymous_html_is_a_download(srv):
    st, d = srv.upload_raw(PAGE, name="page.html")
    assert st == 200 and d["renderable"] is False and "render_hint" in d
    st, hd, body = srv.get(f"/{d['id']}", headers=BROWSER)
    assert st == 200
    assert _h(hd, "Content-Disposition").startswith("attachment;")
    assert _h(hd, "Content-Type").startswith("text/html")   # bytes stay what they are
    assert body == PAGE
    # agents get the same bytes (the download fact is not a UA split)
    st, _, body = srv.get(f"/{d['id']}", headers={"User-Agent": "curl/8.0"})
    assert st == 200 and body == PAGE


def test_non_html_stays_inline(srv):
    st, d = srv.upload_raw(b"hello", name="note.txt")
    assert st == 200 and d["renderable"] is False and "render_hint" not in d
    st, hd, _ = srv.get(f"/{d['id']}", headers=BROWSER)
    assert _h(hd, "Content-Disposition") == "inline"


def test_token_upload_renders(srv):
    st, d = srv.jpost("/?name=page.html", data=PAGE, headers=AUTH)
    assert st == 200 and d["renderable"] is True and "render_hint" not in d
    assert b"throway-bar" in srv.get(f"/{d['id']}", headers={**BROWSER, "Accept": "text/html"})[2]
    st, hd, body = srv.get(f"/{d['id']}?raw=1", headers=BROWSER)
    assert _h(hd, "Content-Disposition") == "inline"
    assert _h(hd, "Content-Type").startswith("text/html")
    assert "sandbox" in (_h(hd, "Content-Security-Policy") or "")
    assert body == PAGE


def test_session_upload_renders(tmp_path):
    s = Server(str(tmp_path / "acct"),
               env_extra={**AUTH_ENV, "THROWAWAY_USERS_FILE": str(tmp_path / "acct" / "users.json")})
    try:
        s.users_file = str(tmp_path / "acct" / "users.json")
        a = _auth_srv_user(s, tmp_path)
        tok = a.issue_session("e2e@x.io")
        st, d = s.jpost("/?name=s.html", data=PAGE, headers={"X-Throway-Session": tok})
        assert st == 200 and d["renderable"] is True
        st, hd, _ = s.get(f"/{d['id']}", headers=BROWSER)
        assert _h(hd, "Content-Disposition") == "inline"
    finally:
        s.stop()


def test_identity_write_makes_renderable(srv):
    st, d = srv.upload_raw(PAGE, name="page.html")
    fid = d["id"]
    # anonymous PUT keeps it a download
    st, _, _ = srv.put(f"/{fid}", data=PAGE, headers={"Content-Type": "text/html"})
    assert st == 200
    st, hd, _ = srv.get(f"/{fid}", headers=BROWSER)
    assert _h(hd, "Content-Disposition").startswith("attachment")
    # token PUT: identity implies renderable
    st, _, raw = srv.put(f"/{fid}", data=PAGE, headers={**AUTH, "Content-Type": "text/html"})
    assert st == 200 and json.loads(raw)["renderable"] is True
    st, hd, _ = srv.get(f"/{fid}", headers=BROWSER)
    assert _h(hd, "Content-Disposition") == "inline"
    # token writes imply retention: further anonymous writes are 401 by contract
    st, _, raw = srv.patch(f"/{fid}", data=b"<p>more</p>", headers={"Content-Type": "text/html"})
    assert st == 401


def test_render_flip_single(srv):
    st, d = srv.upload_raw(PAGE, name="page.html")
    fid = d["id"]
    st, _, raw = srv.post(f"/{fid}?render=1")
    assert st == 401 and json.loads(raw)["code"] == "write_denied"
    st, _, raw = srv.post(f"/{fid}?render=1", headers=AUTH)
    assert st == 200 and json.loads(raw)["renderable"] is True
    st, hd, _ = srv.get(f"/{fid}", headers=BROWSER)
    assert _h(hd, "Content-Disposition") == "inline"
    st, _, raw = srv.post(f"/{fid}?render=1", headers=AUTH)    # idempotent
    assert st == 200


# --- bundles ----------------------------------------------------------------

def test_bundle_index_gated_like_a_page(srv):
    body, ct = multipart([
        ("index.html", PAGE, "text/html"),
        ("app.css", b"body{color:red}", "text/css"),
    ])
    st, b = srv.jpost("/", data=body, headers={"Content-Type": ct})
    assert st == 200 and b["renderable"] is False and "render_hint" in b
    st, hd, _ = srv.get(f"/{b['id']}", headers=BROWSER)          # root: zip for everyone
    assert _h(hd, "Content-Type") == "application/zip"
    assert _h(hd, "Content-Disposition").startswith("attachment;")
    st, hd, _ = srv.get(f"/{b['id']}/index.html", headers=BROWSER)  # sub-page gated too
    assert _h(hd, "Content-Disposition").startswith("attachment;")
    st, hd, _ = srv.get(f"/{b['id']}/app.css", headers=BROWSER)     # css stays inline
    assert _h(hd, "Content-Disposition") == "inline"
    # authenticated bundle renders its index
    st, b2 = srv.jpost("/", data=body, headers={"Content-Type": ct, **AUTH})
    assert st == 200 and b2["renderable"] is True
    st, hd, _ = srv.get(f"/{b2['id']}", headers=BROWSER)
    assert _h(hd, "Content-Type").startswith("text/html")
    # flip the anonymous bundle
    st, _, raw = srv.post(f"/{b['id']}?render=1", headers=AUTH)
    assert st == 200 and json.loads(raw)["bundle"] is True
    st, hd, _ = srv.get(f"/{b['id']}", headers=BROWSER)
    assert _h(hd, "Content-Type").startswith("text/html")


# --- dirs + share -----------------------------------------------------------

def test_dir_html_gated_until_an_identity_writes(srv):
    st, d = srv.jpost("/?dir=1&name=render-gate-anon")
    assert st == 200 and d["renderable"] is False
    st, _, _ = srv.put("/d/render-gate-anon/index.html", data=PAGE,
                       headers={"Content-Type": "text/html"})
    assert st == 201
    st, hd, _ = srv.get("/d/render-gate-anon/index.html", headers=BROWSER)
    assert _h(hd, "Content-Disposition").startswith("attachment;")
    st, hd, body = srv.get("/d/render-gate-anon", headers=BROWSER)  # root: throway listing
    assert _h(hd, "Content-Type").startswith("text/html")
    assert b"<h1>page</h1>" not in body
    # authenticated write anywhere in the dir: the dir becomes renderable
    st, _, raw = srv.put("/d/render-gate-anon/other.html", data=PAGE,
                         headers={"Content-Type": "text/html", **AUTH})
    assert st == 201 and json.loads(raw)["renderable"] is True
    st, hd, _ = srv.get("/d/render-gate-anon/index.html", headers=BROWSER)
    assert _h(hd, "Content-Disposition") == "inline"
    st, hd, body = srv.get("/d/render-gate-anon", headers=BROWSER)    # root now serves index.html
    assert _h(hd, "Content-Disposition") == "inline" and b"<h1>page</h1>" in body
    # token writes imply retention on dirs too: further anonymous writes are 401
    st, _, _ = srv.put("/d/render-gate-anon/index.html", data=PAGE,
                       headers={"Content-Type": "text/html"})
    assert st == 401


def test_session_write_makes_dir_renderable_and_anonymous_writes_keep_it(tmp_path):
    s = Server(str(tmp_path / "acct2"),
               env_extra={**AUTH_ENV, "THROWAWAY_USERS_FILE": str(tmp_path / "acct2" / "users.json")})
    try:
        s.users_file = str(tmp_path / "acct2" / "users.json")
        a = _auth_srv_user(s, tmp_path)
        tok = a.issue_session("e2e@x.io")
        st, d = s.jpost("/?dir=1&name=render-gate-sess")
        assert st == 200 and d["renderable"] is False
        st, _, _ = s.put("/d/render-gate-sess/p.html", data=PAGE,
                         headers={"Content-Type": "text/html"})
        assert st == 201
        # a session write implies renderable; sessions don't retain, the dir stays open
        st, _, raw = s.put("/d/render-gate-sess/q.html", data=PAGE,
                           headers={"Content-Type": "text/html", "X-Throway-Session": tok})
        assert st == 201 and json.loads(raw)["renderable"] is True
        st, _, _ = s.put("/d/render-gate-sess/p.html", data=PAGE,
                         headers={"Content-Type": "text/html"})
        assert st == 200
        st, hd, _ = s.get("/d/render-gate-sess/p.html", headers=BROWSER)
        assert _h(hd, "Content-Disposition") == "inline"
    finally:
        s.stop()


def test_share_and_dir_flip(srv):
    st, s1 = srv.jpost("/?name=p.html&share=render-gate-share", data=PAGE)
    assert st == 200 and s1["renderable"] is False
    st, hd, _ = srv.get("/d/render-gate-share/p.html", headers=BROWSER)
    assert _h(hd, "Content-Disposition").startswith("attachment;")
    st, _, raw = srv.post("/d/render-gate-share?render=1", headers=AUTH)
    assert st == 200 and json.loads(raw)["renderable"] is True
    st, hd, _ = srv.get("/d/render-gate-share/p.html", headers=BROWSER)
    assert _h(hd, "Content-Disposition") == "inline"


def test_server_generated_link_doc_renders(srv):
    st, d = srv.jpost("/?url=https://example.com/x&link=1")
    assert st == 200 and d["renderable"] is True
    st, hd, _ = srv.get(f"/{d['id']}", headers=BROWSER)
    assert _h(hd, "Content-Disposition") == "inline"


def test_crawlers_get_the_download_too(srv):
    st, d = srv.upload_raw(PAGE, name="c.html")
    st, hd, _ = srv.get(f"/{d['id']}", headers={"User-Agent": "Twitterbot/1.0"})
    assert _h(hd, "Content-Disposition").startswith("attachment;")


# --- contract + gate switch -------------------------------------------------

def test_help_and_api_name_the_gate(srv):
    st, _, raw = srv.get("/api", headers={"User-Agent": "curl/8.0"})
    spec = json.loads(raw)
    assert spec["html_render_auth"] is True
    ep = spec["endpoints"]["render_flip"]
    assert ep["ns"] == "core" and ep["help"].endswith("/help/rendering")
    st, _, raw = srv.get("/help/rendering", headers={"User-Agent": "curl/8.0"})
    assert st == 200 and b"renderable" in raw


def test_gate_off_renders_as_before(tmp_path):
    s = Server(str(tmp_path / "off"), env_extra={"THROWAWAY_HTML_RENDER_AUTH": "0"})
    try:
        st, d = s.upload_raw(PAGE, name="off.html")
        assert st == 200 and d["renderable"] is True and d["warning_page"] is True
        st, hd, _ = s.get(f"/{d['id']}", headers=BROWSER)
        assert _h(hd, "Content-Disposition") == "inline"
        st, _, raw = s.get("/api", headers={"User-Agent": "curl/8.0"})
        spec = json.loads(raw)
        assert spec["html_render_auth"] is False and spec["html_warning_page"] is True
    finally:
        s.stop()
