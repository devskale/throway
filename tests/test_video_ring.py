"""Video ring buffer (1.73.0, throway/video.py) — behavior tests.

Contract under test: video/* SINGLE files have their own byte budget and
are evicted round robin (oldest upload first, reads never refresh);
retained videos are never evicted; the throwaway pool neither counts
nor evicts them; bundle/dir parts stay in the throwaway pool.

Behavior-level through HTTP against the real store.py (conftest.Server),
both pools shrunk via env so every case fits in a few kilobytes. The
cases and their expected ring states are data (see the module constants
and the step tables); the test functions are only the engine.
"""
import json
import os

import pytest

from conftest import Server, multipart

RING = 3000                      # video ring budget (bytes)
POOL = 2500                      # throwaway pool budget (bytes)
RETAIN = {"Authorization": "Bearer ringtok"}


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "ring", env_extra={
        "THROWAWAY_VIDEO_POOL_BYTES": str(RING),
        "THROWAWAY_POOL_BYTES": str(POOL),
        "THROWAWAY_RETAIN_TOKEN": "ringtok",
    })
    yield s
    s.stop()


@pytest.fixture
def tiny_ring(tmp_path):
    """A ring smaller than one clip — the pre-store rejection case."""
    s = Server(tmp_path / "tiny", env_extra={
        "THROWAWAY_VIDEO_POOL_BYTES": "1500",
        "THROWAWAY_POOL_BYTES": str(POOL),
    })
    yield s
    s.stop()


def _clip(n):
    return (b"VIDE" * (n // 4 + 1))[:n]


def _json(s, path, headers=None):
    st, _, raw = s.get(path, headers=headers)
    assert st == 200, raw
    return json.loads(raw)


def _up_video(s, n, name="clip.mp4", headers=None):
    st, body = s.jpost(f"/?name={name}", data=_clip(n), headers=headers)
    assert st == 200, body
    assert body["content_type"] == "video/mp4"
    return body["id"]


def _up_text(s, n, name="note.txt"):
    st, body = s.jpost(f"/?name={name}", data=b"t" * n)
    assert st == 200, body
    return body["id"]


def _status(s, fid):
    st, _, _ = s.get(f"/{fid}")
    return st


# --- contract surfaces -------------------------------------------------------

def test_api_help_and_homepage_carry_the_ring(srv):
    spec = _json(srv, "/api")
    assert spec["video_pool_bytes"] == RING
    assert spec["pool_bytes"] == POOL                     # untouched
    topics = [t["id"] for t in _json(srv, "/help")["help"]]
    assert "videos" in topics
    st, _, body = srv.get("/help/videos")
    assert st == 200
    text = body.decode()
    assert "ROUND ROBIN" in text and "2.9 kB" in text     # live value (human(3000)), not prose
    st, _, body = srv.get("/help/limits")
    assert st == 200 and "- Video pool:" in body.decode()
    st, _, body = srv.get("/", headers={"User-Agent": "Mozilla/5.0"})
    assert st == 200 and "video ring" not in body.decode()   # 1.84.0: an empty ring is not news


def test_video_is_an_ordinary_file_with_a_delete_path(srv):
    """Create path AND delete path, live (CODING_RULES: kein Create ohne Delete)."""
    st, body = srv.jpost("/?name=clip.mp4", data=_clip(1000))
    assert st == 200
    assert body["editable"] is False and body["writable"] is True
    fid = body["id"]
    st, hd, raw = srv.get(f"/{fid}")
    assert st == 200 and len(raw) == 1000
    assert hd["Content-Type"] == "video/mp4"
    assert hd["Content-Disposition"].startswith('inline; filename="clip.mp4"')   # 1.74.0: spielt online
    assert srv.delete(f"/{fid}")[0] == 200
    assert _status(srv, fid) == 404


# --- isolation: two pools that never see each other ---------------------------

def test_ring_is_isolated_from_the_throwaway_pool(srv):
    """Video bytes never count against the throwaway pool: a clip larger
    than the remaining pool must not push out a text file, and a
    throwaway eviction must never touch a clip."""
    text = _up_text(srv, 2000)
    vid = _up_video(srv, 1500)                   # 2000 + 1500 > POOL
    assert _status(srv, text) == 200
    assert _status(srv, vid) == 200
    _up_text(srv, 600, name="two.txt")           # throwaway 2600 > POOL -> oldest text goes
    assert _status(srv, text) == 404
    assert _status(srv, vid) == 200              # the clip is not a throwaway candidate


# --- round robin --------------------------------------------------------------

def test_round_robin_oldest_upload_evicted_first(srv):
    """3 slots of 1000 B: the ring rotates by upload time; reads do not
    refresh a slot."""
    v1 = _up_video(srv, 1000, "v1.mp4")
    v2 = _up_video(srv, 1000, "v2.mp4")
    v3 = _up_video(srv, 1000, "v3.mp4")
    assert [_status(srv, f) for f in (v1, v2, v3)] == [200, 200, 200]   # 3000 <= 3000
    v4 = _up_video(srv, 1000, "v4.mp4")                                   # 4000 -> v1 goes
    assert [_status(srv, f) for f in (v1, v2, v3, v4)] == [404, 200, 200, 200]
    _status(srv, v3); _status(srv, v4)                                    # reads ...
    v5 = _up_video(srv, 1000, "v5.mp4")                                   # ... refresh nothing: v2 goes
    assert [_status(srv, f) for f in (v2, v3, v4, v5)] == [404, 200, 200, 200]


def test_delete_frees_the_slot_at_once(srv):
    v1 = _up_video(srv, 1000, "v1.mp4")
    v2 = _up_video(srv, 1000, "v2.mp4")
    v3 = _up_video(srv, 1000, "v3.mp4")
    assert srv.delete(f"/{v2}")[0] == 200
    v4 = _up_video(srv, 1000, "v4.mp4")          # fits without evicting
    assert [_status(srv, f) for f in (v1, v3, v4)] == [200, 200, 200]


def test_big_clip_takes_several_small_ones(srv):
    """One 2000 B clip needs two 1000 B slots: both oldest go."""
    v1 = _up_video(srv, 1000, "v1.mp4")
    v2 = _up_video(srv, 1000, "v2.mp4")
    v3 = _up_video(srv, 1000, "v3.mp4")
    big = _up_video(srv, 2000, "big.mp4")       # 5000 -> evict v1, v2 -> 3000
    assert [_status(srv, f) for f in (v1, v2, v3, big)] == [404, 404, 200, 200]


# --- retention invariant ------------------------------------------------------

def test_retained_video_survives_every_eviction(srv):
    r = _up_video(srv, 1000, "keep.mp4", headers=RETAIN)
    st, _, raw = srv.get(f"/{r}")
    assert st == 200
    live = []
    for i in range(2, 7):                        # v2..v6 — the ring holds 2 slots beside r
        live.append(_up_video(srv, 1000, f"v{i}.mp4"))
    assert _status(srv, r) == 200
    states = [_status(srv, f) for f in live]
    assert states == [404, 404, 404, 200, 200]   # only the disposables rotated


# --- pre-store rejection ------------------------------------------------------

def test_clip_larger_than_the_whole_ring_is_rejected(tiny_ring):
    st, body = tiny_ring.jpost("/?name=big.mp4", data=_clip(2000))
    assert st == 413
    assert body["code"] == "too_large" and "video ring" in body["error"]
    stored = [f for f in os.listdir(tiny_ring.root) if not f.endswith(".meta")]
    assert stored == []                          # never stored-then-evicted


# --- scope: bundle parts are not ring members ---------------------------------

def test_bundle_video_part_stays_in_the_throwaway_pool(srv):
    body, ctype = multipart([("a.mp4", _clip(1500), "video/mp4"),
                             ("b.txt", b"t" * 1500, "text/plain")])
    st, err = srv.jpost("/", data=body, headers={"Content-Type": ctype})
    assert st == 413 and "pool max" in err["error"]     # 3000 > POOL 2500, ring not consulted
    body, ctype = multipart([("a.mp4", _clip(1000), "video/mp4"),
                             ("b.txt", b"t" * 1000, "text/plain")])
    st, ok = srv.jpost("/", data=body, headers={"Content-Type": ctype})
    assert st == 200 and ok["bundle"] is True
    assert srv.get(f"/{ok['id']}/a.mp4")[0] == 200
    # the bundle's clip did not occupy a ring slot: three clips still fit
    v1, v2, v3 = (_up_video(srv, 1000, f"v{i}.mp4") for i in (1, 2, 3))
    assert [_status(srv, f) for f in (v1, v2, v3)] == [200, 200, 200]
    assert srv.get(f"/{ok['id']}/a.mp4")[0] == 200       # and the throwaway pool kept it


# --- homepage meter -----------------------------------------------------------

def test_homepage_counts_videos_in_their_own_ring(srv):
    v1 = _up_video(srv, 1000, "v1.mp4")
    _up_video(srv, 1000, "v2.mp4")
    _up_text(srv, 500)
    st, _, body = srv.get("/", headers={"User-Agent": "Mozilla/5.0"})
    assert st == 200
    h = body.decode()
    # homepage formats with index._fmt_size (2 kB / 3 kB), the help with video.human (2.9 kB)
    assert "2 videos &#183; 2 kB of 3 kB" in h and "video ring: 2 kB of 3 kB" in h
    assert srv.delete(f"/{v1}")[0] == 200
    st, _, body = srv.get("/", headers={"User-Agent": "Mozilla/5.0"})
    assert "1 video" in body.decode()
