"""1.99.16: views=N — a link ends after N reads, never one more."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import Server

AGENT = {"User-Agent": "curl/8.0"}
NAV = {"User-Agent": "Mozilla/5.0", "Accept": "text/html"}


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(tmp_path_factory.mktemp("views"), env_extra={"THROWAWAY_RATE_LIMIT": "100000", "THROWAWAY_HTML_RENDER_AUTH": "0"})
    yield s
    s.stop()


def _up(srv, qs, data=b"text"):
    return srv.jpost("/?name=a.txt&" + qs, data=data, headers=AGENT)


def _left(headers):
    return {k.lower(): v for k, v in headers.items()}.get("x-views-left")


def test_counts_down_and_ends(srv):
    st, d = _up(srv, "views=3")
    assert st == 200 and d["views_left"] == 3 and "once" not in d
    p = "/" + d["id"]
    assert srv.request("HEAD", p, headers=AGENT)[0] == 200
    assert srv.get(p, headers={"User-Agent": "Twitterbot/1.0"})[2].count(b"Opens 3 more times") >= 1
    assert srv.get(p + "?thumb=1", headers=AGENT)[0] == 404
    got = [srv.get(p, headers=AGENT) for _ in range(4)]
    assert [g[0] for g in got] == [200, 200, 200, 404]
    assert [_left(g[1]) for g in got[:3]] == ["2", "1", "0"] and got[2][2] == b"text"


def test_parallel_reads_never_exceed_the_limit(srv):
    with ThreadPoolExecutor(12) as ex:
        for _ in range(10):
            p = "/" + _up(srv, "views=5", b"x" * 100_000)[1]["id"]
            codes = sorted(r[0] for r in ex.map(lambda _, p=p: srv.get(p, headers=AGENT), range(12)))
            assert codes == [200] * 5 + [404] * 7


def test_limits_and_short_form(srv):
    for bad in ("views=101", "views=-1", "views=x", "views=", "views=1.5", "views=99999999999999", "once=maybe"):
        assert _up(srv, bad)[0] == 400, bad
    assert _up(srv, "views=100")[1]["views_left"] == 100
    assert "views_left" not in _up(srv, "views=0")[1]
    d = _up(srv, "once=1")[1]
    assert d["once"] is True and d["views_left"] == 1


def test_change_later(srv):
    f = _up(srv, "")[1]["id"]
    post = lambda qs: srv.jpost(f"/{f}?{qs}", data=b"", headers=AGENT)
    assert post("views=2")[1]["views_left"] == 2
    srv.get("/" + f, headers=AGENT)
    d = post("ttl=1h")[1]
    assert d["views_left"] == 1 and d["once"] is True
    assert post("move=some-name")[0] == 400
    assert "views_left" not in post("views=0")[1]
    assert [srv.get("/" + f, headers=AGENT)[0] for _ in range(3)] == [200] * 3


def test_forever_and_views_exclude_each_other(srv):
    assert _up(srv, "listed=1&ttl=forever&views=3")[0] == 400
    f = _up(srv, "listed=1&views=3")[1]["id"]
    assert srv.jpost(f"/{f}?ttl=forever", data=b"", headers=AGENT)[0] == 400


def test_not_for_folders_or_several_files(srv):
    from conftest import multipart
    body, ctype = multipart([("a.txt", b"1", "text/plain"), ("b.txt", b"2", "text/plain")])
    assert srv.jpost("/?views=2", data=body, headers={**AGENT, "Content-Type": ctype})[0] == 400
    assert srv.jpost("/?dir=1&views=2", data=b"", headers=AGENT)[0] == 400
    assert _up(srv, "views=2&share=some-dir")[0] == 400


def test_private_note_and_warning_page_say_how_often(srv):
    d = srv.jpost("/?secret=1&views=3", data=b"n" * 40, headers=AGENT)[1]
    p = "/" + d["id"]
    assert b"Opens 3 more times" in srv.get(p, headers=NAV)[2]
    assert srv.get(p + "?raw=1", headers=AGENT)[0] == 200
    assert b'"views_left": 2' in srv.get(p, headers=AGENT)[2]
    h = srv.jpost("/?name=p.html&views=4", data=b"<h1>x</h1>", headers=AGENT)[1]["id"]
    assert b"opens 4 more times" in srv.get("/" + h, headers={**NAV, "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate"})[2]
