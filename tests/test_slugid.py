"""slugid + slug-URL behavior (1.67.0): slug-slug-slug statt hex.

Unit-Level für throway/slugid.py (reine Mechanik) + HTTP-Behavior für
alle 5 umgestellten Objektarten (File, Bundle, unbenannter Dir,
unbenannte Gallery, Pic) + die zwei Regressions Fallen: name-first
(create-or-get für slug-förmige Namen) und legacy hex-Akzeptanz.
"""
import json
import re

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}

SLUG = re.compile(r"^[a-z]{3,7}(?:-[a-z]{3,7}){2}$")
HEX16 = re.compile(r"^[0-9a-f]{16}$")


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "slug")
    yield s
    s.stop()


# --- unit: slugid-Mechanik ---------------------------------------------------

def test_wordlist_invariants():
    from throway import slugid
    ws = slugid._words()
    assert len(ws) >= 1000
    assert len(set(ws)) == len(ws)
    assert all(re.fullmatch(r"[a-z]{3,7}", w) for w in ws)


def test_new_id_format_and_uniqueness():
    from throway import slugid
    ids = [slugid.new_id() for _ in range(300)]
    assert all(SLUG.fullmatch(i) for i in ids)
    assert all(i == i.lower() for i in ids)
    assert len(set(ids)) == 300


def test_new_id_no_repeated_words_within_id():
    from throway import slugid
    for _ in range(50):
        w = slugid.new_id().split("-")
        assert len(set(w)) == 3, "sample ohne Zurücklegen — kein wort-wort-wort"


def test_new_id_retries_on_collision():
    from throway import slugid
    calls = {"n": 0}

    def busy(sid):
        calls["n"] += 1
        return calls["n"] <= 50        # die ersten 50 Kandidaten "belegt"

    sid = slugid.new_id(exists=busy)
    assert SLUG.fullmatch(sid)
    assert calls["n"] == 51            # 50 Kollisionen, der 51. war frei


def test_new_id_fallback_hex_never_fails():
    from throway import slugid
    sid = slugid.new_id(exists=lambda _s: True)   # alles belegt
    assert HEX16.fullmatch(sid), "MAX_TRIES erschöpft -> legacy hex, nie Exception"


def test_is_slug_patterns():
    from throway import slugid
    assert slugid.is_slug("swift-river-otter")
    assert slugid.is_slug("abc-def-ghi")
    assert not slugid.is_slug("api")
    assert not slugid.is_slug("swift-river")
    assert not slugid.is_slug("word-word-wordx9")       # 8-zeichen-wort
    assert not slugid.is_slug("Word-river-otter")
    assert not slugid.is_slug("r1ver-river-otter")
    assert not slugid.is_slug("")


def test_is_opaque_id_legacy_hex_and_slug():
    from throway import slugid
    assert slugid.is_opaque_id("swift-river-otter")     # 1.67.0+
    assert slugid.is_opaque_id("0123456789abcdef")      # legacy
    assert slugid.is_opaque_id("deadbeefdeadbeef")
    assert not slugid.is_opaque_id("api")
    assert not slugid.is_opaque_id("my-gallery")        # user-name
    assert not slugid.is_opaque_id("")
    assert not slugid.is_opaque_id(None)


# --- HTTP behavior: alle 5 Objektarten ---------------------------------------

def test_upload_id_is_slug(srv):
    st, _, body = srv.post("/", data=b"hello", headers=AGENT)
    assert st == 200
    j = json.loads(body)
    assert SLUG.fullmatch(j["id"]), f"upload id ist kein slug: {j['id']}"
    assert j["url"].endswith("/" + j["id"])
    st, _, _ = srv.get("/" + j["id"])
    assert st == 200


def test_bundle_id_is_slug(srv):
    body, ct = multipart([("a.txt", b"A", "text/plain"),
                          ("b.txt", b"B", "text/plain")])
    st, _, raw = srv.post("/", data=body,
                          headers={**AGENT, "Content-Type": ct})
    assert st == 200
    j = json.loads(raw)
    assert SLUG.fullmatch(j["id"])
    st, _, _ = srv.get("/" + j["id"])
    assert st == 200


def test_unnamed_dir_key_is_slug(srv):
    st, _, body = srv.post("/?dir=1", data=b"", headers=AGENT)
    assert st == 200
    j = json.loads(body)
    assert SLUG.fullmatch(j["id"])
    st, _, _ = srv.get("/d/" + j["id"])
    assert st == 200


def test_named_dir_slug_shape_keeps_create_or_get(srv):
    """Name-first (1.67.0): ein *benannter* Dir mit slug-förmigem Name
    bekommt die Namens-Semantik vom Aufrufer (generated=False), nicht vom
    Muster geraten — meta[name], create-or-get, Flags nur beim ersten Create — zweiter Create liefert denselben
    Dir (create-or-get: der Part aus dem ersten Create ist noch da)."""
    body, ct = multipart([("keep-me.txt", b"X", "text/plain")])
    st1, _, b1 = srv.post("/d/swift-river-otter?create=1", data=body,
                          headers={**AGENT, "Content-Type": ct})
    assert st1 == 200
    j1 = json.loads(b1)
    assert j1["id"] == "swift-river-otter"
    assert j1.get("name") == "swift-river-otter", \
        "benannter Dir: meta[name] (Listing-Titel), nicht als id getaggt"
    assert any(f["name"] == "keep-me.txt" for f in j1.get("files", []))
    # Flags wirken nur bei der ERSTEN Erzeugung (create-or-get): listed=1
    # beim zweiten Create darf den Dir nicht listbar machen — sonst haette
    # die ID-Semantik den Dir neu erzeugt
    st2, _, b2 = srv.post("/d/swift-river-otter?create=1&listed=1", data=b"",
                          headers=AGENT)
    assert st2 == 200
    j2 = json.loads(b2)
    assert j2["id"] == j1["id"]
    assert any(f["name"] == "keep-me.txt" for f in j2.get("files", [])), \
        "create-or-get: zweiter Create = derselbe Dir, Part erhalten"
    st, _, body = srv.get("/d")
    assert st == 200
    assert "swift-river-otter" not in body.decode(), \
        "create-or-get: Flags des zweiten Create ignoriert (nicht listed)"


def test_gallery_and_pic_ids_are_slugs(srv):
    pytest.importorskip("PIL")
    from test_pics import jpeg
    # kein name= -> display-name-frei -> unbenannte Gallery mit slug-id
    st, _, body = srv.post("/pics?create=1", data=b"", headers=AGENT)
    assert st == 200
    j = json.loads(body)
    assert SLUG.fullmatch(j["id"])
    st, _, body = srv.post(f"/pics/g/{j['id']}?name=p.jpg",
                           data=jpeg(60, 40),
                           headers={"Content-Type": "application/octet-stream"})
    assert st == 200, body
    up = json.loads(body)
    assert SLUG.fullmatch(up["id"]), f"pic-id ist kein slug: {up['id']}"
    # pic abrufbar unter der slug-pid (ID-Muster-Gate akzeptiert slugs)
    st, _, _ = srv.get("/pics/i/" + up["id"])
    assert st == 200


def test_legacy_hex_pid_still_served(srv):
    """_ID-Muster akzeptiert legacy hex-16 weiter (Bestandsobjekte bis 14d)."""
    from throway.pics import _ID
    assert _ID.match("0123456789abcdef")
    assert _ID.match("deadbeef")
    assert not _ID.match("../../etc/passwd")
    assert not _ID.match("totally-unformatted")
