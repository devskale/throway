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


def test_comments_help_names_the_one_tag(srv):
    """Die Hilfe traegt das eine Tag — mit der echten Basis, nicht hartkodiert."""
    st, _, b = srv.get("/help/comments", AGENT)
    assert st == 200
    assert b"/assets/comments.js" in b and b"defer" in b
    assert b"{PUBLIC_BASE}" not in b
