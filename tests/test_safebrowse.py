"""1.72.0 — Safe-Browsing-Watchdog (Issue safe-browsing-watchdog).

GET /api zeigt safe_browsing (clear | listed | unknown); ein fehlgeschlagener
Lookup ist "unknown", nie "clear". Beim Wechsel auf "listed" genau eine Mail
an den Operator. Der echte Dienst meldet den Status gegen einen Fake-Endpunkt.
"""
import http.server
import json
import threading
import time

import pytest

from conftest import Server
import throway.safebrowse as sb

AGENT = {"User-Agent": "curl/8.0"}
BASE = "https://skale.dev/throway"
TR_LISTED = ')]}\'\n\n[["sb.ssr",3,false,false,true,false,false,1796992602913,"skale.dev",false]]'
TR_CLEAR = ')]}\'\n\n[["sb.ssr",1,false,false,false,false,false,1796992602913,"skale.dev",false]]'
TR_UNCOMMON = ')]}\'\n\n[["sb.ssr",4,false,false,false,false,false,1498112318797,"github.io",false]]'


class _Resp:
    def __init__(self, body):
        self._b = body if isinstance(body, bytes) else body.encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _opener(payload):
    return lambda req, timeout=15: _Resp(payload)


@pytest.fixture
def fresh():
    def reset():
        with sb._LOCK:
            sb.STATE.update({"status": "unknown", "source": None, "checked_at": None,
                             "detail": None, "alert_error": None})
    reset()
    yield
    reset()


def test_parse_transparency():
    assert sb.parse_transparency(TR_LISTED)[0] is True
    assert sb.parse_transparency(TR_CLEAR)[0] is False
    assert sb.parse_transparency(TR_UNCOMMON)[0] is False     # status 4 alone is no listing
    with pytest.raises(ValueError):
        sb.parse_transparency("<html>oops</html>")


def test_official_body_and_parse():
    body = sb.official_body(BASE, "1.72.0")
    urls = [e["url"] for e in body["threatInfo"]["threatEntries"]]
    assert urls == ["https://skale.dev/throway/", "https://skale.dev/"]
    assert "SOCIAL_ENGINEERING" in body["threatInfo"]["threatTypes"]
    assert sb.parse_official({"matches": [{"threatType": "SOCIAL_ENGINEERING"}]}) == (
        True, "threats SOCIAL_ENGINEERING")
    assert sb.parse_official({}) == (False, "no matches")


def test_lookup_sources_and_failure(monkeypatch, fresh):
    monkeypatch.delenv("THROWAWAY_SB_API_KEY", raising=False)
    assert sb.lookup(BASE, "1.72.0", opener=_opener(TR_LISTED))[1].startswith("transparency-report")
    monkeypatch.setenv("THROWAWAY_SB_API_KEY", "test-key")
    listed, source, _ = sb.lookup(BASE, "1.72.0", opener=_opener('{"matches": []}'))
    assert (listed, source) == (False, "safe-browsing-api")

    def boom(req, timeout=15):
        raise OSError("dns down")
    block = sb.check(BASE, "1.72.0", opener=boom)
    assert block["status"] == "unknown" and "dns down" in block["detail"]


def test_operator_mail_on_transition_only(monkeypatch, fresh):
    import throway.mailer as mailer
    sent = []
    monkeypatch.setattr(mailer, "mail_configured", lambda: True)
    monkeypatch.setattr(mailer, "send_mail",
                        lambda to, subj, text, html=None: sent.append((to, subj)) or {"ok": True})
    monkeypatch.setenv("THROWAWAY_OPERATOR_EMAIL", "ops@example.org")
    monkeypatch.delenv("THROWAWAY_SB_API_KEY", raising=False)
    sb.check(BASE, "1.72.0", opener=_opener(TR_LISTED))
    assert len(sent) == 1 and sent[0][0] == "ops@example.org"
    sb.check(BASE, "1.72.0", opener=_opener(TR_LISTED))
    assert len(sent) == 1                                   # still listed: no second mail
    sb.check(BASE, "1.72.0", opener=_opener(TR_CLEAR))
    assert sb.api_block(BASE)["status"] == "clear"
    sb.check(BASE, "1.72.0", opener=_opener(TR_LISTED))
    assert len(sent) == 2                                   # a new transition


def test_mail_failure_is_visible(monkeypatch, fresh):
    import throway.mailer as mailer
    monkeypatch.setattr(mailer, "mail_configured", lambda: False)
    monkeypatch.setenv("THROWAWAY_OPERATOR_EMAIL", "ops@example.org")
    monkeypatch.delenv("THROWAWAY_SB_API_KEY", raising=False)
    block = sb.check(BASE, "1.72.0", opener=_opener(TR_LISTED))
    assert block["status"] == "listed" and "not configured" in block["alert_error"]


class _Fake(http.server.BaseHTTPRequestHandler):
    payload = TR_CLEAR

    def do_GET(self):
        body = type(self).payload.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def fake():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _wait_checked(s, seconds=15):
    deadline = time.time() + seconds
    block = None
    while time.time() < deadline:
        _, _, raw = s.get("/api", headers=AGENT)
        block = json.loads(raw)["safe_browsing"]
        if block["checked_at"]:
            return block
        time.sleep(0.2)
    return block


def test_watchdog_in_the_real_server_reports_listed(fake, tmp_path):
    _Fake.payload = TR_LISTED
    s = Server(str(tmp_path / "w"), env_extra={
        "THROWAWAY_SB_WATCH": "1", "THROWAWAY_SB_INITIAL": "1",
        "THROWAWAY_SB_URL": f"http://127.0.0.1:{fake.server_port}/status?site="})
    try:
        block = _wait_checked(s)
        assert block["status"] == "listed" and block["host"] == "skale.dev"
        assert block["source"].startswith("transparency-report")
        st, _, raw = s.get("/help/safebrowsing", headers=AGENT)
        assert st == 200 and b"safe_browsing" in raw
    finally:
        s.stop()


def test_watchdog_stays_quiet_by_default_in_tests(tmp_path):
    s = Server(str(tmp_path / "quiet"))
    try:
        time.sleep(1.5)
        _, _, raw = s.get("/api", headers=AGENT)
        block = json.loads(raw)["safe_browsing"]
        assert block["status"] == "unknown" and block["checked_at"] is None
    finally:
        s.stop()
