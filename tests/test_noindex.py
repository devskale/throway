"""Behavior tests: index main pages, NEVER index user throway pages (1.69.2).

Allowlisted HTML main pages (/, /help, /help/<topic>, /assets/*) return 200
without X-Robots-Tag. Machine-only endpoints (/api, /write_for_agents) and
every user-content route (uploads, bundles, dirs, dir files, pics galleries/images,
query variants, and all non-200 responses) carry `X-Robots-Tag: noindex, nofollow`.
"""
import pytest

from conftest import Server, multipart


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(str(tmp_path_factory.mktemp("noindex")))
    yield s
    s.stop()


def _xrobots(headers):
    for k, v in headers.items():
        if k.lower() == "x-robots-tag":
            return v
    return None


def test_main_pages_stay_indexable(srv):
    for path in (
        "/",
        "/help",
        "/help/files",
        "/assets/index.css?v=1.69.2",
        "/assets/index.js?v=1.69.2",
    ):
        st, hd, _ = srv.get(path, headers={"User-Agent": "Mozilla/5.0"})
        assert st == 200, path
        assert _xrobots(hd) is None, f"main page {path} should be indexable, got {_xrobots(hd)}"


def test_raw_agent_endpoints_are_noindex(srv):
    """1.99.23: /api (JSON) and /write_for_agents (text/plain) stay 200 for agents
    but carry X-Robots-Tag: noindex, nofollow so they never outrank / in Google."""
    for path in ("/api", "/write_for_agents"):
        st, hd, _ = srv.get(path, headers={"User-Agent": "Googlebot/2.1"})
        assert st == 200, path
        assert _xrobots(hd) == "noindex, nofollow", f"{path}: got {_xrobots(hd)}"


def test_uploaded_html_and_text_noindex(srv):
    st, d = srv.upload_raw(b"<html><body><h1>hi</h1></body></html>", name="page.html")
    assert st == 200
    fid = d["id"]
    for ua in ("Mozilla/5.0", "Twitterbot/1.0", "curl/8.7.1"):
        st, hd, _ = srv.get(f"/{fid}", headers={"User-Agent": ua})
        assert st == 200
        assert _xrobots(hd) == "noindex, nofollow", ua

    st, d2 = srv.upload_raw(b"hello world", name="note.txt")
    assert st == 200
    st, hd, _ = srv.get(f"/{d2['id']}")
    assert st == 200
    assert _xrobots(hd) == "noindex, nofollow"


def test_bundles_dirs_pics_errors_and_queries_noindex(srv):
    # Bundle
    body, ct = multipart([
        ("index.html", b"<html><body>bundle</body></html>", "text/html"),
        ("a.txt", b"hello", "text/plain"),
    ])
    st, b = srv.jpost("/", data=body, headers={"Content-Type": ct})
    assert st == 200
    st, hd, _ = srv.get(f"/{b['id']}", headers={"User-Agent": "Mozilla/5.0"})
    assert st == 200
    assert _xrobots(hd) == "noindex, nofollow"

    # Dir + dir file
    st, d = srv.jpost("/?dir=1&name=noindex-test")
    assert st == 200
    st, _, _ = srv.put("/d/noindex-test/page.html", data=b"<html>hi</html>")
    assert st in (200, 201)

    # Pics gallery
    st, g = srv.jpost("/pics?create=1&name=noindex-gal")
    assert st == 200

    for path, expected_code in (
        ("/d", 200),
        ("/d/noindex-test", 200),
        ("/d/noindex-test/page.html", 200),
        ("/pics", 200),
        ("/pics/g/noindex-gal", 200),
        ("/?foo=bar", 200),
        ("/help/nonexistent-topic-xyz", 404),
        ("/does-not-exist-404", 404),
    ):
        st, hd, _ = srv.get(path, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})
        assert st == expected_code, f"{path}: got {st}"
        assert _xrobots(hd) == "noindex, nofollow", f"{path}: got {_xrobots(hd)}"
