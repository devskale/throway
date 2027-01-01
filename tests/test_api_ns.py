"""1.62.0 (A6) — /api geschichtet: namespaces, ns + help je Route, ?ns=-Filter,
kurze Notes mit Topic-Pointer. Default bleibt die volle Liste (kompatibel)."""
import json
import re

import pytest

from conftest import Server

AGENT = {"User-Agent": "curl/8.0"}


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "main")
    yield s
    s.stop()


def _api(srv, qs=""):
    st, _, raw = srv.get("/api" + qs, headers=AGENT)
    assert st == 200
    return json.loads(raw)


def test_every_endpoint_has_namespace_and_help_pointer(srv):
    d = _api(srv)
    eps = d["endpoints"]
    assert len(eps) >= 40
    assert set(d["namespaces"]) == {"core", "pics", "account", "meta"}
    assert sum(d["namespaces"].values()) == len(eps)
    for k, e in eps.items():
        assert e.get("ns") in d["namespaces"], k
        assert e.get("help", "").startswith("https://skale.dev/throway/help/"), k
    assert eps["upload"]["ns"] == "core" and eps["upload"]["help"].endswith("/help/files")
    assert eps["create_dir"]["help"].endswith("/help/dirs")
    assert eps["pics_upload"]["ns"] == "pics" and eps["auth_login"]["ns"] == "account"
    assert eps["contract"]["ns"] == "meta"


@pytest.mark.parametrize("ns", ["core", "pics", "account", "meta"])
def test_ns_filter_returns_only_that_namespace(srv, ns):
    full = _api(srv)
    d = _api(srv, "?ns=" + ns)
    assert d["ns"] == ns
    assert set(d["endpoints"]) == {k for k, e in full["endpoints"].items() if e["ns"] == ns}
    assert d["namespaces"] == full["namespaces"] and d["version"] == full["version"]


def test_unknown_ns_is_ignored_not_an_error(srv):
    d = _api(srv, "?ns=bogus")
    assert "ns" not in d and len(d["endpoints"]) == len(_api(srv)["endpoints"])


def test_long_notes_are_trimmed_with_topic_pointers(srv):
    eps = _api(srv)["endpoints"]
    for k, limit in (("upload", 360), ("create_dir", 480)):
        assert len(eps[k]["note"]) <= limit, (k, len(eps[k]["note"]))
        assert "/help/account" in eps[k]["note"] and "capped at 4h" in eps[k]["note"] or k == "create_dir"
    assert "Details: /help/files" in eps["upload"]["note"] and "Details: /help/dirs" in eps["create_dir"]["note"]
    assert "at most 14d" in eps["create_dir"]["note"]


def test_api_is_short_and_one_endpoint_per_line(srv):
    """1.99.21: agents read /api first — it has to stay small and greppable."""
    _, _, raw = srv.get("/api", headers=AGENT)
    text = raw.decode("utf-8")
    d = json.loads(text)
    assert len(raw) < 26_000, len(raw)
    for k, e in d["endpoints"].items():
        line = next(ln for ln in text.splitlines() if ln.startswith(json.dumps(k) + ": {\"method\""))
        assert json.loads("{" + line.rstrip(",") + "}")[k] == e
        assert len(e.get("note", "")) <= 400, (k, len(e["note"]))
        assert "since 1." not in e.get("note", ""), k       # history belongs in RELEASES.md
        assert not re.search(r"\{[A-Z_]+\}", e.get("note", "")), k
