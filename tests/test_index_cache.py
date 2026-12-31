"""Tests for single-pass eviction, throttled sweep, and homepage stats cache (1.87.0)."""
import importlib
import os
import time

import pytest

from throway import storage


def _fresh_store(tmp_path, monkeypatch):
    """Import/reload store.py pointed at tmp_path so in-process tests never
    touch the default ROOT."""
    root = str(tmp_path)
    monkeypatch.setenv("THROWAWAY_ROOT", root)
    import store
    importlib.reload(store)
    store.ROOT = root
    store.dirs.ROOT = root
    storage.clear_json_cache()
    return store


def test_single_pass_evict_spares_retained_media_and_sidecars(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    now = time.time()

    # 20 throwaway single files (1000 B each), oldest first
    ids = []
    for i in range(20):
        fid = f"f{i:02d}"
        fp = os.path.join(store.ROOT, fid)
        storage.atomic_bytes(fp, b"x" * 1000)
        storage.atomic_json(fp + ".meta", {"name": f"{fid}.txt", "ctype": "text/plain",
                                           "expires": now + 3600})
        os.utime(fp, (now - 1000 + i * 10, now - 1000 + i * 10))
        ids.append(fid)

    # Retained file + sidecar (.thumb) that must NEVER be evicted
    ret = os.path.join(store.ROOT, "ret1")
    storage.atomic_bytes(ret, b"r" * 1000)
    storage.atomic_bytes(ret + ".thumb", b"t" * 200)
    storage.atomic_json(ret + ".meta", {"name": "keep.png", "ctype": "image/png", "retain": True})
    os.utime(ret, (now - 9999, now - 9999))
    os.utime(ret + ".thumb", (now - 9999, now - 9999))

    # Media single file (video ring) that must NEVER be evicted by throwaway pool
    vid = os.path.join(store.ROOT, "vid1")
    storage.atomic_bytes(vid, b"v" * 5000)
    storage.atomic_json(vid + ".meta", {"name": "clip.mp4", "ctype": "video/mp4",
                                        "created": now - 9999, "expires": now + 3600})
    os.utime(vid, (now - 9999, now - 9999))

    # One non-retained dir (oldest after ret/vid)
    ddir = os.path.join(store.ROOT, "d", "olddir")
    os.makedirs(ddir)
    storage.atomic_bytes(os.path.join(ddir, "a.txt"), b"d" * 1000)
    storage.atomic_json(os.path.join(ddir, "olddir.meta"), {"name": "olddir", "expires": now + 3600})
    os.utime(ddir, (now - 2000, now - 2000))

    # Target = 5000 B: the 5 newest throwaway files; ret1 is outside the pool (1.87.6).
    # Should evict olddir + f00..f14 in ONE pass, keeping f15..f19, ret1 (+thumb), vid1.
    store.evict(5000)

    assert os.path.isfile(ret)
    assert os.path.isfile(ret + ".thumb")
    assert os.path.isfile(vid)
    assert not os.path.exists(ddir)
    for fid in ids[:15]:
        assert not os.path.exists(os.path.join(store.ROOT, fid)), f"{fid} should be evicted"
    for fid in ids[15:]:
        assert os.path.isfile(os.path.join(store.ROOT, fid)), f"{fid} should survive"
    assert store.total_size() - store.media.total_bytes(store.ROOT) == 6200      # 5 files + ret1 + thumb


def test_maybe_sweep_throttles_while_explicit_sweep_always_runs(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    store.SWEEP_INTERVAL = 60.0
    now = time.time()

    fp = os.path.join(store.ROOT, "exp1")
    storage.atomic_bytes(fp, b"old")
    storage.atomic_json(fp + ".meta", {"name": "old.txt", "ctype": "text/plain",
                                       "expires": now - 10})

    # Pretend a sweep just ran -> maybe_sweep() skips.
    store._LAST_SWEEP = time.monotonic()
    assert store.maybe_sweep() is False
    assert os.path.isfile(fp)

    # Explicit sweep() always runs immediately.
    store.sweep()
    assert not os.path.exists(fp)

    # Stale _LAST_SWEEP -> maybe_sweep() runs and deletes expired file.
    fp2 = os.path.join(store.ROOT, "exp2")
    storage.atomic_bytes(fp2, b"old2")
    storage.atomic_json(fp2 + ".meta", {"name": "old2.txt", "ctype": "text/plain",
                                        "expires": now - 10})
    store._LAST_SWEEP = time.monotonic() - 120.0
    assert store.maybe_sweep() is True
    assert not os.path.exists(fp2)


def test_index_counts_cache_hits_and_invalidates(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    fp = os.path.join(store.ROOT, "a1")
    storage.atomic_bytes(fp, b"hello")
    storage.atomic_json(fp + ".meta", {"name": "a.txt", "ctype": "text/plain",
                                       "expires": time.time() + 3600})

    scans = 0
    real_scan = storage.scan_entries

    def counting_scan(path):
        nonlocal scans
        if os.path.abspath(path) == os.path.abspath(store.ROOT):
            scans += 1
        return real_scan(path)

    monkeypatch.setattr(storage, "scan_entries", counting_scan)

    c1 = store._index_counts()
    c2 = store._index_counts()
    c3 = store._index_counts()
    assert c1[0] == 1 and c1[1] == 5
    assert c1 == c2 == c3
    assert scans == 1

    # Adding a file invalidates immediately (gen + mtime_ns).
    fp2 = os.path.join(store.ROOT, "a2")
    storage.atomic_bytes(fp2, b"world!")
    storage.atomic_json(fp2 + ".meta", {"name": "b.txt", "ctype": "text/plain",
                                        "expires": time.time() + 3600})
    c4 = store._index_counts()
    assert c4[0] == 2 and c4[1] == 11
    assert scans == 2

    # Deleting via _remove invalidates immediately.
    store._remove(fp)
    c5 = store._index_counts()
    assert c5[0] == 1 and c5[1] == 6
    assert scans == 3


def test_homepage_reflects_upload_and_delete_immediately(tmp_path):
    """Behavior test over HTTP: cached homepage counts never go stale after
    upload or delete."""
    from conftest import Server
    srv = Server(str(tmp_path))
    try:
        ua = {"User-Agent": "Mozilla/5.0"}

        st, _, body0 = srv.get("/", headers=ua)
        assert st == 200
        assert b"0 files stored" in body0

        st, j1 = srv.upload_raw(b"hello-cache-check", name="fresh.txt")
        assert st == 200
        fid = j1["id"]

        st, _, body1 = srv.get("/", headers=ua)
        assert st == 200
        assert b"1 file stored" in body1 or b"1 files stored" in body1
        assert b"17 B" in body1

        st, _, _ = srv.delete(f"/{fid}")
        assert st == 200

        st, _, body2 = srv.get("/", headers=ua)
        assert st == 200
        assert b"0 files stored" in body2
    finally:
        srv.stop()


def _internal_files(store, age):
    """Server bookkeeping in ROOT, last written `age` seconds ago."""
    ts = time.time() - age
    paths = [os.path.join(store.ROOT, n) for n in (".users-auth.json", ".auth.json", ".idem.json")]
    for p in paths:
        with open(p, "w", encoding="utf-8") as f:
            f.write("{}" + " " * 998)
        os.utime(p, (ts, ts))
    return paths


def test_sweep_never_deletes_internal_files(tmp_path, monkeypatch):
    """1.87.1: accounts live in ROOT/.users-auth.json — without a manifest they
    counted as a plain upload and were swept 4h after the last write."""
    store = _fresh_store(tmp_path, monkeypatch)
    paths = _internal_files(store, 30 * 86400)
    old = os.path.join(store.ROOT, "legacy")     # upload without manifest: still expires
    storage.atomic_bytes(old, b"x")
    os.utime(old, (1, 1))
    store.sweep()
    assert [os.path.exists(p) for p in paths] == [True] * 3
    assert not os.path.exists(old)


def test_evict_never_deletes_internal_files(tmp_path, monkeypatch):
    """1.87.1: internal files are the oldest entries in ROOT, yet neither
    eviction candidates nor part of the pool or the homepage counters."""
    store = _fresh_store(tmp_path, monkeypatch)
    paths = _internal_files(store, 9999)
    up = os.path.join(store.ROOT, "upload1")
    storage.atomic_bytes(up, b"x" * 1000)
    storage.atomic_json(up + ".meta", {"ctype": "text/plain", "expires": time.time() + 3600})
    assert store.total_size() == 1000
    assert [u[0] for u in store._units()] == [up]
    assert store._index_counts()[:2] == (1, 1000)
    store.evict(1000)
    assert os.path.exists(up)                    # internal bytes push nobody out
    store.evict(0)
    assert not os.path.exists(up)
    assert [os.path.exists(p) for p in paths] == [True] * 3


def test_retained_files_do_not_use_up_the_pool(tmp_path, monkeypatch):
    """1.87.6: retained bytes counted against the pool although they can never
    be evicted — once they filled it, every upload was answered with 200 and
    evicted in the same request."""
    store = _fresh_store(tmp_path, monkeypatch)

    def put(fid, size, **meta):
        fp = os.path.join(store.ROOT, fid)
        storage.atomic_bytes(fp, b"x" * size)
        storage.atomic_json(fp + ".meta", {"ctype": "text/plain", **meta})
        return fp

    ret = put("keep", 5000, retain=True)
    storage.atomic_bytes(ret + ".thumb", b"t" * 500)
    rdir = os.path.join(store.ROOT, "d", "keepdir")
    os.makedirs(rdir)
    storage.atomic_bytes(os.path.join(rdir, "a"), b"d" * 5000)
    storage.atomic_json(os.path.join(rdir, "keepdir.meta"), {"type": "dir", "retain": True})
    old, new = put("old", 600, expires=time.time() + 99), put("new", 600, expires=time.time() + 99)
    os.utime(old, (1, 1))

    store.evict(1200)
    assert os.path.exists(old) and os.path.exists(new)       # exactly full: nothing to do
    store.evict(1000)
    assert not os.path.exists(old) and os.path.exists(new)   # the budget still holds
    assert os.path.exists(ret) and os.path.exists(rdir)


def test_a_view_does_not_invalidate_the_homepage_counts(tmp_path, monkeypatch):
    """1.87.9: the view counter lives in ROOT, so every hit on a public object
    threw the cached counters away. Deletes that bypass _remove() still count."""
    store = _fresh_store(tmp_path, monkeypatch)
    from throway import browse, moderation
    fp = os.path.join(store.ROOT, "a1")
    storage.atomic_bytes(fp, b"hello")
    storage.atomic_json(fp + ".meta", {"ctype": "text/plain", "expires": time.time() + 3600})
    assert store._index_counts()[0] == 1
    monkeypatch.setattr(store, "_root_entries", lambda: pytest.fail("rescanned"))
    assert browse.record_view(store.ROOT, "file", "a1") == 1
    assert store._index_counts()[0] == 1
    monkeypatch.undo()
    store.ROOT = str(tmp_path)
    assert moderation._apply_delete(store.ROOT, "file", "a1")
    assert store._index_counts()[0] == 0
