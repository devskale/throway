"""Unit tests for throway/storage — the shared mechanics kit (1.52.0).

The kit is the seam under all three namespaces (files/dirs/pics); these
pin its two contracts: atomic writes (readers never see partial files)
and locked mutations (parallel RMW never loses updates). The behavior
surface stays with the HTTP suite — these are the proof for the race
fixes that a request-level test can't make deterministic.
"""
import json
import os
import threading

from throway import storage


def test_atomic_json_writes_valid_and_leaves_no_part(tmp_path):
    p = str(tmp_path / "m.json")
    storage.atomic_json(p, {"a": 1, "b": ["x"]})
    assert json.load(open(p)) == {"a": 1, "b": ["x"]}
    assert not os.path.exists(p + ".part")


def test_atomic_json_overwrites_in_place(tmp_path):
    p = str(tmp_path / "m.json")
    storage.atomic_json(p, {"v": 1})
    storage.atomic_json(p, {"v": 2})
    assert json.load(open(p)) == {"v": 2}


def test_locked_no_lost_updates(tmp_path):
    """N Threads x M RMW auf geteiltem Zaehler muessen exakt N*M ergeben.
    Ohne Lock verliert dict += Updates (GIL macht read-modify-write nicht
    atomar) — genau die like/comment/gallery-Rennen, die 1.52.0 fixt."""
    N, M = 8, 200
    counter = {"n": 0}

    @storage.locked("t-test")
    def bump():
        counter["n"] += 1

    def worker():
        for _ in range(M):
            bump()

    ts = [threading.Thread(target=worker) for _ in range(N)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert counter["n"] == N * M


def test_locked_rmw_on_file(tmp_path):
    """Die echte Form: load -> mutate -> save unter Lock."""
    p = str(tmp_path / "likes.json")
    storage.atomic_json(p, {"n": 0})

    @storage.locked("t-file")
    def like():
        d = json.load(open(p))
        d["n"] += 1
        storage.atomic_json(p, d)

    ts = [threading.Thread(target=like) for _ in range(6)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert json.load(open(p))["n"] == 6


def test_lock_for_identity_per_namespace():
    a1 = storage.lock_for("t-ns")
    a2 = storage.lock_for("t-ns")
    b = storage.lock_for("t-other")
    assert a1 is a2            # stabile Identitaet (dirs._LOCK verlaesst sich drauf)
    assert a1 is not b         # Namespaces isoliert (Q4)
    a1.acquire()                # benutzbar als Lock
    a1.release()


def test_locks_are_reentrant():
    """@locked-Funktionen schachteln sich (dirs-Mutatoren rufen einander,
    moderate ruft remove_pic-Follow-ups) — RLock, kein Deadlock."""
    got = []

    @storage.locked("t-re")
    def outer():
        got.append("outer")
        inner()

    @storage.locked("t-re")
    def inner():
        got.append("inner")

    outer()
    assert got == ["outer", "inner"]


def test_peek_json_caches_and_invalidates_on_write_and_delete(tmp_path, monkeypatch):
    storage.clear_json_cache()
    p = str(tmp_path / "a.meta")
    storage.atomic_json(p, {"name": "first", "tags": ["t1"]})

    loads = 0
    real_load = json.load

    def counting_load(f, *a, **kw):
        nonlocal loads
        loads += 1
        return real_load(f, *a, **kw)

    monkeypatch.setattr(storage.json, "load", counting_load)

    assert storage.peek_json(p)["name"] == "first"
    assert loads == 1
    # Second peek hits the cache — zero disk parses.
    assert storage.peek_json(p)["name"] == "first"
    assert loads == 1

    # atomic_json invalidates immediately.
    storage.atomic_json(p, {"name": "second", "tags": ["t2"]})
    assert storage.peek_json(p)["name"] == "second"
    assert loads == 2

    # External replacement (different size/mtime/inode) is also detected.
    tmp = str(tmp_path / "ext.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write('{"name": "external-edit"}')
    os.replace(tmp, p)
    assert storage.peek_json(p)["name"] == "external-edit"
    assert loads == 3

    # Deletion returns None and evicts cache entry.
    os.unlink(p)
    assert storage.peek_json(p) is None


def test_read_json_returns_isolated_clone(tmp_path):
    storage.clear_json_cache()
    p = str(tmp_path / "clone.meta")
    storage.atomic_json(p, {"name": "orig", "tags": ["a"], "nested": {"k": 1}})

    d = storage.read_json(p)
    d["name"] = "mutated"
    d["tags"].append("b")
    d["nested"]["k"] = 99

    fresh = storage.peek_json(p)
    assert fresh == {"name": "orig", "tags": ["a"], "nested": {"k": 1}}


def test_peek_json_bounded_lru_and_non_dict(tmp_path, monkeypatch):
    storage.clear_json_cache()
    monkeypatch.setattr(storage, "_JSON_CACHE_MAX", 8)

    # Non-dict and corrupt files return None and never poison the cache.
    arr = tmp_path / "list.meta"
    arr.write_text("[1, 2, 3]")
    bad = tmp_path / "bad.meta"
    bad.write_text("{not-json")
    assert storage.peek_json(str(arr)) is None
    assert storage.peek_json(str(bad)) is None

    paths = []
    for i in range(20):
        fp = str(tmp_path / f"f{i}.meta")
        storage.atomic_json(fp, {"i": i})
        paths.append(fp)
        assert storage.peek_json(fp)["i"] == i

    assert len(storage._JSON_CACHE) <= 8
    # Most recent entries stay resident.
    assert os.path.abspath(paths[-1]) in storage._JSON_CACHE


def test_remove_tree_prunes_cache_and_bumps_gen(tmp_path):
    storage.clear_json_cache()
    sub = tmp_path / "bundle1"
    sub.mkdir()
    mp = str(sub / "bundle1.meta")
    storage.atomic_json(mp, {"bundle": True})
    assert storage.peek_json(mp) == {"bundle": True}

    g0 = storage.gen("files")
    assert storage.remove_tree(str(sub), str(tmp_path)) is True
    assert storage.gen("files") > g0
    assert os.path.abspath(mp) not in storage._JSON_CACHE
    assert storage.peek_json(mp) is None


def test_scan_entries_skips_part_files_and_handles_missing(tmp_path):
    (tmp_path / "keep.txt").write_text("ok")
    (tmp_path / ".keep.txt.ab12_z9k.part").write_text("tmp")
    got = sorted(e.name for e in storage.scan_entries(str(tmp_path)))
    assert got == ["keep.txt"]
    assert list(storage.scan_entries(str(tmp_path / "does-not-exist"))) == []
