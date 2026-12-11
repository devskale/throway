"""Test harness: spawn the real store.py as a subprocess against a tmp root.

Behavior-level tests — they survive any internal refactor (RFQ TR-7 /
modularization step 1). The server is a *copy* in a tmpdir so stats.json
and RELEASES.md side effects never touch the repo.
"""
import json
import os
import random
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

# In-process-Importe von store.py (test_contract, _store_module-Reloads,
# gen-Skripte): ohne THROWAWAY_ROOT macht store.py beim Import makedirs
# auf dem Produktiv-Default-Pfad — auf Dev-Maschinen OSError (read-only
# /srv; passiert im 1.53.0-Fidelity-Loop). Session-Default auf ein
# Tempdir; Subprocess-Tests setzen ihr ROOT explizit und überschreiben.
os.environ.setdefault("THROWAWAY_ROOT",
                      tempfile.mkdtemp(prefix="throway-inproc-"))

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow redirects in tests — we assert on the raw status."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

_OPENER = urllib.request.build_opener(_NoRedirect)

import sys
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)    # makes `throway` (mdrender) importable in tests
VENV_PY = os.path.join(REPO, ".venv", "bin", "python")
if not os.path.exists(VENV_PY):                 # CI: kein venv -> aktueller python
    VENV_PY = sys.executable
SRC_PY = os.path.join(REPO, "store.py")
SRC_PKG = os.path.join(REPO, "throway")


def _free_port():
    # 1.58.1: Port UNTERHALB des Ephemeral-Bereichs (macOS 49152-65535,
    # Linux 32768-60999) wahlen. bind(:0) liefert immer einen Ephemeral-
    # Port, und den vergibt die OS zwischen close() und dem Server-Bind
    # gerne als Client-Port einer ausgehenden Verbindung -> EADDRINUSE
    # beim Server-Start (Flake im 1.58.1-Suite-Lauf: Port 64523, kein
    # zweiter Test-Server darauf). Diese Range kennt die OS als Client-
    # Quelle nicht; belegte Listener faengt der bind-Test, dann naechster.
    for _ in range(200):
        port = random.randint(20000, 32000)
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", port))
            return port
        except OSError:
            continue
        finally:
            s.close()
    raise RuntimeError("kein freier Port in 20000-32000")


def multipart(files, field="f"):
    """Build a multipart/form-data body. files = [(filename, bytes, ctype)]."""
    b = "----pytestboundary42"
    out = []
    for name, data, ctype in files:
        out.append(
            f"--{b}\r\nContent-Disposition: form-data; name=\"{field}\"; "
            f"filename=\"{name}\"\r\nContent-Type: {ctype}\r\n\r\n".encode()
            + data
            + b"\r\n"
        )
    out.append(f"--{b}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={b}"


def urlencode(form):
    """application/x-www-form-urlencoded body from a dict."""
    from urllib.parse import quote
    return "&".join(f"{quote(str(k), safe='')}={quote(str(v), safe='')}"
                    for k, v in form.items()).encode()


class Server:
    def __init__(self, tmpdir, env_extra=None, stdout_path=None):
        app = os.path.join(tmpdir, "app")
        os.makedirs(app, exist_ok=True)
        shutil.copy(SRC_PY, app)
        if os.path.isdir(SRC_PKG):
            shutil.copytree(SRC_PKG, os.path.join(app, "throway"))
        self.root = os.path.join(tmpdir, "root")
        os.makedirs(self.root, exist_ok=True)
        self.port = _free_port()
        env = dict(os.environ)
        env.update({
            "THROWAWAY_ROOT": self.root,
            "STORE_PORT": str(self.port),
            "THROWAWAY_PICS_ADMIN_TOKEN": "testtoken123",
            "THROWAWAY_SB_WATCH": "0",           # 1.72.0: Watchdog in Tests nie starten
        })
        env.update(env_extra or {})
        # Retro 2026-10-01 (P6): das Log-Handle merken und in stop()
        # schliessen — sonst hinterlaesst jeder Test-Server eine
        # ungeschlossene Datei (117 ResourceWarnings im Suite-Lauf).
        self._log = open(stdout_path or os.path.join(tmpdir, "server.log"), "wb")
        self.proc = subprocess.Popen(
            [VENV_PY, os.path.join(app, "store.py")],
            env=env, cwd=app,
            stdout=self._log,
            stderr=subprocess.STDOUT,
        )
        self.base = f"http://127.0.0.1:{self.port}"
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                st, _, _ = self.get("/api")
                if st == 200:
                    return
            except Exception:
                pass
            if self.proc.poll() is not None:
                raise RuntimeError(f"server died at startup — see {tmpdir}/server.log")
            time.sleep(0.1)
        raise RuntimeError("server did not come up in 20s")

    def request(self, method, path, data=None, headers=None):
        req = urllib.request.Request(self.base + path, data=data, method=method)
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with _OPENER.open(req, timeout=30) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def get(self, path, headers=None):
        return self.request("GET", path, headers=headers)

    def post(self, path, data=None, headers=None):
        return self.request("POST", path, data=data, headers=headers)

    def put(self, path, data=None, headers=None):
        return self.request("PUT", path, data=data, headers=headers)

    def patch(self, path, data=None, headers=None):
        return self.request("PATCH", path, data=data, headers=headers)

    def delete(self, path, headers=None):
        return self.request("DELETE", path, headers=headers)

    def jpost(self, path, data=None, headers=None):
        """(status, parsed-json) — ZWEI Werte, KEIN headers-Element!
        get/post/put/patch/delete liefern (status, headers, raw-bytes);
        sechsmal pro Session hier falsch entpackt — immer zweimal lesen."""
        st, hd, body = self.post(path, data=data, headers=headers)
        return st, json.loads(body) if body else {}

    def upload_raw(self, data, name=None, qs=""):
        path = "/"
        if name or qs:
            path = "/?" + "&".join(
                ([f"name={name}"] if name else []) + ([qs] if qs else []))
        return self.jpost(path, data=data)

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        try:
            self._log.close()          # P6: kein unclosed-file-Warning
        except Exception:
            pass


# --- Retro 2026-09-27 (Befund 7): server.log in den Fehlerbericht -------
# Bei fehlgeschlagenen Tests wird der Tail jedes server.log der Test-Tmpdirs
# in den Bericht gedruckt — der nächste Hänger ist ein Blick statt einer
# Suchaktion in /private/var/folders/…

@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    rep = yield
    setattr(item, f"rep_{rep.when}", rep)
    return rep


@pytest.fixture(autouse=True)
def _server_log_on_failure(request):
    yield
    rep = getattr(request.node, "rep_call", None)
    if rep is not None and rep.failed:
        tmp = request.node.funcargs.get("tmp_path")
        if tmp and os.path.isdir(str(tmp)):
            for log in sorted(Path(str(tmp)).rglob("server.log")):
                lines = log.read_text(errors="replace").splitlines()[-15:]
                if lines:
                    print(f"\n--- server.log: {log} (Tail) ---")
                    print("\n".join(lines))
