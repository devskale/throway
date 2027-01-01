"""throway.clean: the deliberate restart that empties the throwaway store."""
import os

import pytest

from conftest import Server, multipart
from throway import clean

AGENT = {"User-Agent": "curl/8.0"}
RETAIN = {**AGENT, "Authorization": "Bearer cleantok"}


def _tree(root):
    return sorted(os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs)


@pytest.fixture
def store(tmp_path):
    s = Server(str(tmp_path / "a"), env_extra={"THROWAWAY_RETAIN_TOKEN": "cleantok"})
    body, ct = multipart([("x.txt", b"1", "text/plain"), ("y.txt", b"2", "text/plain")])
    ids = {}
    for who, h in (("gone", AGENT), ("kept", RETAIN)):
        form = {"data": body, "headers": {**h, "Content-Type": ct}}
        ids[who] = ["/" + s.jpost("/?name=a.txt", data=b"a", headers=h)[1]["id"], "/" + s.jpost("/", **form)[1]["id"]]
        assert s.jpost(f"/?dir=1&name={who}-dir", **form)[0] == 200
        ids[who].append(f"/d/{who}-dir")
    ids["kept"].append("/pics/g/" + s.jpost("/pics?create=1&name=keep-gal", data=b"", headers=AGENT)[1]["id"])
    s.put(ids["gone"][0], data=b"edited", headers=AGENT)          # leaves a .history next to the file
    s.stop()
    for name, text in ((".users-auth.json", "{}"), ("stray", "no manifest"), ("broken", "x"), ("broken.meta", "{oops")):
        with open(os.path.join(s.root, name), "w") as f:
            f.write(text)
    os.symlink(tmp_path, os.path.join(s.root, "link"))
    return s.root, ids


def _run(calls):
    return lambda cmd, check: calls.append(cmd[1])


def test_shows_only_and_a_wrong_answer_changes_nothing(store, capsys):
    root, _ = store
    before, calls = _tree(root), []
    assert clean.main([root], run=_run(calls)) == 0
    out = capsys.readouterr().out
    assert "to delete: 3 (1 files, 1 bundles, 1 dirs)" in out and "kept: 3 retained" in out
    assert all(f"no readable manifest: {n}" in out for n in ("stray", "broken", "link"))
    for answer in ("", "y", "yes", "4"):
        assert clean.main([root, "--empty"], ask=lambda _: answer, run=_run(calls)) == 1
    assert _tree(root) == before and calls == []


def test_empties_only_disposable_objects(store, tmp_path):
    root, ids = store
    calls = []
    assert clean.main([root, "--empty"], ask=lambda _: "3", run=_run(calls)) == 0
    assert calls == ["stop", "start"]
    assert not [p for p in _tree(root) if os.path.basename(ids["gone"][0]) in p]
    for name in (".users-auth.json", "stray", "broken", "broken.meta", "link", "pics", "d"):
        assert os.path.lexists(os.path.join(root, name)), name
    b = Server(str(tmp_path / "b"), env_extra={"THROWAWAY_ROOT": root})
    try:
        assert [b.get(p, headers=AGENT)[0] for p in ids["gone"]] == [404] * 3
        assert [b.get(p, headers=AGENT)[0] for p in ids["kept"]] == [200] * 4
    finally:
        b.stop()


def test_retained_meanwhile_stays_and_the_service_always_starts(store, monkeypatch):
    root, ids = store
    chosen = clean.plan(root)[0]
    mp = os.path.join(root, os.path.basename(ids["gone"][0]) + ".meta")
    clean._storage.atomic_json(mp, {"retain": True})
    assert clean.empty(root, chosen) == 2 and os.path.exists(mp)
    clean._storage.atomic_json(mp, {"name": "a.txt"})
    calls = []
    monkeypatch.setattr(clean, "empty", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        clean.main([root, "--empty"], ask=lambda _: "1", run=_run(calls))
    assert calls == ["stop", "start"]
