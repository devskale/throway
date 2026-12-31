"""1.87.3: file names outside latin-1 in Content-Disposition.

The header line could not be encoded, so the connection broke off without a
response — and a once=1 file had already been deleted by then.
"""
import json
from urllib.parse import quote, unquote

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}
NAMES = [("日本.bin", "__.bin"), ("a–b.bin", "a_b.bin"), ("über.bin", "uber.bin"), ("🎉 x.bin", "_ x.bin")]


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(tmp_path_factory.mktemp("names"))
    yield s
    s.stop()


def _disp(headers):
    value, = [v for k, v in headers.items() if k.lower() == "content-disposition"]
    return value


def _check(value, kind, name, fallback):
    assert value.isascii()
    plain, star = value.split("; filename*=UTF-8''")
    assert plain == f'{kind}; filename="{fallback}"'
    assert unquote(star) == name


@pytest.mark.parametrize("name,fallback", NAMES)
@pytest.mark.parametrize("once", ["", "&once=1"])
def test_unicode_name_downloads(srv, name, fallback, once):
    _, up = srv.jpost(f"/?name={quote(name)}{once}", data=b"payload")
    st, hd, body = srv.get(f"/{up['id']}?download=1", headers=AGENT)
    assert (st, body) == (200, b"payload")
    _check(_disp(hd), "attachment", name, fallback)


def test_unicode_name_from_browser_form(srv):
    """Browsers put raw UTF-8 into the multipart filename."""
    body, ctype = multipart([("日本.bin", b"payload", "application/octet-stream")])
    _, up = srv.jpost("/", data=body, headers={"Content-Type": ctype})
    st, hd, got = srv.get(f"/{up['id']}", headers=AGENT)
    assert (st, got) == (200, b"payload")
    _check(_disp(hd), "attachment", "日本.bin", "__.bin")


def test_unicode_name_inline_media_and_dir_file(srv):
    _, up = srv.jpost(f"/?name={quote('日本.mp4')}", data=b"payload")
    st, hd, body = srv.get(f"/{up['id']}", headers=AGENT)
    assert (st, body) == (200, b"payload")
    _check(_disp(hd), "inline", "日本.mp4", "__.mp4")

    body, ctype = multipart([("日本.bin", b"payload", "application/octet-stream")])
    assert srv.post("/?dir=1&name=names-dir", data=body, headers={"Content-Type": ctype})[0] == 200
    st, hd, got = srv.get(f"/d/names-dir/{quote('日本.bin')}", headers=AGENT)
    assert (st, got) == (200, b"payload")
    _check(_disp(hd), "attachment", "日本.bin", "__.bin")


def test_ascii_name_header_unchanged(srv):
    up = json.loads(srv.post("/?name=plain%20file.bin", data=b"x")[2])
    assert _disp(srv.get(f"/{up['id']}", headers=AGENT)[1]) == 'attachment; filename="plain file.bin"'
