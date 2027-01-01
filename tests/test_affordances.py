"""1.59.0 affordances — Agent-Vertraege wahr machen.

Review 2026-12-09 (live gegen 1.58.1): TTL-Vertrag stale auf den
Praimaerflaechen, Account strukturell unsichtbar, POST auf reservierte
Namen endete im Raw-Upload (Schein-Erfolg), `hint` nur an einer Stelle,
Link-Header pauschal. Quelle: .work/issues/active/affordances.md.

Faelle + erwartete Hints stehen in den Tabellen unten (RESERVED,
HINT_CASES); der Code ist nur die Engine.
"""
import json
import socket

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}

# nicht-Wurzel-Pfade, die KEIN Upload-Ziel sind (Retro 2026-10-02 schloss
# nur /d?retain=1 + /pics; hier der vollstaendige Satz)
RESERVED = ["d", "api", "help", "browse", "releases", "write_for_agents",
            "copy_for_agents", "assets"]

# (Fehlerfall, erwarteter http-Code, Substring des erwarteten hints)
HINT_CASES = [
    ("ttl-cap", 403, "/help/account"),
    ("unknown-id", 404, "expire"),
    ("too-large", 413, "/help/limits"),
    ("dir-container-put", 400, "/d/<key>/<file>"),
    ("write-token-401", 401, "exactly once"),
    ("binary-put", 400, "editable"),
    ("bundle-put", 403, "/help/dirs"),
]


def hdr(hdrs, name):
    """Header case-insensitiv (HTTP/2-Proxies lowercased — CODING_RULES)."""
    for k, v in hdrs.items():
        if k.lower() == name.lower():
            return v
    return None


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "main")
    yield s
    s.stop()


def _err(raw):
    return json.loads(raw)


def _early_413(srv, path, total):
    """Fruehcheck-413 (Content-Length vor dem Lesen): der Server antwortet und
    schliesst die Verbindung, bevor der Body kommt — urllib saehe nur eine
    Broken pipe. Roh-Socket wie in test_413_message.py; liefert (headers, json)."""
    sk = socket.create_connection(("127.0.0.1", srv.port), timeout=10)
    sk.sendall((f"POST {path} HTTP/1.1\r\nHost: t\r\nContent-Length: {total}\r\n"
                "Connection: close\r\n\r\n").encode() + b"x" * 64)
    buf = b""
    while True:
        d = sk.recv(4096)
        if not d:
            break
        buf += d
    sk.close()
    head, _, body = buf.partition(b"\r\n\r\n")
    return head.decode("latin-1"), json.loads(body)


# ---------------------------------------------------------------- POST-Guard

def test_post_to_reserved_names_is_404_and_creates_nothing(srv):
    """POST /d, /api, /help, ... durften nie 200 + Datei liefern (vorher:
    8/9 fielen in den Raw-Upload — Schein-Erfolg, mit Token ein
    Retained-Orphan). Ein Beweis ueber alle Namen: der Dateibestand
    (/browse total) ist unveraendert."""
    st, _, raw = srv.get("/browse", headers=AGENT)
    before = json.loads(raw)["total"]
    for name in RESERVED:
        st, _, raw = srv.post("/" + name, data=b"junk", headers={"Content-Type": "text/plain"})
        assert st == 404, name
        d = _err(raw)
        assert d["code"] == "not_found", name
        assert "id" not in d and "url" not in d, f"{name}: wurde als Upload gespeichert!"
        assert d.get("hint"), name
    st, _, raw = srv.get("/browse", headers=AGENT)
    assert json.loads(raw)["total"] == before


def test_post_guard_hints_name_the_right_step(srv):
    """/d nennt den Create-Endpoint, /api den Contract + Account-Pfad,
    alles andere die Wurzel als Upload-Ziel."""
    st, _, raw = srv.post("/d", data=b"x")
    assert "dir=1" in _err(raw)["hint"] and "create=1" in _err(raw)["hint"]
    st, _, raw = srv.post("/api", data=b"x")
    assert "/api/auth/" in _err(raw)["hint"] and "/help/account" in _err(raw)["hint"]
    st, _, raw = srv.post("/help", data=b"x")
    assert "POST" in _err(raw)["hint"] and "/api" in _err(raw)["hint"]


def test_post_to_root_still_uploads_and_tag_route_still_works(srv):
    """Guard-Gegenteil: Wurzel-Upload und POST /<id>?tag= bleiben erlaubt."""
    st, _, raw = srv.post("/?name=a.txt", data=b"hi")
    assert st == 200 and json.loads(raw)["id"]
    fid = json.loads(raw)["id"]
    st, _, raw = srv.post(f"/{fid}?tag=keep", data=b"")
    assert st == 200 and json.loads(raw).get("tags") == ["keep"]


# ---------------------------------------------------------------- A1/A2

def test_ttl_cap_403_carries_hint(srv):
    st, _, raw = srv.post("/?name=a.txt&ttl=24h", data=b"hi")
    assert st == 403
    d = _err(raw)
    assert d["code"] == "forbidden"
    assert "/help/account" in d["hint"] and "/api/auth/register" in d["hint"]


def test_api_lists_auth_endpoints_and_retention_block(srv):
    st, _, raw = srv.get("/api", headers=AGENT)
    d = json.loads(raw)
    eps = d["endpoints"]
    for k in ("auth_register", "auth_login", "auth_whoami"):
        assert k in eps and eps[k]["method"] and "/api/auth/" in eps[k]["url"], k
    assert eps["auth_register"]["method"] == "POST"
    assert eps["auth_whoami"]["method"] == "GET"
    # retention: der alte Schluessel bleibt (Kompatibilitaet), die Schwester erklaert ihn
    assert "retention_token" in d and d["retention"]["available"] == d["retention_token"]
    assert d["retention"]["help"].endswith("/help/retention")


def test_api_notes_carry_ttl_truth(srv):
    st, _, raw = srv.get("/api", headers=AGENT)
    eps = json.loads(raw)["endpoints"]
    up = eps["upload"]["note"]
    assert "capped at 4h" in up and "/help/account" in up
    assert "clamped to [4h, 14d]" not in up
    assert "at most 14d" in eps["create_dir"]["note"]      # 1.99.9: the same with or without an account


def test_help_lists_account_topic(srv):
    st, _, raw = srv.get("/help", headers=AGENT)
    ids = [t["id"] for t in json.loads(raw)["help"]]
    assert "account" in ids and ids.index("limits") < ids.index("account") < ids.index("contract")
    st, _, body = srv.get("/help/account", headers=AGENT)
    assert st == 200
    t = body.decode()
    assert "/api/auth/register" in t and "/api/auth/login" in t and "/api/auth/whoami" in t
    assert "{PUBLIC_BASE}" not in t and "{TTL_HOURS}" not in t   # Platzhalger substituiert


def test_agent_card_mentions_account_and_no_bare_14d(srv):
    st, _, body = srv.get("/", headers=AGENT)
    t = body.decode()
    assert "/help/account" in t
    assert "upload with longer lifetime (max 14d)" not in t


# ---------------------------------------------------------------- A4

def test_dir_container_put_and_patch_are_400_with_hint(srv):
    """Der Dir existiert — 404 'not found' war eine falsche ID-Diagnose."""
    st, _, _ = srv.post("/?dir=1&name=container-1")
    assert st == 200
    for meth in ("put", "patch"):
        st, _, raw = getattr(srv, meth)("/d/container-1", data=b"text")
        assert st == 400, meth
        d = _err(raw)
        assert d["code"] == "bad_request" and "/d/<key>/<file>" in d["hint"], meth


def test_write_token_401_carries_hint(srv):
    st, _, raw = srv.post("/?dir=1&name=locked-1&write=1")
    tok = json.loads(raw)["write_token"]
    body, ctype = multipart([("x.txt", b"x", "text/plain")])
    st, _, raw = srv.post("/d/locked-1", data=body, headers={"Content-Type": ctype})
    assert st == 401
    d = _err(raw)
    assert d["code"] == "write_denied" and "exactly once" in d["hint"]
    # falsches Token: ebenfalls hint
    st, _, raw = srv.post("/d/locked-1", data=body,
                          headers={"Content-Type": ctype, "X-Throway-Write": "wrongtoken"})
    assert st == 401 and "hint" in _err(raw)
    # richtiges Token: kein 401 mehr (Gegenprobe), danach aufraeumen
    st, _, raw = srv.post("/d/locked-1", data=body,
                          headers={"Content-Type": ctype, "X-Throway-Write": tok})
    assert st == 200
    srv.delete("/d/locked-1", headers={"X-Throway-Write": tok})


def test_binary_put_and_bundle_put_carry_hints(srv):
    st, _, raw = srv.post("/?name=x.png", data=b"\x89PNG\r\n\x1a\nxxxx",
                          headers={"Content-Type": "image/png"})
    fid = json.loads(raw)["id"]
    st, _, raw = srv.put(f"/{fid}", data=b"y")
    assert st == 400 and "editable" in _err(raw)["hint"]
    body, ctype = multipart([("a.txt", b"a", "text/plain"), ("b.txt", b"b", "text/plain")])
    st, _, raw = srv.post("/", data=body, headers={"Content-Type": ctype})
    bid = json.loads(raw)["id"]
    st, _, raw = srv.put(f"/{bid}", data=b"y")
    assert st == 403 and "/help/dirs" in _err(raw)["hint"]
    srv.delete(f"/{fid}")
    srv.delete(f"/{bid}")


def test_default_hints_for_unknown_id_and_too_large(srv):
    st, _, raw = srv.get("/0123456789abcdef", headers=AGENT)
    assert st == 404 and "expire" in _err(raw)["hint"]
    head, d = _early_413(srv, "/?name=big.bin", 5 * 1024 * 1024 + 1)
    assert " 413 " in head.split("\r\n")[0] and "/help/limits" in d["hint"]
    assert "link:" in head.lower() and "/help/errors" in head


def test_hint_cases_table(srv):
    """Die Tabelle oben ist der Vertrag: jeder Fall liefert code + hint mit
    dem erwarteten Substring (eine Server-Instanz, Faelle bauen einander
    nicht auf)."""
    cases = {}
    st, _, raw = srv.post("/?name=a.txt&ttl=24h", data=b"hi")
    cases["ttl-cap"] = (st, _err(raw))
    st, _, raw = srv.get("/0123456789abcdef", headers=AGENT)
    cases["unknown-id"] = (st, _err(raw))
    head, d = _early_413(srv, "/?name=big.bin", 5 * 1024 * 1024 + 1)
    cases["too-large"] = (413 if " 413 " in head.split("\r\n")[0] else 0, d)
    srv.post("/?dir=1&name=container-2")
    st, _, raw = srv.put("/d/container-2", data=b"t")
    cases["dir-container-put"] = (st, _err(raw))
    srv.post("/?dir=1&name=locked-2&write=1")
    body, ctype = multipart([("x.txt", b"x", "text/plain")])
    st, _, raw = srv.post("/d/locked-2", data=body, headers={"Content-Type": ctype})
    cases["write-token-401"] = (st, _err(raw))
    st, _, raw = srv.post("/?name=x.png", data=b"\x89PNG\r\n\x1a\nxxxx",
                          headers={"Content-Type": "image/png"})
    fid = json.loads(raw)["id"]
    st, _, raw = srv.put(f"/{fid}", data=b"y")
    cases["binary-put"] = (st, _err(raw))
    bbody, bctype = multipart([("a.txt", b"a", "text/plain"), ("b.txt", b"b", "text/plain")])
    st, _, raw = srv.post("/", data=bbody, headers={"Content-Type": bctype})
    assert json.loads(raw).get("bundle") is True
    bid = json.loads(raw)["id"]
    st, _, raw = srv.put(f"/{bid}", data=b"y")
    cases["bundle-put"] = (st, _err(raw))
    for name, code, needle in HINT_CASES:
        st, d = cases[name]
        assert st == code, (name, st)
        assert "code" in d and needle in d.get("hint", ""), (name, d)


# ---------------------------------------------------------------- A5

def test_link_headers_point_at_the_objects_topic(srv):
    st, h, raw = srv.post("/?name=a.txt", data=b"hi")
    assert "/help/files" in hdr(h, "Link")
    st, h, raw = srv.post("/?dir=1&name=linked-1")
    assert "/help/dirs" in hdr(h, "Link")
    st, h, _ = srv.get("/d/linked-1", headers=AGENT)
    assert "/help/dirs" in hdr(h, "Link")
    body, ctype = multipart([("a.txt", b"a", "text/plain"), ("b.txt", b"b", "text/plain")])
    st, h, raw = srv.post("/", data=body, headers={"Content-Type": ctype})
    assert "/help/bundles" in hdr(h, "Link")
    st, h, _ = srv.get("/0123456789abcdef", headers=AGENT)
    link = hdr(h, "Link")
    assert "/help/errors" in link and 'rel="describedby"' in link and "/api>" in link
    srv.delete(f"/{json.loads(raw)['id']}")
    srv.delete("/d/linked-1")
