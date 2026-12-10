"""1.66.0 comments — element-gebundene Kommentare pro Dir (Issue
comments-modul). Der Vertrag ist die Tabelle im Issue; der Code nur die
Engine. Create/Read/Patch/Delete ueber HTTP, Limits, 404 auf fehlendem
Dir, Write-Token-Semantik (POST offen, PATCH/DELETE gated), ETag/412,
Cooldown, Delete-Pfad, Slide der Dir-Expiry, Zaehler im Dir-Listing.
"""
import json
import time

import pytest

from conftest import Server

AGENT = {"User-Agent": "curl/8.0"}
JSON = {"User-Agent": "curl/8.0", "Content-Type": "application/json"}


def hdr(h, name):
    for k, v in h.items():
        if k.lower() == name.lower():
            return v
    return None


@pytest.fixture
def srv(tmp_path):
    # Cooldown fuer die meisten Tests aus; der Cooldown-Test setzt ihn per
    # env_extra selbst (Server-Prozess liest THROWAWAY_COMMENT_COOLDOWN).
    s = Server(tmp_path / "main", env_extra={"THROWAWAY_COMMENT_COOLDOWN": "0"})
    yield s
    s.stop()


@pytest.fixture
def d(srv):
    srv.post("/?dir=1&name=cmt-dir-1")
    return srv


def _post(srv, key="cmt-dir-1", **body):
    return srv.post(f"/d/{key}/comments", data=json.dumps(body).encode(), headers=JSON)


# ------------------------------------------------------------------- read

def test_get_on_dir_without_comments_is_200_empty(d):
    st, h, raw = d.get("/d/cmt-dir-1/comments", headers=AGENT)
    assert st == 200, raw
    j = json.loads(raw)
    assert j["comments"] == [] and j["total"] == 0 and j["open"] == 0 and j["id"] == "cmt-dir-1"
    assert hdr(h, "ETag").startswith('"')
    assert "help/comments" in hdr(h, "Link")


def test_get_on_missing_dir_is_404_with_create_hint(srv):
    st, _, raw = srv.get("/d/nope-nope/comments", headers=AGENT)
    assert st == 404
    j = json.loads(raw)
    assert j["code"] == "not_found" and "dir=1" in j["hint"]


# ------------------------------------------------------------------ create

def test_post_creates_comment_with_defaults(d):
    st, h, raw = _post(d, target="#kpi-uptime", text="zu rot — warum?")
    assert st == 201, raw
    j = json.loads(raw)
    assert j["total"] == 1 and j["open"] == 1
    c = j["comments"][0]
    assert c["target"] == "#kpi-uptime" and c["text"] == "zu rot — warum?"
    assert c["author"] == "" and c["status"] == "open"
    assert len(c["id"]) == 8 and "T" in c["created"]
    assert j["created_id"] == c["id"]
    assert hdr(h, "Location").endswith(f"/d/cmt-dir-1/comments/{c['id']}")


def test_post_accepts_free_anchor_and_selector_chars(d):
    for t in ("section-2", ".card > .v", "[data-cmt=kpi]", "td:nth-child(2)"):
        st, _, raw = _post(d, target=t, text="x")
        assert st == 201, (t, raw)


@pytest.mark.parametrize("target", ["", "<script>", "a\x00b", "#x" * 61])
def test_post_rejects_bad_target(d, target):
    st, _, raw = _post(d, target=target, text="x")
    assert st == 400, raw
    assert "target" in json.loads(raw)["error"]


def test_post_requires_text(d):
    st, _, raw = _post(d, target="#a", text="   ")
    assert st == 400 and "text required" in json.loads(raw)["error"]


def test_post_rejects_too_long_text_and_author(d, tmp_path):
    s = Server(tmp_path / "long", env_extra={"THROWAWAY_COMMENT_MAX_TEXT": "10",
                                               "THROWAWAY_COMMENT_MAX_AUTHOR": "3"})
    try:
        s.post("/?dir=1&name=cmt-long")
        st, _, raw = _post(s, "cmt-long", target="#a", text="12345678901")
        assert st == 413 and "max 10" in json.loads(raw)["error"]
        st, _, raw = _post(s, "cmt-long", target="#a", text="ok", author="abcd")
        assert st == 413 and "author" in json.loads(raw)["error"]
    finally:
        s.stop()


def test_post_requires_json_content_type_and_body(d):
    st, _, raw = d.post("/d/cmt-dir-1/comments", data=b'{"target":"#a","text":"x"}',
                        headers={"User-Agent": "curl/8.0", "Content-Type": "text/plain"})
    assert st == 400 and "content type" in json.loads(raw)["error"]
    st, _, raw = d.post("/d/cmt-dir-1/comments", data=b"nope", headers=JSON)
    assert st == 400 and "JSON" in json.loads(raw)["error"]
    st, _, raw = d.post("/d/cmt-dir-1/comments", data=b"[1]", headers=JSON)
    assert st == 400


def test_post_on_missing_dir_is_404_not_created(srv):
    st, _, _ = _post(srv, "ghost-dir-1", target="#a", text="x")
    assert st == 404
    st, _, _ = srv.get("/d/ghost-dir-1", headers=AGENT)
    assert st == 404          # kein stilles Create


def test_post_caps_comments_per_dir(tmp_path):
    s = Server(tmp_path / "cap", env_extra={"THROWAWAY_COMMENT_MAX_PER_DIR": "2",
                                             "THROWAWAY_COMMENT_COOLDOWN": "0"})
    try:
        s.post("/?dir=1&name=cmt-cap")
        assert _post(s, "cmt-cap", target="#a", text="1")[0] == 201
        assert _post(s, "cmt-cap", target="#a", text="2")[0] == 201
        st, _, raw = _post(s, "cmt-cap", target="#a", text="3")
        assert st == 413 and "max 2" in json.loads(raw)["error"]
    finally:
        s.stop()


def test_post_cooldown_is_429_with_retry_after(tmp_path):
    s = Server(tmp_path / "cool", env_extra={"THROWAWAY_COMMENT_COOLDOWN": "20"})
    try:
        s.post("/?dir=1&name=cmt-cool")
        assert _post(s, "cmt-cool", target="#a", text="1")[0] == 201
        st, h, raw = _post(s, "cmt-cool", target="#a", text="2")
        assert st == 429, raw
        j = json.loads(raw)
        assert j["code"] == "rate_limited" and 1 <= j["retry_after"] <= 20
        assert hdr(h, "Retry-After")
    finally:
        s.stop()


# ------------------------------------------------------------------- ETag

def test_get_if_none_match_304_and_post_if_match_412(d):
    st, h, _ = d.get("/d/cmt-dir-1/comments", headers=AGENT)
    et = hdr(h, "ETag")
    st, _, _ = d.get("/d/cmt-dir-1/comments", headers={**AGENT, "If-None-Match": et})
    assert st == 304
    # zwei Leser, einer war schneller
    st, _, _ = d.post("/d/cmt-dir-1/comments", data=json.dumps({"target": "#a", "text": "1"}).encode(),
                      headers={**JSON, "If-Match": et})
    assert st == 201
    st, h2, raw = d.post("/d/cmt-dir-1/comments", data=json.dumps({"target": "#a", "text": "2"}).encode(),
                         headers={**JSON, "If-Match": et})
    assert st == 412
    assert json.loads(raw)["current_etag"] == hdr(h2, "ETag") or json.loads(raw)["current_etag"]
    st, _, raw = d.post("/d/cmt-dir-1/comments", data=json.dumps({"target": "#a", "text": "2"}).encode(),
                        headers={**JSON, "If-Match": "*"})
    assert st == 201


# ------------------------------------------------------------------- patch

def test_patch_status_done_reopen_and_idempotent(d):
    _, _, raw = _post(d, target="#a", text="1")
    cid = json.loads(raw)["comments"][0]["id"]
    st, _, raw = d.patch(f"/d/cmt-dir-1/comments/{cid}",
                         data=b'{"status": "done"}', headers=JSON)
    assert st == 200 and json.loads(raw)["open"] == 0
    assert json.loads(raw)["comments"][0]["status"] == "done"
    st, _, raw = d.patch(f"/d/cmt-dir-1/comments/{cid}",
                         data=b'{"status": "done"}', headers=JSON)
    assert st == 200                        # idempotent
    st, _, raw = d.patch(f"/d/cmt-dir-1/comments/{cid}",
                         data=b'{"status": "open"}', headers=JSON)
    assert st == 200 and json.loads(raw)["open"] == 1


def test_patch_rejects_bad_status_fields_and_unknown_comment(d):
    _, _, raw = _post(d, target="#a", text="1")
    cid = json.loads(raw)["comments"][0]["id"]
    st, _, raw = d.patch(f"/d/cmt-dir-1/comments/{cid}", data=b'{"status": "wontfix"}', headers=JSON)
    assert st == 400 and "status" in json.loads(raw)["error"]
    st, _, raw = d.patch(f"/d/cmt-dir-1/comments/{cid}",
                         data=json.dumps({"status": "done", "text": "neu"}).encode(), headers=JSON)
    assert st == 400 and "text" in json.loads(raw)["error"]
    st, _, raw = d.patch(f"/d/cmt-dir-1/comments/deadbeef", data=b'{"status": "done"}', headers=JSON)
    assert st == 404 and "comment" in json.loads(raw)["error"]
    st, _, raw = d.patch(f"/d/cmt-dir-1/comments/{cid}?mode=append", data=b'{"status": "done"}', headers=JSON)
    assert st == 400 and "flag" in json.loads(raw)["error"]


# ------------------------------------------------------------------ delete

def test_delete_removes_comment(d):
    _, _, raw = _post(d, target="#a", text="1")
    cid = json.loads(raw)["comments"][0]["id"]
    st, _, raw = d.delete(f"/d/cmt-dir-1/comments/{cid}", headers=AGENT)
    assert st == 200 and json.loads(raw)["total"] == 0
    st, _, _ = d.delete(f"/d/cmt-dir-1/comments/{cid}", headers=AGENT)
    assert st == 404
    # Deleting the DIR takes its comments along (no orphan path)
    _post(d, target="#a", text="2")
    st, _, _ = d.delete("/d/cmt-dir-1", headers=AGENT)
    assert st == 200
    st, _, _ = d.get("/d/cmt-dir-1/comments", headers=AGENT)
    assert st == 404


def test_put_on_comments_is_405_with_hint(d):
    st, _, raw = d.put("/d/cmt-dir-1/comments", data=b"{}", headers=JSON)
    assert st == 405 and "POST" in json.loads(raw)["hint"]


# ------------------------------------------------------- tokens + lifetime

def test_post_open_but_patch_delete_gated_on_write_token_dir(tmp_path):
    s = Server(tmp_path / "tok", env_extra={"THROWAWAY_COMMENT_COOLDOWN": "0"})
    try:
        st, _, raw = s.post("/?dir=1&name=cmt-tok&write=1")
        tok = json.loads(raw)["write_token"]
        assert st in (200, 201) and tok
        # POST ohne Token: offen (Kommentieren ist der Sinn des geteilten Docs)
        st, _, raw = _post(s, "cmt-tok", target="#a", text="1")
        assert st == 201, raw
        cid = json.loads(raw)["comments"][0]["id"]
        st, _, _ = s.get("/d/cmt-tok/comments", headers=AGENT)
        assert st == 200
        # PATCH/DELETE ohne Token: 401
        st, _, _ = s.patch(f"/d/cmt-tok/comments/{cid}", data=b'{"status": "done"}', headers=JSON)
        assert st == 401
        st, _, _ = s.delete(f"/d/cmt-tok/comments/{cid}", headers=AGENT)
        assert st == 401
        # mit Token: geht
        st, _, _ = s.patch(f"/d/cmt-tok/comments/{cid}", data=b'{"status": "done"}',
                           headers={**JSON, "X-Throway-Write": tok})
        assert st == 200
        st, _, _ = s.delete(f"/d/cmt-tok/comments/{cid}", headers={**AGENT, "X-Throway-Write": tok})
        assert st == 200
    finally:
        s.stop()


def test_post_slides_dir_expiry_and_counts_in_listing(d):
    st, _, raw = d.get("/d/cmt-dir-1", headers=AGENT)
    exp0 = json.loads(raw)["expires_at"]
    assert "comments_total" not in json.loads(raw)
    time.sleep(1.1)
    assert _post(d, target="#a", text="1")[0] == 201
    st, _, raw = d.get("/d/cmt-dir-1", headers=AGENT)
    j = json.loads(raw)
    assert j["expires_at"] > exp0
    assert j["comments_total"] == 1 and j["comments_open"] == 1
    assert j["writable"] is True
    # Kommentare sind keine Datei: nicht im Listing, nicht per File-GET holbar
    assert all(f["name"] != "comments" for f in j["files"])
    # History verzeichnet den Kommentar
    st, _, raw = d.get("/d/cmt-dir-1/history", headers=AGENT)
    assert json.loads(raw)["history"][0]["action"] == "comment"


def test_comments_survive_file_edits_in_same_dir(d):
    """Meta-RMW-Pfade (Datei-Edit, Add) duerfen die Kommentare nicht verlieren."""
    body = (b"--b\r\nContent-Disposition: form-data; name=\"f\"; filename=\"a.txt\"\r\n"
            b"Content-Type: text/plain\r\n\r\nhello\r\n--b--\r\n")
    st, _, _ = d.post("/d/cmt-dir-1", data=body,
                      headers={"User-Agent": "curl/8.0", "Content-Type": "multipart/form-data; boundary=b"})
    assert st == 200
    assert _post(d, target="#a.txt", text="1")[0] == 201
    st, _, _ = d.put("/d/cmt-dir-1/a.txt", data=b"hello 2", headers={"User-Agent": "curl/8.0", "Content-Type": "text/plain"})
    assert st == 200
    st, _, raw = d.get("/d/cmt-dir-1/comments", headers=AGENT)
    assert json.loads(raw)["total"] == 1


# ------------------------------------------------------------ doc surfaces

def test_help_topic_and_api_list_comments(d):
    st, _, raw = d.get("/help/comments", headers=AGENT)
    assert st == 200 and b"COMMENTS" in raw and b"/d/<key>/comments" in raw
    st, _, raw = d.get("/help", headers=AGENT)
    assert "comments" in [t["id"] for t in json.loads(raw)["help"]]
    st, _, raw = d.get("/api", headers=AGENT)
    e = json.loads(raw)["endpoints"]
    for k in ("comments_list", "comments_add", "comments_status", "comments_delete"):
        assert k in e, k
    assert e["comments_delete"]["method"] == "DELETE"


def test_file_named_comments_does_not_shadow_route(d):
    """PUT /d/x/comments ist 405, aber ein File 'comments.json' bleibt ein File."""
    st, _, _ = d.put("/d/cmt-dir-1/comments.json", data=b"[]", headers={"User-Agent": "curl/8.0", "Content-Type": "application/json"})
    assert st == 201
    st, _, raw = d.get("/d/cmt-dir-1/comments.json", headers=AGENT)
    assert st == 200 and raw == b"[]"
    st, _, raw = d.get("/d/cmt-dir-1/comments", headers=AGENT)
    assert st == 200 and json.loads(raw)["total"] == 0
