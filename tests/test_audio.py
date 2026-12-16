"""Audio — audiobooks (1.75.0, throway/media.py kind "audio") — behavior tests.

Contract under test:
- audio/* single files may be up to the audio cap (64 MB by default,
  shrunk via env here); everything else keeps the ordinary cap.
- audio has its own round-robin ring: it never evicts videos and is
  never evicted by them; retained audio is never evicted.
- a body above the ordinary cap needs a concurrency slot: none free ->
  429 rate_limited + Retry-After; small bodies never need one.
- multipart bodies are gated BEFORE they are read (over the largest cap
  + envelope -> 413 without waiting for the body) — and that gate
  answers EXACTLY once (Retro 1.75.0: a second, phantom 400 followed
  because _err() returns True, not None).
- .m4b is audio/mp4 even when a browser labels it application/octet-stream.
- bundle parts keep the ordinary cap (hint: upload chapters one at a
  time) and are not ring members.

HTTP-level against the real store.py (conftest.Server). Caps/pools are
env config; the cap table is data.
"""
import json
import socket
import threading
import time

import pytest

from conftest import Server, multipart

ENV = {
    "THROWAWAY_MAX_FILE_BYTES": "2000",            # ordinary cap
    "THROWAWAY_AUDIO_MAX_FILE_BYTES": "6000",      # audiobook cap
    "THROWAWAY_VIDEO_POOL_BYTES": "3000",
    "THROWAWAY_AUDIO_POOL_BYTES": "12000",         # room for the cap-table files
    "THROWAWAY_POOL_BYTES": "50000",               # throwaway pool: never the limit here
    "THROWAWAY_RETAIN_TOKEN": "audtok",
}
BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15"}


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "audio", env_extra=ENV)
    yield s
    s.stop()


@pytest.fixture
def one_slot(tmp_path):
    s = Server(tmp_path / "slot", env_extra={**ENV, "THROWAWAY_BIG_UPLOAD_SLOTS": "1"})
    yield s
    s.stop()


@pytest.fixture
def tiny_ring(tmp_path):
    s = Server(tmp_path / "tiny", env_extra={**ENV, "THROWAWAY_AUDIO_POOL_BYTES": "1500"})
    yield s
    s.stop()


@pytest.fixture
def defaults(tmp_path):
    """No env: the shipped numbers (64 MB cap) for the homepage/JS contract."""
    s = Server(tmp_path / "defaults")
    yield s
    s.stop()


def _au(n):
    return (b"AUDI" * (n // 4 + 1))[:n]


def _post(s, name, n, headers=None):
    return s.jpost(f"/?name={name}", data=_au(n), headers=headers)


def _get(s, path, headers=None):
    st, hd, raw = s.get(path, headers=headers)
    return st, {k.lower(): v for k, v in hd.items()}, raw


def _status(s, fid):
    return s.get(f"/{fid}")[0]


def _raw_post(port, head, first=b"", hold=0.0, held=None, tail=b""):
    """One raw HTTP POST; sends `head` + `first`, optionally waits `hold`
    seconds (setting `held`), then sends `tail`; returns every byte the
    server sent until EOF/timeout."""
    sk = socket.create_connection(("127.0.0.1", port), timeout=15)
    sk.sendall(head.encode() + first)
    if held is not None:
        held.set()
    if hold:
        time.sleep(hold)
    if tail:
        sk.sendall(tail)
    sk.settimeout(5)
    buf = b""
    try:
        while True:
            d = sk.recv(65536)
            if not d:
                break
            buf += d
    except socket.timeout:
        pass
    sk.close()
    return buf


# --- an audiobook chapter is an ordinary file with its own cap ---------------

def test_audio_opens_inline_plays_and_deletes(srv):
    st, body = _post(srv, "kapitel-1.mp3", 5000)
    assert st == 200, body
    assert body["content_type"] == "audio/mpeg" and body["editable"] is False
    fid = body["id"]
    st, hd, raw = _get(srv, f"/{fid}", headers=BROWSER)
    assert st == 200 and len(raw) == 5000
    assert hd["content-type"] == "audio/mpeg"
    assert hd["content-disposition"] == 'inline; filename="kapitel-1.mp3"'
    assert hd["accept-ranges"] == "bytes"
    st, hd, raw = _get(srv, f"/{fid}", headers={**BROWSER, "Range": "bytes=1000-1999"})
    assert st == 206 and len(raw) == 1000 and hd["content-range"] == "bytes 1000-1999/5000"
    st, hd, _ = _get(srv, f"/{fid}?download=1", headers=BROWSER)
    assert hd["content-disposition"].startswith("attachment; filename=")
    assert srv.delete(f"/{fid}")[0] == 200 and _status(srv, fid) == 404


# (label, name, bytes, expected status) — the cap is per TYPE
CAP_CASES = [
    ("audio at the cap", "a.mp3", 6000, 200),
    ("audio one over", "a.mp3", 6001, 413),
    ("video keeps the ordinary cap", "v.mp4", 2000, 200),
    ("video one over", "v.mp4", 2001, 413),
    ("text keeps it", "t.txt", 2001, 413),
    ("octet-stream keeps it", "x.bin", 2001, 413),
    ("m4a is audio", "b.m4a", 4000, 200),
    ("ogg is audio", "c.ogg", 4000, 200),
    ("wav is audio", "d.wav", 4000, 200),
]


@pytest.mark.parametrize("label,name,n,want", CAP_CASES, ids=[c[0] for c in CAP_CASES])
def test_cap_is_per_type(srv, label, name, n, want):
    st, body = _post(srv, name, n)
    assert st == want, (label, body)
    if want == 413:
        assert body["code"] == "too_large"


def test_m4b_is_audio_even_when_the_browser_says_octet_stream(srv):
    st, body = _post(srv, "buch.m4b", 3000)                      # raw: type from the name
    assert st == 200 and body["content_type"] == "audio/mp4", body
    data, ctype = multipart([("buch.m4b", _au(3000), "application/octet-stream")])
    st, body = srv.jpost("/", data=data, headers={"Content-Type": ctype})   # multipart: label corrected
    assert st == 200 and body["content_type"] == "audio/mp4", body
    st, hd, _ = _get(srv, f"/{body['id']}", headers=BROWSER)
    assert hd["content-disposition"] == 'inline; filename="buch.m4b"'
    data, ctype = multipart([("x.bin", b"\x00" * 300, "application/octet-stream")])  # non-media untouched
    st, body = srv.jpost("/", data=data, headers={"Content-Type": ctype})
    assert st == 200 and body["content_type"] == "application/octet-stream"


# --- two rings that never see each other -------------------------------------

def test_audio_ring_round_robin_independent_of_video(srv):
    v1 = _post(srv, "v1.mp4", 1500)[1]["id"]
    a1 = _post(srv, "a1.mp3", 5000)[1]["id"]
    a2 = _post(srv, "a2.mp3", 5000)[1]["id"]                  # audio ring: 10000/12000
    assert [_status(srv, f) for f in (v1, a1, a2)] == [200, 200, 200]
    a3 = _post(srv, "a3.mp3", 5000)[1]["id"]                  # 15000 -> oldest audio goes
    assert [_status(srv, f) for f in (v1, a1, a2, a3)] == [200, 404, 200, 200]
    _post(srv, "v2.mp4", 1500)
    v3 = _post(srv, "v3.mp4", 1500)[1]["id"]                  # video 4500 > 3000 -> v1 goes
    assert [_status(srv, f) for f in (v1, v3, a2, a3)] == [404, 200, 200, 200]


def test_retained_audio_is_never_evicted(srv):
    keep = _post(srv, "keep.mp3", 5000, headers={"Authorization": "Bearer audtok"})[1]["id"]
    live = [_post(srv, f"a{i}.mp3", 5000)[1]["id"] for i in range(1, 5)]
    assert _status(srv, keep) == 200
    assert [_status(srv, f) for f in live] == [404, 404, 404, 200]   # only disposables rotated


def test_audio_larger_than_its_whole_ring_is_rejected(tiny_ring):
    st, body = _post(tiny_ring, "big.mp3", 2000)               # under the cap (6000), over the ring (1500)
    assert st == 413 and body["code"] == "too_large" and "audio ring" in body["error"]


# --- big bodies: a slot, not a risk ------------------------------------------

def test_big_body_without_a_free_slot_is_429_then_200(one_slot):
    held = threading.Event()
    out = []
    head = "POST /?name=slow.mp3 HTTP/1.1\r\nHost: t\r\nContent-Length: 5000\r\nContent-Type: audio/mpeg\r\nConnection: close\r\n\r\n"
    t = threading.Thread(target=lambda: out.append(
        _raw_post(one_slot.port, head, b"a" * 100, 1.5, held, b"a" * 4900)))
    t.start()
    assert held.wait(5)
    time.sleep(0.3)                                             # the server holds the slot by now
    st, body = _post(one_slot, "b.mp3", 5000)
    assert st == 429 and body["code"] == "rate_limited" and body["retry_after"] >= 1, body
    st, small = _post(one_slot, "small.mp3", 100)               # small bodies never need a slot
    assert st == 200 and _status(one_slot, small["id"]) == 200
    t.join(10)
    assert out and out[0].count(b"HTTP/1.1 ") == 1 and b" 200 " in out[0].split(b"\r\n", 1)[0], out
    st, body = _post(one_slot, "b.mp3", 5000)                   # slot free again
    assert st == 200, body


def test_multipart_body_is_gated_before_it_is_read(srv):
    """Content-Length over the largest cap + envelope: the server answers
    at once although only the first bytes of the body ever arrive — and
    it answers ONCE (Retro 1.75.0: _err returns True, the caller took it
    for a payload and answered a second time)."""
    limit = 6000 + 1024 * 1024
    head = (f"POST / HTTP/1.1\r\nHost: t\r\nContent-Type: multipart/form-data; boundary=x\r\n"
            f"Content-Length: {limit + 1}\r\nConnection: close\r\n\r\n")
    buf = _raw_post(srv.port, head, first=b"--x\r\n")
    assert buf.count(b"HTTP/1.1 ") == 1, buf[:200]
    head_, _, body = buf.partition(b"\r\n\r\n")
    assert b" 413 " in head_.split(b"\r\n")[0]
    assert json.loads(body)["code"] == "too_large"


# --- bundles keep the ordinary cap per part ----------------------------------

def test_bundle_audio_part_keeps_the_ordinary_cap_with_a_hint(srv):
    data, ctype = multipart([("a.mp3", _au(3000), "audio/mpeg"), ("b.txt", b"b" * 100, "text/plain")])
    st, body = srv.jpost("/", data=data, headers={"Content-Type": ctype})
    assert st == 413 and body["code"] == "too_large"
    assert "one file at a time" in body["hint"]
    data, ctype = multipart([("a.mp3", _au(1000), "audio/mpeg"), ("b.txt", b"b" * 100, "text/plain")])
    st, ok = srv.jpost("/", data=data, headers={"Content-Type": ctype})
    assert st == 200 and ok["bundle"] is True
    st, hd, _ = _get(srv, f"/{ok['id']}/a.mp3", headers=BROWSER)
    assert hd["content-disposition"] == 'inline; filename="a.mp3"'   # plays, but …
    ids = [_post(srv, n, sz)[1]["id"] for n, sz in (("a1.mp3", 5000), ("a2.mp3", 5000), ("a3.mp3", 2000))]
    assert [_status(srv, f) for f in ids] == [200, 200, 200]         # … it occupies no ring slot (12000/12000)


# --- contract surfaces -------------------------------------------------------

def test_api_help_and_homepage_carry_audio(srv):
    st, _, raw = srv.get("/api")
    spec = json.loads(raw)
    assert st == 200
    assert spec["audio_pool_bytes"] == 12000 and spec["audio_max_file_bytes"] == 6000
    assert spec["video_pool_bytes"] == 3000 and spec["max_file_bytes"] == 2000
    _, _, raw = srv.get("/help")
    topics = [t["id"] for t in json.loads(raw)["help"]]
    assert "audio" in topics and "videos" in topics
    st, _, body = srv.get("/help/audio")
    assert st == 200 and "AUDIOBOOKS" in body.decode() and "11.7 kB" in body.decode()   # live ring size
    st, _, body = srv.get("/help/limits")
    assert st == 200 and "- Audio:" in body.decode()


def test_homepage_names_the_audio_cap_with_shipped_numbers(defaults):
    st, _, raw = defaults.get("/", headers=BROWSER)
    assert st == 200
    h = raw.decode()
    assert "data-max-audio-mb=64" in h and "audio up to 64 MB" in h and "5 MB per file" in h


def test_homepage_counts_audio_in_its_own_ring(srv):
    _post(srv, "a1.mp3", 5000)
    _post(srv, "a2.mp3", 5000)
    _post(srv, "v1.mp4", 1500)
    st, _, raw = srv.get("/", headers=BROWSER)
    h = raw.decode()
    assert st == 200
    assert "2 audio · ring 10 kB / 12 kB" in h and "audio ring: 10 kB of 12 kB" in h
    assert "1 video · ring 1 kB / 3 kB" in h                            # video line format unchanged (1.73.0)


# --- the ETag cache (in-process: the pure function) --------------------------

def test_etag_cache_reuses_the_hash_and_sees_rewrites(tmp_path):
    import hashlib
    import os
    import store
    fp = tmp_path / "f.bin"
    fp.write_bytes(b"x" * 100_000)
    first = store._etag_of(str(fp))
    assert store._etag_of(str(fp)) == first                     # served from the cache
    assert str(fp) in store._ETAG_CACHE
    assert first == '"' + hashlib.sha256(b"x" * 100_000).hexdigest()[:20] + '"'
    later = time.time() + 5
    fp.write_bytes(b"y" * 100_000)                               # same size, new content
    os.utime(str(fp), (later, later))                            # mtime_ns is the cache key — make it move
    assert store._etag_of(str(fp)) != first                      # invalidated, recomputed
