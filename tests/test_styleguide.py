"""docs/UX.md — was sich am Styleguide messen laesst."""
import re
from pathlib import Path

import pytest
from conftest import Server

from throway import theme

ROOT = Path(__file__).resolve().parent.parent
NAV = {"User-Agent": "Mozilla/5.0 (Macintosh) Chrome/120", "Accept": "text/html"}
SIZES = {".8", ".85", ".95", "1", "1.08", "1.2", "1.5", "1.85", "2.15"}
SOURCES = [p for p in (ROOT / "throway").glob("*.py") if p.name != "mailer.py"] + [
    ROOT / "store.py", ROOT / "throway/static/index.css"]


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "main")
    yield s
    s.stop()


def test_one_type_scale():
    for p in SOURCES:
        text = p.read_text(encoding="utf-8")
        found = set(re.findall(r"font(?:-size)?:(?:\d{3} )?([0-9]*\.?[0-9]+)rem", text))
        if p.name == "pics.py":
            found.discard("1.9")          # die Pfeile der Bildansicht
        assert found <= SIZES, (p.name, found - SIZES)


def test_guide_names_the_real_colours():
    guide = (ROOT / "docs/UX.md").read_text(encoding="utf-8")
    light, dark = theme.TOKENS.split("@media", 1)
    for name in ("bg", "card", "ink", "muted", "line", "brand", "danger", "ok"):
        row = next(x for x in guide.splitlines() if x.startswith(f"| `--{name}` |"))
        for part in (light, dark):
            assert f"`{re.search(rf'--{name}:(#[0-9a-f]+)', part)[1]}`" in row, name


def test_titles_and_words(srv):
    srv.post("/?dir=1&name=guide-dir&listed=1")
    for path, title in (("/browse", "Public uploads"), ("/d", "Public folders"), ("/d/guide-dir", "guide-dir"),
                        ("/d/guide-dir/history", "History of guide-dir"), ("/pics", "Galleries"), ("/help", "Help"),
                        ("/help/comments", "Comments"), ("/report", "Report abuse"), ("/admin", "Admin")):
        page = srv.get(path, headers=NAV)[2].decode()
        assert f"<title>{title} — throway</title>" in page, path
        assert page.count("<h1") == 1, path
