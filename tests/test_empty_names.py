"""1.87.5: file names that sanitize to nothing ("", "/") crashed the request —
the connection broke off without a response."""
import json

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(tmp_path_factory.mktemp("empty"))
    yield s
    s.stop()


def _form(*parts):
    body, ctype = multipart([(n, d, "text/plain") for n, d in parts])
    return {"data": body, "headers": {**AGENT, "Content-Type": ctype}}


@pytest.mark.parametrize("query", ["/?name=", "/?name=%2F"])
def test_raw_upload_falls_back_to_the_id(srv, query):
    st, up = srv.jpost(query, data=b"x", headers=AGENT)
    assert st == 200 and up["name"] == up["id"]
    assert srv.get(f"/{up['id']}", headers=AGENT)[2] == b"x"


def test_multipart_upload_falls_back_to_the_id(srv):
    st, up = srv.jpost("/", **_form(("/", b"x")))
    assert st == 200 and up["name"] == up["id"]


def test_rename_to_nothing_is_400(srv):
    _, up = srv.jpost("/?name=a.txt", data=b"x", headers=AGENT)
    st, d = srv.jpost(f"/{up['id']}?name=%2F", data=b"", headers=AGENT)
    assert (st, d["code"]) == (400, "bad_request")


def test_dir_uploads_without_a_usable_name_are_400(srv):
    assert srv.post("/?dir=1&name=empty-one", headers=AGENT)[0] == 200
    for path in ("/d/empty-one", "/?dir=1&name=empty-one", "/?dir=1&name=empty-new"):
        st, d = srv.jpost(path, **_form(("/", b"x")))
        assert (st, d["code"]) == (400, "bad_request"), path
    assert srv.get("/d/empty-new", headers=AGENT)[0] == 404      # nothing half-created
    st, _ = srv.jpost("/d/empty-one", **_form(("/", b"x"), ("ok.txt", b"y")))
    assert st == 200                                             # usable parts still land
    assert [f["name"] for f in json.loads(srv.get("/d/empty-one", headers=AGENT)[2])["files"]] == ["ok.txt"]


def test_new_dir_with_an_oversized_file_is_413_not_silently_empty(srv):
    st, d = srv.jpost("/?dir=1&name=empty-big", **_form(("big.txt", b"x" * (5 * 1024 * 1024 + 1))))
    assert (st, d["code"]) == (413, "too_large")
    assert srv.get("/d/empty-big", headers=AGENT)[0] == 404


def test_gallery_upload_without_a_usable_name(srv):
    st, g = srv.jpost("/pics?create=1&name=empty-gal", data=b"", headers=AGENT)
    assert st == 200
    st, d = srv.jpost(f"/pics/g/{g['id']}", **_form(("/", b"no image")))
    assert st == 207 and len(d["errors"]) == 1 and d["errors"][0].startswith("file: ")
