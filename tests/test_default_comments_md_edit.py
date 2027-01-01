"""1.79.0 — Private comments default ON, public opt-in & limited, easy .md edit.

Contract under test:
- Private (listed=false) dir HTML (/d/<key>/*.html, /d/<key> index.html) and
  rendered Markdown pages (dirs + single files) auto-inject assets/comments.js
  for browsers (Vary: User-Agent, no double-inject, opt-out via ?comments=0 or
  meta tag; ?raw=1, ?download=1, agents & crawlers stay byte-identical).
- Single files support /<id>/comments (GET/POST/PATCH/DELETE, PUT -> 405, ETag).
- Public (listed=1) objects have comments OFF by default (POST -> 403, no JS
  injected) until enabled with ?comments=1 (at create or POST ...?comments=1),
  and enforce stricter env-tunable public limits (THROWAWAY_PUBLIC_COMMENT_*).
- All defaults & limits are env-configurable and exposed in GET /api -> comments.
- Admin POST /admin/action action=clear_comments wipes comments cleanly.
- Rendered .md pages carry top Edit action bar (+ 'e' shortcut, History, Raw,
  Copy MD; valid JS via node --check) and ?edit=1 has Save & view + rendered
  back/view links.
"""
import json
import re
import shutil
import subprocess

import hashlib

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}
BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15",
           "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
JSON_H = {"Content-Type": "application/json", **AGENT}
ADMIN_H = {"Authorization": "Bearer adm179", **AGENT}
HTML_DOC = b"<!doctype html><html><head><title>Sniff Report</title></head><body><h1>Report</h1><p>Hello</p></body></html>"


def _seen(key):
    """BROWSER that already clicked through the warning page (1.82.0)."""
    digest = hashlib.sha256(f"dir:{key}".encode()).hexdigest()[:16]
    return {**BROWSER, "Cookie": f"throway_seen_{digest}=1"}


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "c179", env_extra={
        "THROWAWAY_ADMIN_TOKEN": "adm179",
        "THROWAWAY_RETAIN_TOKEN": "ret179",
        "THROWAWAY_HTML_RENDER_AUTH": "0",
        "THROWAWAY_COMMENT_COOLDOWN": "0",
        "THROWAWAY_PUBLIC_COMMENT_MAX_TEXT": "25",
        "THROWAWAY_PUBLIC_COMMENT_MAX_PER_OBJ": "2",
        "THROWAWAY_PUBLIC_COMMENT_COOLDOWN": "0",
    })
    yield s
    s.stop()


def test_private_dir_html_auto_injects_comments_and_respects_opt_outs(srv):
    """Mirrors /d/firmenabc-sniff/firmenabc-sniff.html: private dir HTML gets
    comments.js automatically for browsers; opt-outs & raw/agents stay untouched."""
    body, ct = multipart([("report.html", HTML_DOC, "text/html")])
    d = srv.jpost("/?dir=1&name=priv-sniff", data=body, headers={"Content-Type": ct, **AGENT})[1]
    assert d["comments_enabled"] is True

    # Browser gets injected comments.js + API meta + Vary: User-Agent
    st, hdrs, page = srv.get("/d/priv-sniff/report.html", headers=_seen("priv-sniff"))
    assert st == 200
    assert b"assets/comments.js" in page
    assert b'name="throway:comments-api" content="/throway/d/priv-sniff/comments"' in page
    assert "user-agent" in {k.lower(): v for k, v in hdrs.items()}.get("vary", "").lower()

    # Opt-outs & raw/agent stay 100% byte-identical
    assert srv.get("/d/priv-sniff/report.html?comments=0", headers=_seen("priv-sniff"))[2] == HTML_DOC
    assert srv.get("/d/priv-sniff/report.html?raw=1", headers=_seen("priv-sniff"))[2] == HTML_DOC
    st_ag, hdrs_ag, raw_ag = srv.get("/d/priv-sniff/report.html", headers=AGENT)
    assert st_ag == 200 and raw_ag == HTML_DOC

    # 1.79.1: Variant ETag — a browser sending the RAW ETag in If-None-Match
    # must NOT get 304 (otherwise browsers that cached the page before 1.79.0
    # stay stuck without comments.js); sending the -cmt ETag gets 304.
    raw_etag = {k.lower(): v for k, v in hdrs_ag.items()}["etag"]
    cmt_etag = {k.lower(): v for k, v in hdrs.items()}["etag"]
    assert cmt_etag != raw_etag and cmt_etag.endswith('-cmt"')
    st_stale, _, page_fresh = srv.get("/d/priv-sniff/report.html",
                                      headers={**_seen("priv-sniff"), "If-None-Match": raw_etag})
    assert st_stale == 200 and b"assets/comments.js" in page_fresh
    st_304, _, _ = srv.get("/d/priv-sniff/report.html",
                           headers={**_seen("priv-sniff"), "If-None-Match": cmt_etag})
    assert st_304 == 304

    # Meta opt-out & no double-inject
    optout = HTML_DOC.replace(b"</head>", b'<meta name="throway:comments" content="off"></head>')
    manual = HTML_DOC.replace(b"</body>", b'<script src="/assets/comments.js" defer></script></body>')
    b2, ct2 = multipart([("no.html", optout, "text/html"), ("man.html", manual, "text/html")])
    srv.post("/d/priv-sniff", data=b2, headers={"Content-Type": ct2, **AGENT})
    assert srv.get("/d/priv-sniff/no.html", headers=_seen("priv-sniff"))[2] == optout
    man_resp = srv.get("/d/priv-sniff/man.html", headers=_seen("priv-sniff"))[2]
    assert man_resp.count(b"assets/comments.js") == 1


def test_single_file_comments_crud_and_md_auto_inject(srv):
    """Single .md file has comments ON by default, full /<id>/comments CRUD,
    and auto-injected comments.js on the rendered browser page."""
    f = srv.jpost("/?name=notes.md", data=b"# Notes\n\nBody text.\n",
                  headers={"Content-Type": "text/markdown", **AGENT})[1]
    fid = f["id"]
    assert f["comments_enabled"] is True

    # Rendered .md page has both Edit bar AND comments.js pointing at /<fid>/comments
    st, _, raw = srv.get(f"/{fid}", headers=BROWSER)
    assert st == 200
    html = raw.decode("utf-8")
    assert f'content="/throway/{fid}/comments"' in html and "assets/comments.js" in html

    # CRUD on /<fid>/comments
    st, _, g0 = srv.get(f"/{fid}/comments", headers=AGENT)
    assert st == 200 and json.loads(g0)["comments"] == []
    assert srv.put(f"/{fid}/comments", data=b"{}", headers=JSON_H)[0] == 405

    st, _, p1 = srv.post(f"/{fid}/comments",
                         data=json.dumps({"target": "h1", "text": "Fix typo", "author": "Jo"}).encode(),
                         headers=JSON_H)
    assert st == 201
    cid = json.loads(p1)["created_id"]

    st, _, p2 = srv.patch(f"/{fid}/comments/{cid}",
                          data=json.dumps({"status": "done"}).encode(), headers=JSON_H)
    assert st == 200 and json.loads(p2)["open"] == 0

    st, _, d1 = srv.delete(f"/{fid}/comments/{cid}", headers=AGENT)
    assert st == 200 and json.loads(d1)["total"] == 0


def test_public_comments_off_by_default_then_opt_in_with_stricter_limits(srv):
    """Public (listed=1) dir & file reject comments with 403 and omit JS until
    explicitly enabled (?comments=1), then enforce THROWAWAY_PUBLIC_COMMENT_*."""
    # Public dir without ?comments=1 -> OFF
    body, ct = multipart([("pub.html", HTML_DOC, "text/html")])
    d = srv.jpost("/?dir=1&name=pub-off-dir&listed=1", data=body,
                  headers={"Content-Type": ct, **AGENT})[1]
    assert d["comments_enabled"] is False
    assert b"assets/comments.js" not in srv.get("/d/pub-off-dir/pub.html", headers=_seen("pub-off-dir"))[2]
    st, _, raw = srv.post("/d/pub-off-dir/comments",
                          data=b'{"target":"#a","text":"hi"}', headers=JSON_H)
    assert st == 403 and "comments=1" in json.loads(raw).get("hint", "")

    # Flip ON with POST /d/pub-off-dir?comments=1 -> now allowed with public limits (25 chars, max 2)
    st, fl = srv.jpost("/d/pub-off-dir?comments=1", data=b"", headers=AGENT)
    assert st == 200 and fl["comments_enabled"] is True
    assert fl["limits"]["max_text"] == 25 and fl["limits"]["max_per_object"] == 2
    assert b"assets/comments.js" in srv.get("/d/pub-off-dir/pub.html", headers=_seen("pub-off-dir"))[2]

    # Over public max_text (25 chars) -> 413
    st, _, _ = srv.post("/d/pub-off-dir/comments",
                        data=json.dumps({"target": "#a", "text": "x" * 26}).encode(),
                        headers=JSON_H)
    assert st == 413

    # Up to public max_per_object (2) succeeds; 3rd -> 413
    assert srv.post("/d/pub-off-dir/comments",
                    data=b'{"target":"#a","text":"ok 1"}', headers=JSON_H)[0] == 201
    assert srv.post("/d/pub-off-dir/comments",
                    data=b'{"target":"#a","text":"ok 2"}', headers=JSON_H)[0] == 201
    assert srv.post("/d/pub-off-dir/comments",
                    data=b'{"target":"#a","text":"ok 3"}', headers=JSON_H)[0] == 413

    # Admin sees comment count in /admin and can clear_comments in one call
    adm = json.loads(srv.get("/admin", headers=ADMIN_H)[2])
    pub_entry = next(e for e in adm["public"] if e["id"] == "pub-off-dir")
    assert pub_entry["comments"] == 2
    st, res = srv.jpost("/admin/action",
                        data=json.dumps({"action": "clear_comments", "kind": "dir", "id": "pub-off-dir"}).encode(),
                        headers={"Content-Type": "application/json", **ADMIN_H})
    assert st == 200 and res["ok"] is True
    assert json.loads(srv.get("/d/pub-off-dir/comments", headers=AGENT)[2])["total"] == 0

    # Public single file created directly with ?listed=1&comments=1 -> ON right away
    f = srv.jpost("/?name=pub-doc.md&listed=1&comments=1", data=b"# Pub\n",
                  headers={"Content-Type": "text/markdown", **AGENT})[1]
    assert f["comments_enabled"] is True
    assert srv.post(f"/{f['id']}/comments",
                    data=b'{"target":"h1","text":"nice"}', headers=JSON_H)[0] == 201


def test_env_configurable_defaults_and_api_exposure(tmp_path):
    """Build-/env-tunable THROWAWAY_* defaults work and are surfaced in /api."""
    s = Server(tmp_path / "cfg", env_extra={
        "THROWAWAY_PRIVATE_COMMENTS_DEFAULT": "0",
        "THROWAWAY_PUBLIC_COMMENTS_DEFAULT": "1",
        "THROWAWAY_PUBLIC_COMMENT_MAX_TEXT": "123",
        "THROWAWAY_PUBLIC_COMMENT_MAX_PER_OBJ": "7",
        "THROWAWAY_PUBLIC_COMMENT_COOLDOWN": "99",
        "THROWAWAY_MD_EDIT_BAR": "0",
    })
    try:
        api = json.loads(s.get("/api", headers=AGENT)[2])
        cfg = api["comments"]
        assert cfg["private_default"] is False
        assert cfg["public_default"] is True
        assert cfg["public_limits"]["max_text"] == 123
        assert cfg["public_limits"]["max_per_object"] == 7
        assert cfg["public_limits"]["cooldown_seconds"] == 99

        # Private file now defaults to comments OFF; MD edit bar OFF
        f_priv = s.jpost("/?name=p.md", data=b"# Hi\n",
                         headers={"Content-Type": "text/markdown", **AGENT})[1]
        assert f_priv["comments_enabled"] is False
        page = s.get(f"/{f_priv['id']}", headers=BROWSER)[2].decode("utf-8")
        assert "id=\"mdEditBtn\"" not in page and "assets/comments.js" not in page
    finally:
        s.stop()


def test_md_easy_edit_bar_editor_save_and_view_and_js_syntax(srv):
    """Rendered .md has Edit bar (+ 'e' shortcut, Copy MD, History, Raw) and
    ?edit=1 has Save & view + rendered back/view links; all JS parses cleanly."""
    f = srv.jpost("/?name=guide.md", data=b"# Guide\n\nInitial text.\n",
                  headers={"Content-Type": "text/markdown", **AGENT})[1]
    fid = f["id"]

    # Rendered .md page
    st, _, raw = srv.get(f"/{fid}", headers=BROWSER)
    assert st == 200
    page = raw.decode("utf-8")
    assert f'id="mdEditBtn" href="/throway/{fid}?edit=1"' in page
    assert f'href="/throway/{fid}/history"' in page
    assert f'href="/throway/{fid}?raw=1"' in page
    assert 'id="mdCopyBtn"' in page
    assert "prefers-color-scheme: dark" in page

    # Editor page (?edit=1): view + back point to rendered page (NOT ?download=1) + Save & view
    st, _, ed_raw = srv.get(f"/{fid}?edit=1", headers=BROWSER)
    assert st == 200
    ed = ed_raw.decode("utf-8")
    assert f'"view": "/throway/{fid}"' in ed                      # 1.99.7: Save leads to the page
    assert f"id=back href='/throway/{fid}'" in ed

    # Retained .md hides Edit button (no misleading 401 trap)
    f_ret = srv.jpost("/?name=pinned.md", data=b"# Pinned\n",
                      headers={"Content-Type": "text/markdown", "Authorization": "Bearer ret179", **AGENT})[1]
    ret_page = srv.get(f"/{f_ret['id']}", headers=BROWSER)[2].decode("utf-8")
    assert 'id="mdEditBtn"' not in ret_page

    # Validate inline JS on both rendered .md and ?edit=1 via node --check
    if shutil.which("node"):
        for html_doc in (page, ed):
            for js in re.findall(r"<script(?: nonce=[^>]*)?>(.*?)</script>", html_doc, re.S):
                r = subprocess.run(["node", "--check"], input=js.encode("utf-8"),
                                   capture_output=True, timeout=10)
                assert r.returncode == 0, r.stderr.decode("utf-8", "replace")


def test_agent_can_disable_comments_at_upload_on_all_paths_and_discovers_it(srv):
    """1.79.2: Agents discover comments are default ON for private links and can
    deliberately disable them at upload/create via &comments=0 on every path."""
    # 1. Single file upload with &comments=0
    f = srv.jpost("/?name=quiet.md&comments=0", data=b"# Quiet\n",
                  headers={"Content-Type": "text/markdown", **AGENT})[1]
    assert f["comments_enabled"] is False
    assert b"assets/comments.js" not in srv.get(f"/{f['id']}", headers=BROWSER)[2]
    assert srv.post(f"/{f['id']}/comments", data=b'{"target":"h1","text":"x"}', headers=JSON_H)[0] == 403

    # 2. Dir create-or-get: POST /d/<name>?create=1&comments=0 (was 404 before 1.79.2!)
    body, ct = multipart([("page.html", HTML_DOC, "text/html")])
    st, d = srv.jpost("/d/quiet-create-dir?create=1&comments=0", data=body,
                      headers={"Content-Type": ct, **AGENT})
    assert st == 200 and d["comments_enabled"] is False
    assert b"assets/comments.js" not in srv.get("/d/quiet-create-dir/page.html", headers=BROWSER)[2]
    assert srv.post("/d/quiet-create-dir/comments", data=b'{"target":"h1","text":"x"}', headers=JSON_H)[0] == 403

    # 3. Share upload: POST /?share=<name>&comments=0
    st, sh = srv.jpost("/?name=quiet.html&share=quiet-share-dir&comments=0", data=HTML_DOC,
                       headers={"Content-Type": "text/html", **AGENT})
    assert st == 200 and sh["comments_enabled"] is False
    assert b"assets/comments.js" not in srv.get("/d/quiet-share-dir/quiet.html", headers=BROWSER)[2]

    # 4. Agent discovery surfaces (/api, /help/*, /write_for_agents) all advertise default-ON + &comments=0
    api = json.loads(srv.get("/api", headers=AGENT)[2])
    assert "comments=0" in api["endpoints"]["upload"]["url"]
    assert "comments=0" in api["endpoints"]["upload"]["note"]
    assert "comments=0" in api["endpoints"]["create_dir"]["url"]
    assert "comments=0" in api["endpoints"]["create_dir"]["note"]
    assert "comments=0" in api["endpoints"]["add_to_dir"]["note"]
    for path in ("/help/overview", "/help/files", "/help/dirs", "/write_for_agents"):
        txt = srv.get(path, headers=AGENT)[2].decode("utf-8")
        assert "comments=0" in txt, f"{path} missing &comments=0 guidance"

