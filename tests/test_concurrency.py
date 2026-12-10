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
