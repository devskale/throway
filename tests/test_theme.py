"""1.94.0: one look for all pages (throway/theme.py)."""
import re

import pytest

from conftest import Server, multipart
from throway import theme


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "main")
    yield s
    s.stop()


NAV = {"User-Agent": "Mozilla/5.0 (Macintosh) Chrome/130", "Accept": "text/html"}


def _lum(h):
    h = h.lstrip("#")
    h = "".join(c * 2 for c in h) if len(h) == 3 else h
    v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def _ratio(a, b):
    a, b = sorted((_lum(a), _lum(b)), reverse=True)
    return (a + .05) / (b + .05)


def test_text_is_readable_in_light_and_dark():
    light, dark = theme.TOKENS.split("@media")
    for block in (light, dark):
        t = dict(re.findall(r"--([\w-]+):(#[0-9a-f]+)", block))
        for ink in ("ink", "muted", "danger", "ok", "cat-1"):
            for paper in ("bg", "card"):
                assert _ratio(t[ink], t[paper]) >= 4.5, (ink, paper)
        assert _ratio(t["on"], t["accent"]) >= 4.5


def test_every_page_has_the_shared_look_and_header(srv):
    body, ctype = multipart([("n.txt", b"x", "text/plain"), ("m.md", b"# hi", "text/markdown")])
    srv.post("/?dir=1&name=look-1&tag=docs", data=body, headers={"Content-Type": ctype})
    st, b = srv.jpost("/", data=body, headers={"Content-Type": ctype, "User-Agent": "curl/8"})
    assert st == 200
    for p in ("/", "/browse", "/d", "/d/look-1", "/d/look-1/history", "/pics", "/help", "/help/files",
              "/report", "/admin", "/copy_for_agents", "/nope-look", "/d/look-1/m.md", "/d/look-1/n.txt?edit=1"):
        h = srv.get(p, headers=NAV)[2].decode()
        assert theme.TOKENS in h, p
        rest = h.replace(theme.TOKENS, "").replace(f"theme-color content='{theme.BRAND}'", "")
        assert theme.BRAND not in rest and "border-radius:999px" not in h, p     # colours only from the tokens, no pills
        if "look-1/m.md" not in p and "edit" not in p:
            assert h.count("class=logo") == 1, p
