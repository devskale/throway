"""throway/config.py — settings with units, and texts that follow them (1.99.9)."""
import json
import os
import subprocess
import sys

from conftest import Server
from throway import config

AGENT = {"User-Agent": "curl/8.0"}


def test_values_with_units(monkeypatch, capsys):
    for raw, want in (("90", 90), ("15m", 900), ("14d", 14 * 86400), ("5MB", 5 * 1024 ** 2), ("", 7), ("soon", 7)):
        monkeypatch.setenv("THROWAWAY_X_TEST", raw)
        assert config.number("THROWAWAY_X_TEST", 7) == want, raw
    assert "THROWAWAY_X_TEST" in capsys.readouterr().err
    monkeypatch.setenv("THROWAWAY_X_TEST", "0")
    assert config.number("THROWAWAY_X_TEST", 7, lo=1) == 1 and config.flag("THROWAWAY_X_TEST", True) is False
    config._SEEN.pop("THROWAWAY_X_TEST")


def test_spans():
    assert [config.span(s) for s in (86400, 14 * 86400, 3600, 1800, 45)] == ["24 hours", "14 days", "1 hour", "30 minutes", "45 seconds"]
    assert config.short(4 * 3600) == "4h"


def test_texts_and_limits_follow_the_settings(tmp_path):
    srv = Server(tmp_path, env_extra={"THROWAWAY_TTL_HOURS": "2", "THROWAWAY_FILE_MAX_TTL": "3d",
                                      "THROWAWAY_DIR_DEFAULT_AGE": "5d", "THROWAWAY_DIR_MAX_AGE": "6d"})
    try:
        page = srv.get("/", {"User-Agent": "Mozilla/5.0", "Accept": "text/html"})[2].decode()
        assert "data-ttl=2h" in page and "data-dir-ttl=5d" in page and "folders 5 days after" in page
        assert srv.post("/?name=a.txt&ttl=3d", b"x", AGENT)[0] == 200
        st, _, b = srv.post("/?name=a.txt&ttl=4d", b"x", AGENT)
        assert st == 403 and "3d" in json.loads(b)["error"]
        assert srv.post("/?dir=1&ttl=7d", b"", AGENT)[0] == 403
        assert "default 5d" in srv.get("/help/limits", AGENT)[2].decode()
    finally:
        srv.stop()


def test_print_the_settings(tmp_path):
    env = {**os.environ, "THROWAWAY_ROOT": str(tmp_path), "THROWAWAY_LINKS_MAX": "99", "THROWAWAY_ADMIN_TOKEN": "geheim"}
    out = subprocess.run([sys.executable, "store.py", "--config"], env=env, capture_output=True, text=True, timeout=30,
                         cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).stdout
    assert "* THROWAWAY_LINKS_MAX = 99" in out and "geheim" not in out
