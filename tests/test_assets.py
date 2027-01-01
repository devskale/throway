"""1.56.1 — /assets/: statische Homepage-Assets (throway/static),
Whitelist, Content-Type, Cache-Header."""

from conftest import Server

import pytest

AGENT = {"User-Agent": "curl/8.0"}


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "main")
    yield s
    s.stop()


def test_assets_served_with_type_and_cache(srv):
    st, h, b = srv.get("/assets/index.js", AGENT)
    assert st == 200 and "javascript" in h.get("Content-Type", "")
    assert "max-age" in h.get("Cache-Control", "")
    assert b"applyAuth" in b                       # das echte homepage-js
    st, h, b = srv.get("/assets/index.css", AGENT)
    assert st == 200 and "css" in h.get("Content-Type", "")


def test_every_page_of_ours_has_the_icon(srv):
    nav = {"User-Agent": "Mozilla/5.0 Chrome/143", "Accept": "text/html"}
    for name, magic in (("icon.svg", b"<svg"), ("icon-32.png", b"\x89PNG"), ("apple-touch-icon.png", b"\x89PNG"), ("og.png", b"\x89PNG")):
        st, h, b = srv.get(f"/assets/{name}", AGENT)
        assert st == 200 and b.startswith(magic) and h.get("Content-Type", "").startswith("image/"), name
    md = srv.upload_raw(b"# hi", name="a.md")[1]["id"]
    srv.post("/?dir=1&name=icon-dir")
    for path in ("/", "/browse", "/d", "/pics", "/d/icon-dir", "/report", "/admin", f"/{md}", f"/{md}?edit=1", "/nope"):
        assert b"/throway/assets/icon.svg" in srv.get(path, nav)[2], path
    own = srv.upload_raw(b"<html><body>x</body></html>", name="a.html")[1]["id"]
    assert b"icon.svg" not in srv.get(f"/{own}", nav)[2]


def test_assets_whitelist(srv):
    for bad in ("/assets/evil.js", "/assets/../store.py", "/assets/"):
        st, _, _ = srv.get(bad, AGENT)
        assert st == 404, bad


def test_comments_client_assets(srv):
    """1.69.0 — der Kommentar-Client ist ein Modul: JS + CSS aus /assets/."""
    st, h, b = srv.get("/assets/comments.js", AGENT)
    assert st == 200 and "javascript" in h.get("Content-Type", "")
    assert "max-age" in h.get("Cache-Control", "")
    assert b"/assets/comments.css" in b            # laedt sein Stylesheet selbst
    assert b"'/comments'" in b                     # Endpunkt aus der Seitenadresse
    st, h, b = srv.get("/assets/comments.css", AGENT)
    assert st == 200 and "css" in h.get("Content-Type", "")
    assert b"#cmt-pop" in b and b"#cmt-dock" in b


def test_plain_clicks_stay_with_the_page(srv):
    """1.99.17 — kommentiert wird nur mit Cmd/Strg oder ueber den +-Knopf."""
    js = srv.get("/assets/comments.js", AGENT)[2].decode()
    assert "return MAC ? e.metaKey : e.ctrlKey" in js
    for start in ("document.addEventListener('pointerdown'", "document.addEventListener('click'"):
        assert "!mod(e)) return;" in js.split(start, 1)[1][:1100], start
    assert "plus.id = 'cmt-new'" in js


def test_comments_help_names_the_one_tag(srv):
    """Die Hilfe traegt das eine Tag — mit der echten Basis, nicht hartkodiert."""
    st, _, b = srv.get("/help/comments", AGENT)
    assert st == 200
    assert b"/assets/comments.js" in b and b"defer" in b
    assert b"{PUBLIC_BASE}" not in b
