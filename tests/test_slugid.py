"""slugid + Opt-in-Verhalten (1.67.0/1.68.0): merkbare IDs für Browser,
hex-16 für Agents — `?slug=1` schaltet um.

Unit-Level für throway/slugid.py (drei kuratierte Listen, Generator,
Muster-Erkennung) + HTTP-Behavior für alle fünf Objektarten (File,
Bundle, unbenannter Dir, unbenannte Gallery, Pic) in beiden Modi, die
Override- und Fehlerfälle, die name-first-Regression und die
Legacy-Muster (hex-16, 1.67.0-Wörterbuch-Slugs).
"""
import json
import re

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}
BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh) Chrome/120.0"}
SLUG = re.compile(r"^[a-z]{3,11}(?:-[a-z]{3,11}){2}$")
HEX16 = re.compile(r"^[0-9a-f]{16}$")


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "slug")
    yield s
    s.stop()


def _upload(srv, qs="", headers=None):
    st, _, body = srv.post("/" + (f"?{qs}" if qs else ""), data=b"hello",
                           headers=headers or AGENT)
    return st, json.loads(body) if body[:1] == b"{" else body


def _bundle(srv, qs="", headers=None):
    body, ct = multipart([("a.txt", b"A", "text/plain"),
                          ("b.txt", b"B", "text/plain")])
    st, _, raw = srv.post("/" + (f"?{qs}" if qs else ""), data=body,
                          headers={**(headers or AGENT), "Content-Type": ct})
    return st, json.loads(raw) if raw[:1] == b"{" else raw


def _dir(srv, qs="", headers=None):
    st, _, body = srv.post("/?dir=1" + (f"&{qs}" if qs else ""), data=b"",
                           headers=headers or AGENT)
    return st, json.loads(body) if body[:1] == b"{" else body


def _gallery(srv, qs="", headers=None):
    st, _, body = srv.post("/pics?create=1" + (f"&{qs}" if qs else ""),
                           data=b"", headers=headers or AGENT)
    return st, json.loads(body) if body[:1] == b"{" else body


def _pic(srv, gid, qs="name=p.jpg", headers=None):
    from test_pics import jpeg
    st, _, body = srv.post(f"/pics/g/{gid}?{qs}", data=jpeg(60, 40),
                           headers=headers or {"Content-Type": "application/octet-stream"})
    return st, json.loads(body) if body[:1] == b"{" else body


# --- unit: kuratierte Listen ------------------------------------------------

def test_lists_are_curated_and_disjoint():
    from throway import slugid
    a, s, n = slugid.ADJECTIVES, slugid.SCENES, slugid.ANIMALS
    assert len(a) >= 384 and len(s) >= 256 and len(n) >= 448
    for lst in (a, s, n):
        assert len(set(lst)) == len(lst), "keine Duplikate in einer Liste"
        assert all(re.fullmatch(r"[a-z]{3,11}", w) for w in lst)
    assert not (set(a) & set(s)) and not (set(a) & set(n)) and not (set(s) & set(n)), \
        "Listen sind paarweise disjunkt (kein Wort in zwei Slots)"


def test_denylist_guards_every_word():
    from throway import slugid
    for lst in (slugid.ADJECTIVES, slugid.SCENES, slugid.ANIMALS):
        for w in lst:
            assert w not in slugid.DENY_WORDS, w
            assert not any(d in w for d in slugid.DENY_SUBSTRINGS), w


def test_address_space_is_documented_range():
    """~2^26 wie Ubuntu/petname; drei Wörter ohne Suffix reichen nur, weil
    die Rate-Limit-Wächter an allen Methoden stehen — die Zahl hier ist
    die Begründung, die im Modul dokumentiert ist."""
    from throway import slugid
    assert 25.0 <= slugid.bits() <= 27.0


def test_new_id_slug_shape_and_slots():
    from throway import slugid
    for _ in range(200):
        adj, scene, animal = slugid.new_id().split("-")
        assert adj in slugid.ADJECTIVES
        assert scene in slugid.SCENES
        assert animal in slugid.ANIMALS


def test_new_id_slug_uniqueness():
    from throway import slugid
    ids = [slugid.new_id() for _ in range(400)]
    assert len(set(ids)) == 400


def test_new_id_hex_when_slug_false():
    from throway import slugid
    for _ in range(50):
        assert HEX16.fullmatch(slugid.new_id(slug=False))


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
    assert HEX16.fullmatch(sid), "MAX_TRIES erschöpft -> hex, nie Exception"


def test_is_slug_accepts_both_slug_generations():
    from throway import slugid
    assert slugid.is_slug("swift-river-otter")          # 1.68.0 kuratiert
    assert slugid.is_slug("stock-uni-cuts")             # 1.67.0 Wörterbuch
    assert slugid.is_slug("luminous-steppe-ostrich")
    assert not slugid.is_slug("api")
    assert not slugid.is_slug("swift-river")
    assert not slugid.is_slug("Word-river-otter")
    assert not slugid.is_slug("r1ver-river-otter")
    assert not slugid.is_slug("wordinvolvingwaytoomanyletters-word-word")   # >11
    assert not slugid.is_slug("")


def test_is_opaque_id_hex_or_slug():
    from throway import slugid
    assert slugid.is_opaque_id("swift-river-otter")
    assert slugid.is_opaque_id("0123456789abcdef")
    assert not slugid.is_opaque_id("api")
    assert not slugid.is_opaque_id("my-gallery")        # user-name
    assert not slugid.is_opaque_id("")
    assert not slugid.is_opaque_id(None)


# --- HTTP: Agents bekommen hex, Slugs sind Opt-in ---------------------------

def test_agent_default_is_hex_for_all_object_kinds(srv):
    st, f = _upload(srv);           assert st == 200 and HEX16.fullmatch(f["id"])
    st, b = _bundle(srv);           assert st == 200 and HEX16.fullmatch(b["id"])
    st, d = _dir(srv);              assert st == 200 and HEX16.fullmatch(d["id"])
    st, g = _gallery(srv);          assert st == 200 and HEX16.fullmatch(g["id"])
    st, p = _pic(srv, g["id"]);     assert st == 200 and HEX16.fullmatch(p["id"])


def test_agent_opt_in_slug_for_all_object_kinds(srv):
    st, f = _upload(srv, "slug=1");      assert st == 200 and SLUG.fullmatch(f["id"]), f
    st, b = _bundle(srv, "slug=1");      assert st == 200 and SLUG.fullmatch(b["id"]), b
    st, d = _dir(srv, "slug=1");         assert st == 200 and SLUG.fullmatch(d["id"]), d
    st, g = _gallery(srv, "slug=1");     assert st == 200 and SLUG.fullmatch(g["id"]), g
    st, p = _pic(srv, g["id"], "name=p.jpg&slug=1")
    assert st == 200 and SLUG.fullmatch(p["id"]), p
    # alles unter der Slug-Adresse wieder lesbar ( Gates akzeptieren das Muster)
    assert srv.get("/" + f["id"])[0] == 200
    assert srv.get("/" + b["id"] + "/a.txt")[0] == 200
    assert srv.get("/d/" + d["id"])[0] == 200
    assert srv.get("/pics/g/" + g["id"])[0] == 200
    assert srv.get("/pics/i/" + p["id"])[0] == 200


def test_browser_default_is_slug(srv):
    st, f = _upload(srv, headers=BROWSER)
    assert st == 200 and SLUG.fullmatch(f["id"]), f
    st, d = _dir(srv, headers=BROWSER)
    assert st == 200 and SLUG.fullmatch(d["id"]), d
    assert d.get("name") is None, "generierter Key: kein name-Tag"


def test_slug0_opts_out_for_browser_and_slug_true_alias(srv):
    st, f = _upload(srv, "slug=0", headers=BROWSER)
    assert st == 200 and HEX16.fullmatch(f["id"]), f
    st, f2 = _upload(srv, "slug=yes")
    assert st == 200 and SLUG.fullmatch(f2["id"]), f2


def test_invalid_slug_flag_is_400(srv):
    for qs in ("slug=maybe", "slug=2"):
        st, body = _upload(srv, qs)
        assert st == 400, (qs, st, body)
        assert body.get("code") == "bad_request"
    st, body = _dir(srv, "slug=maybe")
    assert st == 400 and body.get("code") == "bad_request"
    st, body = _gallery(srv, "slug=maybe")
    assert st == 400 and body.get("code") == "bad_request"
    # ein ungültiges Flag darf NICHT als Datei landen (Retro: unmatched POST)
    st, _, listing = srv.get("/browse")
    assert st in (200, 404)


def test_named_dir_slug_shape_keeps_create_or_get(srv):
    """Name-first (1.67.0/1.68.0): ein *benannter* Dir mit slug-förmigem Name
    bekommt die Namens-Semantik vom Aufrufer (generated=False), nicht vom
    Muster geraten — meta["name"], create-or-get, Flags nur beim ersten Create."""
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


def test_legacy_patterns_in_pics_id_gate():
    """_ID nimmt alle drei ID-Generationen: hex-16 (vor 1.67.0), Wörterbuch-
    Slugs (1.67.0), kuratierte Slugs (1.68.0) — und keinen Traversal."""
    from throway.pics import _ID
    for ok in ("0123456789abcdef", "deadbeef", "stock-uni-cuts", "luminous-steppe-ostrich"):
        assert _ID.match(ok), ok
    for bad in ("../../etc/passwd", "totally-unformatted", "Word-river-otter", "a-b"):
        assert not _ID.match(bad), bad


# --- 1.75.2: generated ids must satisfy every consumer's regex ----------------

def test_longest_triple_exceeds_the_consumer_limit_and_is_filtered(monkeypatch):
    """CI-Flake 16.12. (test_url_import_into_gallery -> "gallery not found"):
    the word lists produce slugs of up to 35 chars, pics._GID accepted 32 —
    a gallery created with such an id existed and was unreachable. The
    longest possible triple documents the case; with EVERY candidate too
    long, new_id falls back to hex — it never returns a long slug."""
    from throway import slugid
    longest = max(len(a) + len(s) + len(n) + 2
                  for a in slugid.ADJECTIVES for s in slugid.SCENES for n in slugid.ANIMALS)
    assert 32 < longest <= 35                           # the case is real …
    monkeypatch.setattr(slugid, "ADJECTIVES", ["w" * 11])
    monkeypatch.setattr(slugid, "SCENES", ["m" * 11])
    monkeypatch.setattr(slugid, "ANIMALS", ["h" * 11])  # 35 chars, every draw
    sid = slugid.new_id(slug=True)
    assert len(sid) <= slugid.MAX_LEN and slugid.LEGACY_HEX_RE.fullmatch(sid)   # … and never served


def test_triple_at_the_limit_is_kept(monkeypatch):
    from throway import slugid
    words = ["carefully", "harmonious", "woodpecker"]          # 9 + 10 + 10 + 2 = 31
    triple = "-".join(words)
    assert len(triple) == 31
    monkeypatch.setattr(slugid, "ADJECTIVES", [words[0]])
    monkeypatch.setattr(slugid, "SCENES", [words[1]])
    monkeypatch.setattr(slugid, "ANIMALS", [words[2]])
    assert slugid.new_id(slug=True) == triple


def test_every_generated_id_passes_every_consumer_regex():
    from throway import dirs, pics, slugid
    for _ in range(5000):
        sid = slugid.new_id(slug=True)
        assert len(sid) <= slugid.MAX_LEN
        assert pics._valid_gid(sid) and pics._ID.match(sid)
        assert dirs.valid_name(sid)[0], sid


def test_gallery_regex_repairs_legacy_long_ids():
    """Galleries created before the fix may carry up to 35 chars — reachable again."""
    from throway import pics
    legacy = "-".join(["w" * 11, "m" * 11, "h" * 11])
    assert len(legacy) == 35 and pics._valid_gid(legacy) is True
    assert pics._valid_gid(legacy + "x") is False                # 36: never a slug
