"""1.62.0 Agent-Haerte — ETag / If-Match / 304 / 412.

Vorher: PUT/PATCH = last write wins — zwei Agents (oder Agent + Mensch im
Editor) ueberschrieben sich still. Jetzt: jede Datei traegt einen starken
ETag (sha256), PUT/PATCH mit If-Match prueft ihn (412 precondition_failed
+ current_etag statt stillem Überschreiben), If-None-Match -> 304.
Ohne If-Match bleibt das alte Verhalten (kompatibel).

Die Tabellen sind der Vertrag; der Code ist nur die Engine.
"""
import json

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}
FETCH = {"User-Agent": "Mozilla/5.0 Chrome/131", "Accept": "*/*"}
NAV = {"User-Agent": "Mozilla/5.0 Chrome/131",
       "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}


def hdr(h, name):
    for k, v in h.items():
        if k.lower() == name.lower():
            return v
    return None


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "main")
    yield s
    s.stop()


@pytest.fixture
def files(srv):
    """Eine Einzeldatei und eine Dir-Datei, beide 'v1\\n'."""
    st, _, raw = srv.post("/?name=single.txt", data=b"v1\n", headers={"Content-Type": "text/plain"})
    single = json.loads(raw)["id"]
    srv.post("/?dir=1&name=conc-dir-1")
    body, ctype = multipart([("d.txt", b"v1\n", "text/plain")])
    assert srv.post("/d/conc-dir-1", data=body, headers={"Content-Type": ctype})[0] == 200
    return srv, single


# (Label, Pfad-Lieferant) — beide Formen muessen identisch funktionieren
TARGETS = [
    ("single", lambda fid: f"/{fid}"),
    ("dir-file", lambda fid: "/d/conc-dir-1/d.txt"),
]


def _get_etag(srv, path):
    st, h, _ = srv.get(path, headers=AGENT)
    assert st == 200, path
    e = hdr(h, "ETag")
    assert e and e.startswith('"') and len(e) == 22, e
    return e


@pytest.mark.parametrize("label,path", TARGETS, ids=[t[0] for t in TARGETS])
def test_etag_on_get_head_and_304(files, label, path):
    srv, fid = files
    p = path(fid)
    e1 = _get_etag(srv, p)
    st, h, body = srv.get(p, headers={**AGENT, "If-None-Match": e1})
    assert st == 304 and body == b"" and hdr(h, "ETag") == e1, label
    st, h, body = srv.get(p, headers={**AGENT, "If-None-Match": '"nope"'})
    assert st == 200 and body == b"v1\n", label
    st, h, _ = srv.request("HEAD", p, headers=AGENT)
    assert st == 200 and hdr(h, "ETag") == e1, label


@pytest.mark.parametrize("label,path", TARGETS, ids=[t[0] for t in TARGETS])
@pytest.mark.parametrize("method", ["put", "patch"])
def test_if_match_blocks_stale_writes_and_allows_fresh(files, label, path, method):
    srv, fid = files
    p = path(fid)
    stale = _get_etag(srv, p)                       # Agent A liest
    assert getattr(srv, "put")(p, data=b"v2\n", headers=FETCH)[0] == 200   # Agent B schreibt (ohne If-Match: kompatibel)
    fresh = _get_etag(srv, p)
    assert fresh != stale
    # Agent A schreibt mit veraltetem ETag -> 412, kein Überschreiben
    st, _, raw = getattr(srv, method)(p, data=b"A\n", headers={**FETCH, "If-Match": stale})
    assert st == 412, (label, method)
    d = json.loads(raw)
    assert d["code"] == "precondition_failed" and d["current_etag"] == fresh and "If-Match" in d["hint"]
    st, _, got = srv.get(p, headers=AGENT)
    assert got == (b"v2\n" if method == "put" else b"v2\nA\n") is False or got == b"v2\n", "Inhalt darf sich nicht aendern"
    # mit frischem ETag: geht, Antwort traegt den neuen ETag
    st, h, _ = getattr(srv, method)(p, data=b"A\n", headers={**FETCH, "If-Match": fresh})
    assert st == 200 and hdr(h, "ETag") and hdr(h, "ETag") != fresh, (label, method)
    assert _get_etag(srv, p) == hdr(h, "ETag")
    # If-Match: * = "existiert" -> geht
    st, _, _ = getattr(srv, method)(p, data=b"B\n", headers={**FETCH, "If-Match": "*"})
    assert st == 200, (label, method)
    # schwache Form W/"..." wird akzeptiert
    e = _get_etag(srv, p)
    st, _, _ = getattr(srv, method)(p, data=b"C\n", headers={**FETCH, "If-Match": "W/" + e})
    assert st == 200, (label, method)


def test_editor_page_carries_etag_and_conflict_copy(files):
    srv, fid = files
    for p in (f"/{fid}?edit=1", "/d/conc-dir-1/d.txt?edit=1"):
        st, _, body = srv.get(p, headers=NAV)
        h = body.decode()
        assert st == 200 and '"etag": "' in h and "If-Match" in h and "412" in h and "changed on the server" in h and 'id=conflict' in h, p
    # ohne If-Match bleibt der Editor kompatibel (kein ETag -> kein Header)
    st, _, body = srv.get("/d/conc-dir-1", headers=NAV)
    assert st == 200


def test_412_is_part_of_the_error_contract(srv):
    st, _, raw = srv.get("/help/errors", headers=AGENT)
    assert "precondition_failed" in raw.decode() and "412" in raw.decode()
    st, _, raw = srv.get("/api", headers=AGENT)
    assert "precondition_failed" in json.loads(raw)["errors"]


# --- 1.81.0: If-None-Match beim Anlegen, If-Match beim Loeschen --------------

@pytest.mark.parametrize("label,path_of", TARGETS)
@pytest.mark.parametrize("method", ["PUT", "PATCH"])
def test_if_none_match_star_never_overwrites(files, label, path_of, method):
    srv, fid = files
    path = path_of(fid)
    cur = _get_etag(srv, path)
    st, _, raw = srv.request(method, path, data=b"v2\n", headers={**AGENT, "If-None-Match": "*"})
    d = json.loads(raw)
    assert (st, d["code"], d["current_etag"]) == (412, "precondition_failed", cur)
    assert srv.get(path, headers=AGENT)[2] == b"v1\n"


def test_if_none_match_star_creates_missing_dir_file(files):
    srv, _ = files
    st, _, _ = srv.put("/d/conc-dir-1/new.txt", data=b"n", headers={**AGENT, "If-None-Match": "*"})
    assert st == 201 and srv.get("/d/conc-dir-1/new.txt", headers=AGENT)[2] == b"n"


def test_if_none_match_star_on_existing_binary_is_412(files):
    srv, _ = files
    body, ctype = multipart([("p.png", b"\x89PNG", "image/png")])
    srv.post("/d/conc-dir-1", data=body, headers={"Content-Type": ctype})
    assert srv.put("/d/conc-dir-1/p.png", data=b"x", headers={**AGENT, "If-None-Match": "*"})[0] == 412
    assert srv.put("/d/conc-dir-1/p.png", data=b"x", headers=AGENT)[0] == 400


@pytest.mark.parametrize("label,path_of", TARGETS)
def test_delete_honours_if_match(files, label, path_of):
    srv, fid = files
    path = path_of(fid)
    stale = _get_etag(srv, path)
    assert srv.put(path, data=b"v2\n", headers=AGENT)[0] == 200
    fresh = _get_etag(srv, path)
    st, _, raw = srv.delete(path, headers={**AGENT, "If-Match": stale})
    assert st == 412 and json.loads(raw)["current_etag"] == fresh
    assert srv.get(path, headers=AGENT)[2] == b"v2\n"
    assert srv.delete(path, headers={**AGENT, "If-Match": fresh})[0] == 200
    assert srv.get(path, headers=AGENT)[0] == 404


@pytest.mark.parametrize("label,path_of", TARGETS)
def test_delete_without_if_match_unchanged(files, label, path_of):
    srv, fid = files
    assert srv.delete(path_of(fid), headers=AGENT)[0] == 200


def test_container_delete_with_if_match_is_refused(files):
    srv, _ = files
    body, ctype = multipart([("a.txt", b"a", "text/plain"), ("b.txt", b"b", "text/plain")])
    bundle = json.loads(srv.post("/", data=body, headers={"Content-Type": ctype})[2])["id"]
    for path in ("/d/conc-dir-1", f"/{bundle}"):
        assert srv.delete(path, headers={**AGENT, "If-Match": '"x"'})[0] == 412
        assert srv.get(path, headers=AGENT)[0] == 200
        assert srv.delete(path, headers=AGENT)[0] == 200


def _race(fn, n=16):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(n) as ex:
        res = list(ex.map(fn, range(n)))
    assert len(res) == n
    return res


def test_parallel_creates_have_exactly_one_winner(files):
    srv, _ = files
    for r in range(4):
        path = f"/d/conc-dir-1/race{r}.txt"
        res = _race(lambda i: srv.put(path, data=b"w%d" % i, headers={**AGENT, "If-None-Match": "*"})[0])
        assert sorted(res) == [201] + [412] * 15
        assert srv.get(path, headers=AGENT)[2] == b"w%d" % res.index(201)


def test_delete_never_drops_a_parallel_write(files):
    """Alle halten denselben ETag: genau einer gewinnt, ob PUT oder DELETE."""
    srv, _ = files
    for r in range(4):
        path = f"/d/conc-dir-1/dr{r}.txt"
        srv.put(path, data=b"v1", headers=AGENT)
        h = {**AGENT, "If-Match": _get_etag(srv, path)}
        res = _race(lambda i: srv.delete(path, headers=h)[0] if i % 2 else srv.put(path, data=b"w%d" % i, headers=h)[0])
        assert res.count(200) == 1, res
        assert srv.get(path, headers=AGENT)[0] == (404 if res.index(200) % 2 else 200)


def test_listings_survive_parallel_writers(files):
    """Auflisten, waehrend andere schreiben und loeschen: nie ein Abbruch,
    nie eine interne Zwischendatei (.d.meta.xxxxxxxx.part) in der Antwort."""
    srv, _ = files

    def step(i):
        out = []
        h = {**AGENT, "X-Forwarded-For": f"10.0.0.{i}"}      # Rate-Limit je Client
        for n in range(12):
            if i % 3 == 0:
                out.append(srv.put(f"/d/conc-dir-1/w{i}.txt", data=b"%d" % n, headers=h))
                out.append(srv.delete(f"/d/conc-dir-1/w{i}.txt", headers=h))
            else:
                out.append(srv.get("/d/conc-dir-1" + ("?zip=1" if i % 3 == 1 else ""), headers=h))
        return out
    replies = [r for part in _race(step, 12) for r in part]
    assert {st for st, _, _ in replies} <= {200, 201}
    assert not [1 for _, _, raw in replies if b".part" in raw]


def test_temp_files_of_writers_are_never_units(tmp_path):
    from throway import storage
    for n in (".x.meta.ab12_z9k.part", "keep.part", ".env", "a.txt"):
        (tmp_path / n).write_text("x")
    assert storage.names(str(tmp_path)) == [".env", "a.txt", "keep.part"]
    assert storage.size(str(tmp_path / "weg")) is None and storage.mtime(str(tmp_path / "weg")) is None


def test_parallel_dir_adds_keep_every_file_and_comment(tmp_path):
    """1.87.2: POST /d/<key> loaded the manifest before taking the lock and
    wrote it back stale — parallel adds dropped each other's entries and
    comments, although every request had been answered with success."""
    root = tmp_path / "race"
    srv = Server(root, env_extra={"THROWAWAY_COMMENT_COOLDOWN": "0",
                                  "THROWAWAY_RATE_LIMIT": "100000"})
    try:
        for r in range(6):
            key = f"race-add-{r}"
            assert srv.post(f"/?dir=1&name={key}")[0] == 200

            def act(i):
                if i % 2:
                    return srv.post(f"/d/{key}/comments", headers={"Content-Type": "application/json"},
                                    data=json.dumps({"target": "#a", "text": f"c{i}"}).encode())[0]
                body, ctype = multipart([(f"f{i}.dat", b"x" * 1000, "text/x-race")])
                return srv.post(f"/d/{key}", data=body, headers={"Content-Type": ctype})[0]

            assert _race(act) == [200, 201] * 8
            manifest, = tmp_path.rglob(f"{key}.meta")
            m = json.loads(manifest.read_text())
            assert sorted(m["files"]) == sorted(f"f{i}.dat" for i in range(0, 16, 2))
            assert sorted(c["text"] for c in m["comments"]) == sorted(f"c{i}" for i in range(1, 16, 2))
    finally:
        srv.stop()
