"""1.87.4: once=1 means exactly one reader gets the content.

Three ways around it: parallel GETs all read the file before the first one
deleted it, a HEAD (link checkers) burned it unread, and ?thumb=1 fell back to
the original bytes for anything that is not an image — without burning.
"""
import io
from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import Server

AGENT = {"User-Agent": "curl/8.0"}


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(tmp_path_factory.mktemp("once"), env_extra={"THROWAWAY_RATE_LIMIT": "100000"})
    yield s
    s.stop()


def _up(srv, data, name="s.txt"):
    st, meta = srv.upload_raw(data, name=name, qs="once=1")
    assert st == 200
    return "/" + meta["id"]


def _header(headers, name):
    return {k.lower(): v for k, v in headers.items()}.get(name)


def test_parallel_gets_have_exactly_one_reader(srv):
    data = b"s" * 200_000
    with ThreadPoolExecutor(8) as ex:
        for _ in range(20):
            path = _up(srv, data)
            res = list(ex.map(lambda _: srv.get(path, headers=AGENT), range(8)))
            assert sorted(r[0] for r in res) == [200] + [404] * 7
            assert [r[2] for r in res if r[0] == 200] == [data]


def test_head_does_not_burn(srv):
    path = _up(srv, b"secret")
    for _ in range(2):
        st, hd, body = srv.request("HEAD", path, headers=AGENT)
        assert (st, body, _header(hd, "content-length"), _header(hd, "x-once")) == (200, b"", "6", "1")
    assert srv.get(path, headers=AGENT)[2] == b"secret"
    assert srv.get(path, headers=AGENT)[0] == 404
    assert srv.request("HEAD", path, headers=AGENT)[0] == 404


@pytest.mark.parametrize("name", ["s.txt", "fake.png"])
def test_thumb_never_hands_out_the_content(srv, name):
    path = _up(srv, b"secret", name)
    st, _, body = srv.get(path + "?thumb=1", headers=AGENT)
    assert st == 404 and b"secret" not in body
    assert srv.get(path, headers=AGENT)[2] == b"secret"      # and does not burn it


def test_thumb_of_a_once_image_still_previews(srv):
    Image = pytest.importorskip("PIL.Image")
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), "red").save(buf, "PNG")
    path = _up(srv, buf.getvalue(), "p.png")
    st, hd, body = srv.get(path + "?thumb=1", headers=AGENT)
    assert (st, _header(hd, "content-type")) == (200, "image/webp") and body != buf.getvalue()
    assert srv.get(path, headers=AGENT)[2] == buf.getvalue()
    assert srv.get(path + "?thumb=1", headers=AGENT)[0] == 404
