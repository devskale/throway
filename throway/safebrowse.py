"""safebrowse — Safe-Browsing-Watchdog (1.72.0).

Ein fremder Quishing-Upload brachte skale.dev/throway in Googles
Safe-Browsing-Liste (11.12.2026); der Betrieb hat es erst erfahren, als
ein Browser rot zeigte. Dieses Modul fragt den Status des eigenen Hosts ab
und haelt ihn fuer Agents bereit: GET /api -> "safe_browsing". Beim Wechsel
auf "listed" mailt es dem Operator (THROWAWAY_OPERATOR_EMAIL, sofern SMTP
konfiguriert). Querschnitts-Modul ohne Route, wie retain.

Quellen:
- THROWAWAY_SB_API_KEY: die offizielle Safe Browsing Lookup API v4
  (threatMatches:find, kostenloses Kontingent) — empfohlen.
- sonst Fallback Transparency Report (undokumentiert, ohne Key; an
  11.12.2026 stabil, aber kein Vertrag) — steht dann als
  "transparency-report (unofficial)" in /api.
- THROWAWAY_SB_URL: Ersatz fuer die Fallback-URL (Tests, Spiegel).

Takt: THROWAWAY_SB_WATCH=0 schaltet den Watchdog aus. Erster Lauf
THROWAWAY_SB_INITIAL Sekunden nach dem Start (Default 120), danach alle
THROWAWAY_SB_INTERVAL Sekunden (Default 6 h). Fehler aendern den Status
auf "unknown" — nie auf "clear".
"""
import json
import os
import threading
import time
import urllib.parse
import urllib.request

STATE = {"status": "unknown", "source": None, "checked_at": None,
         "detail": None, "alert_error": None}
_LOCK = threading.Lock()
_THREAD = None

OFFICIAL_URL = "https://safebrowsing.googleapis.com/v4/threatMatches:find"
TR_URL = "https://transparencyreport.google.com/transparencyreport/api/v3/safebrowsing/status?site="
THREATS = ["SOCIAL_ENGINEERING", "MALWARE", "UNWANTED_SOFTWARE",
           "POTENTIALLY_HARMFUL_APPLICATION"]


def enabled():
    return os.environ.get("THROWAWAY_SB_WATCH", "1").strip() != "0"


def host_of(public_base):
    return urllib.parse.urlparse(public_base).hostname or ""


def _env_seconds(name, default, minimum):
    try:
        v = int(os.environ.get(name, "").strip() or default)
    except ValueError:
        v = default
    return max(minimum, v)


def official_body(public_base, version):
    """Request body for threatMatches:find — the host root and the base URL."""
    return {
        "client": {"clientId": "throway", "clientVersion": version},
        "threatInfo": {
            "threatTypes": THREATS,
            "platformTypes": ["ANY_PLATFORM"],
            "threatEntryTypes": ["URL"],
            "threatEntries": [{"url": public_base.rstrip("/") + "/"},
                              {"url": "https://" + host_of(public_base) + "/"}],
        },
    }


def parse_transparency(text):
    """(listed, detail) from a Transparency Report answer: XSSI prefix, then
    a JSON array [["sb.ssr", status, *flags, ts, site, ...]]. Listed = status
    >= 3 and at least one flag (status 4 alone, seen on github.io, is not a
    listing)."""
    i = text.find("[")
    try:
        data = json.loads(text[i:])
        row = data[0]
        if not isinstance(row, list):
            raise TypeError("row is not a list")
    except Exception:
        raise ValueError("unparseable safe-browsing status")
    status = row[1] if len(row) > 1 else None
    flags = [bool(x) for x in row[2:5] if isinstance(x, bool)]
    listed = isinstance(status, int) and status >= 3 and any(flags)
    return listed, f"sb.ssr status {status}, flags {flags}"


def parse_official(data):
    """(listed, detail) from a threatMatches:find answer."""
    matches = data.get("matches") or []
    types = sorted({m.get("threatType", "?") for m in matches})
    return bool(matches), ("threats " + ", ".join(types)) if matches else "no matches"


def lookup(public_base, version, timeout=15, opener=None):
    """(listed, source, detail) — one network round trip."""
    open_ = opener or urllib.request.urlopen
    key = os.environ.get("THROWAWAY_SB_API_KEY", "").strip()
    if key:
        req = urllib.request.Request(
            OFFICIAL_URL + "?key=" + urllib.parse.quote(key),
            data=json.dumps(official_body(public_base, version)).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with open_(req, timeout=timeout) as r:
            listed, detail = parse_official(json.loads(r.read()))
        return listed, "safe-browsing-api", detail
    base = os.environ.get("THROWAWAY_SB_URL", "").strip() or TR_URL
    with open_(base + urllib.parse.quote(host_of(public_base)), timeout=timeout) as r:
        listed, detail = parse_transparency(r.read().decode("utf-8", "replace"))
    return listed, "transparency-report (unofficial)", detail


def _alert(public_base, detail):
    """Mail the operator on the transition to listed. Returns an error text
    when the mail could not be handed over (shown in /api), else None."""
    to = os.environ.get("THROWAWAY_OPERATOR_EMAIL", "").strip()
    if not to:
        return None
    try:
        from throway import mailer
        if not mailer.mail_configured():
            return "operator mail not configured (SMTP)"
        mailer.send_mail(
            to, "throway: host listed in Google Safe Browsing",
            f"{public_base}\n{detail}\n\nRemove the cause, then request a review in "
            "Search Console (Security issues). See /help/safebrowsing.")
        return None
    except Exception as e:  # der Status in /api bleibt die Wahrheit
        return repr(e)[:200]


def check(public_base, version, opener=None, now=None):
    """One lookup; updates STATE; alerts on the transition to listed."""
    now = now if now is not None else time.time()
    try:
        listed, source, detail = lookup(public_base, version, opener=opener)
        status = "listed" if listed else "clear"
    except Exception as e:
        source, detail, status = None, repr(e)[:200], "unknown"
    with _LOCK:
        was = STATE["status"]
        STATE.update({"status": status, "source": source, "detail": detail,
                      "checked_at": now, "alert_error": None})
    err = _alert(public_base, detail) if status == "listed" and was != "listed" else None
    if err:
        with _LOCK:
            STATE["alert_error"] = err
    return api_block(public_base)


def api_block(public_base):
    """The /api block — a copy, safe to serialise."""
    with _LOCK:
        s = dict(STATE)
    checked = (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(s["checked_at"]))
               if s["checked_at"] else None)
    return {"status": s["status"], "source": s["source"],
            "host": host_of(public_base), "checked_at": checked,
            "detail": s["detail"], "alert_error": s["alert_error"],
            "help": public_base + "/help/safebrowsing"}


def start(public_base, version):
    """Background thread (daemon): first run THROWAWAY_SB_INITIAL seconds
    after boot, then every THROWAWAY_SB_INTERVAL seconds. None when off."""
    global _THREAD
    if not enabled() or _THREAD is not None:
        return None
    initial = _env_seconds("THROWAWAY_SB_INITIAL", 120, 1)
    interval = _env_seconds("THROWAWAY_SB_INTERVAL", 6 * 3600, 60)

    def run():
        time.sleep(initial)
        while True:
            try:
                check(public_base, version)
            except Exception:  # nie den Thread verlieren; /api zeigt "unknown"
                pass
            time.sleep(interval)

    _THREAD = threading.Thread(target=run, name="safebrowse", daemon=True)
    _THREAD.start()
    return _THREAD


HELP_TOPICS = {
    "safebrowsing": {
        "title": "Safe Browsing watchdog",
        "summary": "throway checks its own host against Google Safe Browsing every few hours; GET /api shows safe_browsing (clear | listed | unknown) and the operator gets a mail when it flips",
        "body": """SAFE BROWSING WATCHDOG (since 1.72.0)

Why: a foreign Quishing upload put skale.dev/throway on Google's list on
2026-12-11 and the operator only learned when a browser turned red.

  curl -A curl "{PUBLIC_BASE}/api" | jq .safe_browsing
  {{"status": "clear", "source": "safe-browsing-api", "host": "...",
   "checked_at": "2026-12-11T21:00:00Z", ...}}

- status: clear | listed | unknown. A failed lookup is "unknown", never
  "clear". Agents sharing links read this before handing out URLs.
- source: "safe-browsing-api" (official Lookup API, key in
  THROWAWAY_SB_API_KEY) or "transparency-report (unofficial)" (fallback
  without a key — stable so far, not a contract).
- listed: remove the cause, then request a review in Google Search
  Console (Security issues). Google quotes "several days"; the warning
  stays in browsers until the review clears. A listing is per host and
  usually path-scoped (11.12.: skale.dev/throway/ only).
- Operator mail on the transition to listed: THROWAWAY_OPERATOR_EMAIL
  (needs SMTP configured); alert_error in the block when the mail failed.
- Takt: THROWAWAY_SB_WATCH=0 off; first run THROWAWAY_SB_INITIAL s after
  boot (default 120), every THROWAWAY_SB_INTERVAL s (default 6 h).""",
    },
}
