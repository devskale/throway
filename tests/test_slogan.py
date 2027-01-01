"""1.99.12: throway describes itself with one sentence, from theme.SLOGAN."""
import pathlib

import pytest
from conftest import Server

from throway import mailer, theme

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture()
def srv(tmp_path):
    s = Server(str(tmp_path / "r"))
    yield s
    s.stop()


def test_slogan_is_everywhere(srv):
    page = theme.SLOGAN.replace("&", "&amp;")
    browser = {"User-Agent": "Mozilla/5.0", "Accept": "text/html"}
    for path in ("/", "/help", "/help/files"):
        assert page in srv.get(path, headers=browser)[2].decode(), path
    for path in ("/", "/write_for_agents"):
        assert theme.SLOGAN in srv.get(path, headers={"User-Agent": "curl/8"})[2].decode(), path
    assert theme.SLOGAN in mailer._footer()
    for doc in ("README.md", "API.md"):
        assert theme.SLOGAN in (ROOT / doc).read_text(encoding="utf-8")[:600], doc
