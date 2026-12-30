"""P0 + P1 + P2 security, concurrency & reliability regression tests:
- P0: Markdown autolink XSS + strict nonce-based CSP; negative/non-numeric
      Content-Length -> single 400; oversized PUT -> single 413; mailer.py
      fresh SMTP per send + transient error recovery.
- P1: Socket timeouts & daemon_threads; X-Forwarded-For anti-spoofing;
      Secure cookie flag on HTTPS; bounded _hits / _RECENT sweep.
- P2: Unique temp files in atomic_json; zero lost updates under concurrent
      comments & authreg; RFC 5987 multipart parsing; SSRF CGNAT/IPv6 block;
      lossless PNG & WebP metadata stripping; 411 error code parity.
"""
import io
import json
import os
import re
import socket
import threading

import pytest

from conftest import Server

BROWSER = {
    "User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15",
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
}
AGENT = {"User-Agent": "curl/8.0"}
JSON_H = {"Content-Type": "application/json", **AGENT}


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(
        str(tmp_path_factory.mktemp("hardening")),
        env_extra={
            "THROWAWAY_ADMIN_TOKEN": "adm-hardening",
            "THROWAWAY_COMMENT_COOLDOWN": "0",
            "THROWAWAY_SOCKET_TIMEOUT": "2",
        },
    )
    yield s
    s.stop()


def _raw_http(port, payload: bytes) -> bytes:
    sk = socket.create_connection(("127.0.0.1", port), timeout=10)
    try:
        sk.sendall(payload)
        sk.settimeout(3.0)
        buf = b""
        while True:
            try:
                chunk = sk.recv(4096)
            except socket.timeout:
                break
            if not chunk:
                break
            buf += chunk
        return buf
    finally:
        sk.close()


def _hdr(headers, name):
    low = name.lower()
    for k, v in headers.items():
        if k.lower() == low:
            return v
    return None


# ── P0 ─────────────────────────────────────────────────────────────────

def _event_attrs(html_str: str) -> list[tuple[str, str]]:
    """Parse HTML with stdlib HTMLParser and return any on* event attributes."""
    from html.parser import HTMLParser
    found = []

    class _P(HTMLParser):
        def handle_starttag(self, tag, attrs):
            for k, _ in attrs:
                if k.lower().startswith("on"):
                    found.append((tag, k))

    _P().feed(html_str)
    return found


def test_markdown_http_csp_nonce_and_no_autolink_xss(srv):
    md = b'# Report\n\nSee https://example.com/"onmouseover="alert(1)\n'
    st, d = srv.upload_raw(md, name="xss.md")
    assert st == 200
    st, hd, body = srv.get(f"/{d['id']}", headers=BROWSER)
    assert st == 200
    html = body.decode("utf-8")

    # Autolink breakout blocked (zero on* event-handler attributes anywhere in parsed HTML)
    assert '<a href="https://example.com/">https://example.com/</a>' in html
    assert _event_attrs(html) == []

    # Strict nonce-based CSP + Referrer-Policy present
    assert _hdr(hd, "Referrer-Policy") == "no-referrer"
    csp = _hdr(hd, "Content-Security-Policy") or ""
    assert "default-src 'none'" in csp
    assert "form-action 'none'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "base-uri 'none'" in csp
    m = re.search(r"'nonce-([^']+)'", csp)
    assert m, f"missing nonce in CSP: {csp!r}"
    assert f'<script nonce="{m.group(1)}">' in html

    # POST /render also blocks the autolink XSS
    st_r, _, r_raw = srv.post(
        "/render",
        data=b'https://example.com/"onmouseover="alert(1)',
        headers={**AGENT, "Content-Type": "text/markdown"},
    )
    assert st_r == 200
    frag = json.loads(r_raw)["html"]
    assert '<a href="https://example.com/">https://example.com/</a>' in frag
    assert _event_attrs(frag) == []


@pytest.mark.parametrize("cl_val", ["-1", "-99999", "abc", "+10", "10, 10", ""])
@pytest.mark.parametrize("path", [
    "/?name=bad.txt",
    "/?dir=1&name=bad-dir-cl",
    "/d/bad-dir-cl?create=1",
    "/render",
    "/api/auth/login",
])
def test_invalid_content_length_returns_single_400(srv, path, cl_val):
    req = (
        f"POST {path} HTTP/1.1\r\n"
        f"Host: localhost\r\n"
        f"User-Agent: curl/8.0\r\n"
        f"Content-Type: text/plain\r\n"
        f"Content-Length: {cl_val}\r\n"
        f"\r\n"
    ).encode("ascii")
    resp = _raw_http(srv.port, req)
    assert resp.count(b"HTTP/1.1 ") == 1, resp
    assert b" 400 " in resp.split(b"\r\n", 1)[0], resp
    assert b"invalid Content-Length" in resp


def test_oversized_put_returns_single_413_no_phantom_411(srv):
    st, d = srv.upload_raw(b"hello", name="single.txt")
    assert st == 200
    req = (
        f"PUT /{d['id']} HTTP/1.1\r\n"
        f"Host: localhost\r\n"
        f"User-Agent: curl/8.0\r\n"
        f"Content-Type: text/plain\r\n"
        f"Content-Length: 999999999\r\n"
        f"\r\n"
    ).encode("ascii")
    resp = _raw_http(srv.port, req)
    assert resp.count(b"HTTP/1.1 ") == 1, resp
    assert b" 413 " in resp.split(b"\r\n", 1)[0], resp


def test_pics_invalid_content_length_returns_400(srv):
    st, g = srv.jpost("/pics?create=1&name=p0-pics-cl", headers=AGENT)
    assert st == 200
    gid = g["id"]
    for path, ctype in (
        (f"/pics/g/{gid}?name=a.jpg", "image/jpeg"),
        (f"/pics/g/{gid}?comment=1", "application/json"),
    ):
        req = (
            f"POST {path} HTTP/1.1\r\n"
            f"Host: localhost\r\n"
            f"User-Agent: curl/8.0\r\n"
            f"Content-Type: {ctype}\r\n"
            f"Content-Length: -5\r\n"
            f"\r\n"
        ).encode("ascii")
        resp = _raw_http(srv.port, req)
        assert resp.count(b"HTTP/1.1 ") == 1, resp
        assert b" 400 " in resp.split(b"\r\n", 1)[0], resp


def test_mailer_recovers_after_transient_error_and_reconnects_per_send(monkeypatch):
    from throway import mailer

    mailer._reset_for_test()
    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "user")
    monkeypatch.setenv("SMTP_PASS", "pass")
    monkeypatch.setenv("MAIL_FROM", "noreply@example.test")
    monkeypatch.setenv("MAIL_DAILY_MAX", "100")
    monkeypatch.setenv("MAIL_PER_MINUTE", "100")

    events = []
    attempt = {"n": 0}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            attempt["n"] += 1
            self.id = attempt["n"]
            self.closed = False
            events.append(("connect", self.id))
            if self.id == 1:
                raise OSError("transient network blip")

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.close()

        def starttls(self):
            events.append(("starttls", self.id))

        def login(self, u, p):
            events.append(("login", self.id))

        def send_message(self, msg):
            events.append(("send", self.id, msg["To"]))

        def close(self):
            if not self.closed:
                self.closed = True
                events.append(("close", self.id))

    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)

    with pytest.raises(OSError):
        mailer.send_mail("a@example.test", "s1", "b1")
    assert mailer.peek_mail_budget()["sent_today"] == 0

    r2 = mailer.send_mail("a@example.test", "s2", "b2")
    r3 = mailer.send_mail("b@example.test", "s3", "b3")
    assert r2 == {"dry_run": False, "to": "a@example.test"}
    assert r3 == {"dry_run": False, "to": "b@example.test"}
    assert mailer.peek_mail_budget()["sent_today"] == 2
    assert ("close", 2) in events and ("close", 3) in events
    assert ("connect", 2) in events and ("connect", 3) in events

    errors = []

    def worker(i):
        try:
            mailer.send_mail(f"u{i}@example.test", "s", "b")
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert mailer.peek_mail_budget()["sent_today"] == 8


# ── P1 ─────────────────────────────────────────────────────────────────

def test_xff_leftmost_spoofing_cannot_bypass_flag_dedup(srv):
    """Rotating spoofed leftmost X-Forwarded-For values while the rightmost
    proxy-appended client IP stays fixed must deduplicate as the SAME reporter."""
    st, d = srv.jpost("/?name=pub-xff.txt&listed=1", data=b"hello", headers=AGENT)
    assert st == 200
    fid = d["id"]
    for spoof in ("1.1.1.1", "2.2.2.2", "3.3.3.3"):
        st, r = srv.jpost(
            "/browse/flag",
            data=json.dumps({"kind": "file", "id": fid}).encode(),
            headers={**JSON_H, "X-Forwarded-For": f"{spoof}, 203.0.113.42"},
        )
        assert st == 200
    assert r["flags"] == 1
    assert r["hidden"] is False

    # X-Real-IP overrides X-Forwarded-For when set by edge proxy
    st, r2 = srv.jpost(
        "/browse/flag",
        data=json.dumps({"kind": "file", "id": fid}).encode(),
        headers={**JSON_H, "X-Real-IP": "203.0.113.42", "X-Forwarded-For": "9.9.9.9"},
    )
    assert st == 200 and r2["already_flagged"] is True and r2["flags"] == 1


def test_secure_cookie_flag_on_https_and_omitted_on_http(tmp_path):
    # Default PUBLIC_BASE is https://skale.dev/throway -> Secure set
    s_https = Server(tmp_path / "https", env_extra={"THROWAWAY_ADMIN_TOKEN": "tok-sec"})
    try:
        st, hd, _ = s_https.post(
            "/admin/login",
            data=json.dumps({"token": "tok-sec"}).encode(),
            headers=JSON_H,
        )
        assert st == 200
        sc = _hdr(hd, "Set-Cookie") or ""
        assert "HttpOnly" in sc and "Secure" in sc
    finally:
        s_https.stop()

    # Plain http PUBLIC_BASE -> Secure omitted (so local dev browsers accept cookie)
    s_http = Server(
        tmp_path / "http",
        env_extra={
            "THROWAWAY_ADMIN_TOKEN": "tok-sec",
            "THROWAWAY_PUBLIC_BASE": "http://127.0.0.1:8111",
        },
    )
    try:
        st, hd, _ = s_http.post(
            "/admin/login",
            data=json.dumps({"token": "tok-sec"}).encode(),
            headers=JSON_H,
        )
        assert st == 200
        sc = _hdr(hd, "Set-Cookie") or ""
        assert "HttpOnly" in sc and "Secure" not in sc
    finally:
        s_http.stop()


def test_server_daemon_threads_and_hits_sweep():
    import store
    assert store.StoreServer.daemon_threads is True
    assert store.Handler.timeout == store.SOCKET_TIMEOUT
    # Stale IP entries get swept from _hits
    with store._hits_lock:
        store._hits["198.51.100.250"] = [1.0]
        store._hits_last_sweep = 0.0
    assert store.allowed("198.51.100.251") is True
    with store._hits_lock:
        assert "198.51.100.250" not in store._hits


# ── P2 ─────────────────────────────────────────────────────────────────

def test_atomic_json_unique_temp_files_under_concurrency(tmp_path):
    from throway import storage

    target = str(tmp_path / "state.json")
    errors = []

    def writer(i):
        try:
            for j in range(25):
                storage.atomic_json(target, {"w": i, "j": j})
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    data = json.load(open(target, encoding="utf-8"))
    assert "w" in data and "j" in data
    # No leftover .part temp files
    assert [f for f in os.listdir(tmp_path) if f.endswith(".part")] == []


def test_concurrent_comments_no_lost_updates(srv):
    """N concurrent POST /d/<key>/comments must persist all N comments without lost updates."""
    st, _ = srv.jpost("/?dir=1&name=cmt-race-dir", headers=AGENT)
    assert st == 200
    n_threads = 10
    results = []
    lock = threading.Lock()

    def post_one(i):
        st_c, _, raw = srv.post(
            "/d/cmt-race-dir/comments",
            data=json.dumps({"target": f"sec-{i}", "text": f"note {i}"}).encode(),
            headers=JSON_H,
        )
        with lock:
            results.append((i, st_c, raw))

    threads = [threading.Thread(target=post_one, args=(i,)) for i in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(results) == n_threads
    assert all(st_c == 201 for _, st_c, _ in results), results
    st_g, _, raw_g = srv.get("/d/cmt-race-dir/comments", headers=AGENT)
    assert st_g == 200
    got = json.loads(raw_g)
    assert got["total"] == n_threads
    assert {c["text"] for c in got["comments"]} == {f"note {i}" for i in range(n_threads)}


def test_concurrent_authreg_sessions_no_lost_updates(tmp_path, monkeypatch):
    from throway import authreg

    authreg.set_users_file_for_test(str(tmp_path / "users.json"))
    n_threads = 10
    tokens = []
    lock = threading.Lock()

    def issue(i):
        tok = authreg.issue_session(f"u{i}@example.test")
        with lock:
            tokens.append((i, tok))

    threads = [threading.Thread(target=issue, args=(i,)) for i in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(tokens) == n_threads
    for i, tok in tokens:
        assert authreg.session_norm(tok) == f"u{i}@example.test"


def test_multipart_rfc5987_utf8_filename_and_long_header(srv):
    b = "----rfc5987bound"
    pad = "X-Long-Header: " + ("a" * 300) + "\r\n"
    payload = (
        f"--{b}\r\n"
        f"{pad}"
        f"Content-Disposition: form-data; name=\"f\"; filename*=UTF-8''%C3%BCber-note.txt\r\n"
        f"Content-Type: text/plain\r\n\r\n"
        f"exact bytes\n\r\n"
        f"--{b}--\r\n"
    ).encode("utf-8")
    st, d = srv.jpost(
        "/",
        data=payload,
        headers={**AGENT, "Content-Type": f"multipart/form-data; boundary={b}"},
    )
    assert st == 200, d
    assert d["name"] == "über-note.txt"
    assert srv.get(f"/{d['id']}", headers=AGENT)[2] == b"exact bytes\n"


@pytest.mark.parametrize("host", ["127.0.0.1", "10.0.0.1", "169.254.169.254", "100.64.0.1", "::ffff:127.0.0.1"])
def test_ssrf_blocks_non_global_ips_including_cgnat(host, monkeypatch):
    import store
    monkeypatch.setattr(store, "ALLOW_PRIVATE_FETCH", False)
    with pytest.raises(store._FetchError) as exc:
        store._assert_public_host(host)
    assert exc.value.code == 400


def test_pics_strips_png_and_webp_metadata_losslessly():
    from PIL import Image, PngImagePlugin
    from throway import pics

    # PNG with tEXt + eXIf metadata
    im = Image.new("RGB", (32, 32), (10, 20, 30))
    info = PngImagePlugin.PngInfo()
    info.add_text("Author", "Secret GPS Author")
    exif = Image.Exif()
    exif[0x010E] = "Secret Exif Description"
    buf = io.BytesIO()
    im.save(buf, "PNG", pnginfo=info, exif=exif)
    raw_png = buf.getvalue()
    assert b"Secret GPS Author" in raw_png
    assert b"Secret Exif Description" in raw_png

    out_png, ct_png, w, h = pics.process_image(raw_png)
    assert ct_png == "image/png" and (w, h) == (32, 32)
    assert b"Secret GPS Author" not in out_png
    assert b"Secret Exif Description" not in out_png
    with Image.open(io.BytesIO(out_png)) as decoded:
        assert decoded.getpixel((0, 0)) == (10, 20, 30)

    # WebP with EXIF + XMP metadata
    buf2 = io.BytesIO()
    im.save(buf2, "WEBP", exif=exif.tobytes(), xmp=b"<xmp>SecretXMP</xmp>")
    raw_webp = buf2.getvalue()
    assert b"Secret Exif Description" in raw_webp
    assert b"SecretXMP" in raw_webp

    out_webp, ct_webp, w2, h2 = pics.process_image(raw_webp)
    assert ct_webp == "image/webp" and (w2, h2) == (32, 32)
    assert b"Secret Exif Description" not in out_webp
    assert b"SecretXMP" not in out_webp
    with Image.open(io.BytesIO(out_webp)) as decoded2:
        assert decoded2.size == (32, 32)


def test_411_error_code_parity_between_store_and_contract():
    import store
    from throway import contract
    c411 = [e["code"] for e in contract.errors() if e["http"] == 411]
    assert c411 == [store._ERR_CODES[411]] == ["length_required"]


@pytest.mark.parametrize("target", ["/", "//", "/?x=1", "/.", "/..", "/./", "/../"])
def test_delete_without_id_never_wipes_storage_root(tmp_path, target):
    """DELETE / hatte fid == "" -> rmtree(ROOT): der ganze Speicher war weg."""
    s = Server(str(tmp_path))
    try:
        host = f"Host: localhost:{s.port}\r\nUser-Agent: curl/8.0\r\nConnection: close\r\n"
        up = _raw_http(s.port, f"POST /?name=keep.txt HTTP/1.1\r\n{host}Content-Length: 4\r\n\r\nkeep".encode())
        fid = json.loads(up.split(b"\r\n\r\n", 1)[1])["id"]
        res = _raw_http(s.port, f"DELETE {target} HTTP/1.1\r\n{host}\r\n".encode())
        assert b" 404 " in res.split(b"\r\n", 1)[0]
        got = _raw_http(s.port, f"GET /{fid} HTTP/1.1\r\n{host}\r\n".encode())
        assert got.split(b"\r\n", 1)[0].split()[1] == b"200" and got.endswith(b"keep")
    finally:
        s.stop()


def test_admin_delete_rejects_root_ids(tmp_path):
    from throway import moderation
    (tmp_path / "keep").write_text("x")
    for bad in ("", ".", "..", "../x", ".users-auth.json"):
        assert moderation._apply_delete(str(tmp_path), "bundle", bad) is False
    assert (tmp_path / "keep").exists()
