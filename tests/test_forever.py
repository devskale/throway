"""Public uploads without an end, oldest first (1.99.10)."""
import json

import pytest
from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}


@pytest.fixture()
def small(tmp_path):
    s = Server(tmp_path, env_extra={"THROWAWAY_PUBLIC_POOL_BYTES": "2500", "THROWAWAY_POOL_BYTES": "3000"})
    yield s
    s.stop()


def _post(s, path, data=b"", headers=AGENT):
    st, _, b = s.post(path, data, headers)
    return st, json.loads(b)


def _gone(s, r):
    return s.get(r["url"][len("https://skale.dev/throway"):], AGENT)[0] == 404


def test_public_only(small):
    for qs in ("ttl=forever", "ttl=forever&listed=0", "ttl=forever&listed=1&once=1"):
        assert _post(small, "/?name=a.txt&" + qs, b"x")[0] == 400, qs
    st, r = _post(small, "/?name=a.txt&listed=1&ttl=forever", b"x")
    assert st == 200 and r["listed"] and r["expires_at"] is None and r["expires_in"] is None
    assert r["persistence"]["retention"] == "forever" and r["writable"]
    st, d = _post(small, "/?dir=1&name=for-ever&listed=1&ttl=forever")
    assert st == 200 and d["expires_at"] is None and d["max_age"] is None
    assert json.loads(small.put("/d/for-ever/n.txt", b"hi", AGENT)[2])
    assert json.loads(small.get("/d/for-ever?json=1", AGENT)[2])["expires_at"] is None      # a change keeps it
    st, n = _post(small, "/?name=b.txt&share=named-one&listed=1&ttl=forever", b"x")
    assert st == 200 and n["listed"] and n["expires_at"] is None


def test_never_private_and_forever(small):
    r = _post(small, "/?name=a.txt", b"x")[1]
    assert small.put(f"/{r['id']}?ttl=forever&listed=1", b"", AGENT)[0] == 400
    st, d = _post(small, "/?dir=1&listed=true&ttl=forever")
    assert st == 200 and d["listed"] and d["expires_at"] is None
    assert _post(small, "/?dir=1&ttl=forever")[0] == 400


def test_back_to_private_ends_it(small):
    for make, path in (("/?name=a.txt", "/%s"), ("/?dir=1", "/d/%s")):
        r = _post(small, make + "&listed=1&ttl=forever", b"x" if "name" in make else b"")[1]
        st, r2 = _post(small, path % r["id"] + "?listed=0")
        assert st == 200 and r2["expires_at"] and r2["persistence"]["expires_at"]
        assert _post(small, path % r["id"] + "?ttl=forever")[0] == 400
        assert _post(small, path % r["id"] + "?listed=1&ttl=forever")[1]["expires_at"] is None
    f = _post(small, "/?name=a.txt&listed=1&ttl=forever", b"x")[1]
    assert _post(small, f"/{f['id']}?once=1")[0] == 400


def test_ring_drops_the_oldest_and_spares_the_rest(small):
    plain = _post(small, "/?name=plain.txt", b"p" * 1000)[1]
    a, b, c = (_post(small, f"/?name={n}&listed=1&ttl=forever", b"x" * 1000)[1] for n in ("a.txt", "b.mp4", "c.txt"))
    assert _gone(small, a) and not _gone(small, b) and not _gone(small, c)
    for _ in range(3):                                   # a full throwaway pool never takes a public one
        _post(small, "/?name=more.txt", b"m" * 1000)
    assert _gone(small, plain) and not _gone(small, b) and not _gone(small, c)


def test_too_big_for_the_ring_spares_the_others(small):
    a = _post(small, "/?name=a.txt&listed=1&ttl=forever", b"x" * 1000)[1]
    _post(small, "/?name=big.txt&listed=1&ttl=forever", b"x" * 2600)
    assert not _gone(small, a)


def test_admin_unlist_ends_it(tmp_path):
    s = Server(tmp_path, env_extra={"THROWAWAY_ADMIN_TOKEN": "adm"})
    try:
        for make, kind, path in (("/?name=a.txt", "file", "/%s?json=1"), ("/?dir=1", "dir", "/d/%s?json=1")):
            r = _post(s, make + "&listed=1&ttl=forever", b"x" if kind == "file" else b"")[1]
            st, _, _b = s.post("/admin/action", json.dumps({"action": "unlist", "kind": kind, "id": r["id"]}).encode(),
                               {**AGENT, "Content-Type": "application/json", "Authorization": "Bearer adm"})
            assert st == 200
            assert _post(s, path[:-7] % r["id"] + "?listed=0")[1]["expires_at"], kind
    finally:
        s.stop()


def test_bundles_take_a_time(small):
    body, ct = multipart([("a.txt", b"1", "text/plain"), ("b.txt", b"2", "text/plain")])
    h = {**AGENT, "Content-Type": ct}
    assert _post(small, "/?ttl=30m", body, h)[1]["expires_in"] == 1800
    assert _post(small, "/?listed=1&ttl=forever", body, h)[1]["expires_at"] is None


def test_switched_off(tmp_path):
    s = Server(tmp_path, env_extra={"THROWAWAY_PUBLIC_POOL_BYTES": "0"})
    try:
        assert _post(s, "/?name=a.txt&listed=1&ttl=forever", b"x")[0] == 400
    finally:
        s.stop()
