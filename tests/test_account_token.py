"""1.62.0 Agent-Haerte — Account-Session-Token fuer Scripts (Bearer/Header).

Vorher: 14d nur mit Cookie-Jar (HttpOnly). Jetzt: Login-JSON traegt
`token`; Scripts schicken es als X-Throway-Session oder Authorization:
Bearer — und retain.request_retention wertet ein Session-Token im Bearer
nicht mehr als falsches Retain-Token (401).
"""
import json

import pytest

from conftest import Server
from test_authreg import AUTH_ENV, _auth_srv_user

AGENT = {"User-Agent": "curl/8.0"}


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "main",
               env_extra={**AUTH_ENV,
                          "THROWAWAY_USERS_FILE": str(tmp_path / "main" / "users.json")})
    s.users_file = str(tmp_path / "main" / "users.json")
    yield s
    s.stop()


# (Label, Header-Bauer) — beide Transporte sind der Vertrag
TRANSPORTS = [
    ("x-throway-session", lambda t: {"X-Throway-Session": t}),
    ("bearer", lambda t: {"Authorization": f"Bearer {t}"}),
]


def _token(srv, tmp_path):
    a = _auth_srv_user(srv, tmp_path)
    return a.issue_session("e2e@x.io")


@pytest.mark.parametrize("label,hdr", TRANSPORTS, ids=[t[0] for t in TRANSPORTS])
def test_session_token_unlocks_long_ttl(srv, tmp_path, label, hdr):
    tok = _token(srv, tmp_path)
    st, _, raw = srv.post("/?name=long.txt&ttl=14d", data=b"long", headers={**AGENT, **hdr(tok)})
    assert st == 200, (label, raw)
    d = json.loads(raw)
    assert d["expires_in"] == 14 * 24 * 3600 and not d.get("retention")
    srv.delete("/" + d["id"], headers=AGENT)
    st, _, raw = srv.get("/api/auth/whoami", headers={**AGENT, **hdr(tok)})
    assert json.loads(raw)["user"] == "e2e@x.io", label


def test_bearer_session_is_not_mistaken_for_retain_token(srv, tmp_path):
    """Der Konflikt-Fall: Bearer = Session-Token, dazu ?retain=1 -> 401 (kein
    Retain-Token); ohne ?retain=1 aber ein ganz normaler Request."""
    tok = _token(srv, tmp_path)
    st, _, raw = srv.post("/?name=r.txt", data=b"x", headers={**AGENT, "Authorization": f"Bearer {tok}"})
    assert st == 200 and json.loads(raw).get("persistence", {}).get("retention") is None
    st, _, raw = srv.post("/?name=r.txt&retain=1", data=b"x", headers={**AGENT, "Authorization": f"Bearer {tok}"})
    assert st == 401 and json.loads(raw)["code"] == "write_denied"


def test_wrong_or_foreign_token_stays_anonymous(srv, tmp_path):
    st, _, raw = srv.post("/?name=x.txt&ttl=24h", data=b"x",
                          headers={**AGENT, "X-Throway-Session": "not-a-session"})
    assert st == 403 and json.loads(raw)["code"] == "forbidden"
    st, _, raw = srv.get("/api/auth/whoami", headers={**AGENT, "Authorization": "Bearer nope"})
    assert json.loads(raw)["user"] is None


def test_login_json_exposes_token_and_help_documents_it(srv, tmp_path):
    _auth_srv_user(srv, tmp_path)
    st, h, raw = srv.post("/api/auth/login", json.dumps({"email": "e2e@x.io", "passphrase": "passphrase123"}).encode(),
                          headers={**AGENT, "Content-Type": "application/json"})
    assert st == 200
    d = json.loads(raw)
    assert d["ok"] and d["user"] == "e2e@x.io" and len(d["token"]) >= 20 and "Bearer" in d["auth"]
    st, _, raw = srv.post("/?name=l.txt&ttl=7d", data=b"l", headers={**AGENT, "Authorization": f"Bearer {d['token']}"})
    assert st == 200 and json.loads(raw)["expires_in"] == 7 * 24 * 3600
    srv.delete("/" + json.loads(raw)["id"], headers=AGENT)
    st, _, body = srv.get("/help/account", headers=AGENT)
    t = body.decode()
    assert "Bearer" in t and "X-Throway-Session" in t and "token" in t
    st, _, raw = srv.get("/api", headers=AGENT)
    assert "Bearer" in json.loads(raw)["endpoints"]["auth_login"]["note"]
