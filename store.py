#!/usr/bin/env python3
"""Disposable throwaway store — upload, get a 4-hour URL back.

- Upload a thing -> stored under a random ID -> returns a URL
- Upload 2+ files (multipart) -> a BUNDLE under one URL, files served
  at /<id>/<filename>; index.html renders inline for browsers (a mini
  throwaway website), whole bundle is a zip for agents
- URL valid for TTL_HOURS (default 4) — files expire & auto-delete
- Images, text-like types and videos render inline in browser (videos in
  the native player, Range/206 since 1.74.0); others download
  ?download=1 forces a download for any file
- Rolling THROW_POOL_SIZE pool (oldest evicted first)
- video/* and audio/* single files have their own ring buffers, one per
  kind (throway/media.py; 1.73.0 videos, 1.75.0 audio/audiobooks): round
  robin — the oldest upload is evicted first when a ring's budget is
  exceeded; never a throwaway-pool candidate. Audio files may be up to
  AUDIO_MAX_FILE (64 MB) instead of MAX_FILE
- Max file MAX_FILE, no auth, RATE_LIMIT req/min per IP
"""
import os
import re
import json
import secrets
import time
import socket
import ssl
import sys
import threading
import zipfile
import http.client
import ipaddress
import mimetypes
import unicodedata
import urllib.error
import urllib.request
import hashlib
import html as _html
from urllib.parse import unquote, quote, urlparse, urljoin
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from throway import config, forever, authreg, browse, comments, contract, dirs, guard, helptext, htmlscan, index, moderation, og, options, pagecsp, pics, retain, safebrowse, slugid, storage as _storage, media, theme, throttle, views, warnpage, secretnote
from throway import mailer as _mailer


def _html_escape(s):
    return _html.escape(s)

# ---------------------------------------------------------------------------
# Build config — every important operational parameter lives here and can be
# overridden via THROWAWAY_* env vars (e.g. in the systemd unit). Defaults
# below are the shipped configuration.
# ---------------------------------------------------------------------------
_env_int = config.number
ROOT = os.environ.get("THROWAWAY_ROOT", "/srv/storage2/throway")
THROW_POOL_SIZE = _env_int("THROWAWAY_POOL_BYTES", 100 * 1024 * 1024)   # 100MB rolling pool
MAX_FILE = _env_int("THROWAWAY_MAX_FILE_BYTES", 5 * 1024 * 1024)        # 5MB
RATE_LIMIT = _env_int("THROWAWAY_RATE_LIMIT", 100)                      # req/min per IP
TTL_HOURS = config.TTL_HOURS
try:
    SWEEP_INTERVAL = max(0.0, float(os.environ.get("THROWAWAY_SWEEP_INTERVAL", "") or 30))
except ValueError:
    SWEEP_INTERVAL = 30.0

# Dirs — one unified concept under /d/<key>. A dir is addressable by an
# opaque slug id (unnamed, 1.67.0; legacy hex pre-1.67.0) or a memorable
# name (named). Sliding lifetime,
# optional tags/listed, and a lightweight edit history.
DIR_NS = dirs.NS                       # namespace prefix for all dirs (owned by throway.dirs, 1.49.0)
# dir lifetimes + history limit are owned by throway/dirs.py (env-tuned
# there); aliased here for /api and the HELP rendering:
DIR_MIN_AGE = dirs.MIN_AGE
DIR_MAX_AGE = dirs.MAX_AGE
DIR_DEFAULT_AGE = dirs.DEFAULT_AGE
DIR_ABS_MAX = dirs.ABS_MAX
HISTORY_LIMIT = dirs.HISTORY_LIMIT
MAX_TAGS = _env_int("THROWAWAY_MAX_TAGS", 5)
MAX_TAG_LEN = 24

PUBLIC_BASE = os.environ.get("THROWAWAY_PUBLIC_BASE", "https://skale.dev/throway")
# URL-Prefix der Ausgabe-Links. Retro 2026-10-01 (P6): im Prod steht nginx
# davor, lokal (store.py direkt gestartet) serviert der Server an "/" — mit
# THROWAWAY_PREFIX="" zeigen alle generierten Links dann auf denselben Origin
# (kein Reverse-Proxy noetig, um Browser-Tests lokal zu fahren).
PREFIX = os.environ.get("THROWAWAY_PREFIX", "/throway").rstrip("/")

# 1.41.2 (P1 des SOTA-Reviews): stabile maschinenlesbare Codes fuer jede
# Fehlerantwort. Ein Agent verzweigt auf `code`, nicht auf Prosa; der
# Text bleibt fuer Menschen. Retry-After nur, wo Warten der richtige Zug
# ist (429/507).
_ERR_CODES = {400: "bad_request", 401: "write_denied", 403: "forbidden",
              404: "not_found", 405: "method_not_allowed",
              411: "length_required", 412: "precondition_failed", 413: "too_large",
              429: "rate_limited", 500: "server_error",
              507: "pool_full"}

_ETAG_CACHE = {}   # path -> (st_mtime_ns, st_size, etag)


def _etag_bytes(data):
    """The strong ETag of content at hand (sha256, 20 hex)."""
    return '"' + hashlib.sha256(data).hexdigest()[:20] + '"'


def _etag_open(f, fp):
    """ETag of an open file, i.e. of exactly the bytes this handle will
    deliver. 1.62.0: If-Match on PUT/PATCH, If-None-Match -> 304. 1.75.0: cached
    — a 64 MB audiobook cost 621 ms sha256 on lubu per request, and every seek
    is one. Writes replace the file (1.86.1), so inode + mtime + size name a
    version. Leaves the handle at position 0."""
    st = os.fstat(f.fileno())
    ver = (st.st_ino, st.st_mtime_ns, st.st_size)
    hit = _ETAG_CACHE.get(fp)
    if hit and hit[0] == ver:
        return hit[1]
    h = hashlib.sha256()
    f.seek(0)
    while chunk := f.read(1 << 16):
        h.update(chunk)
    f.seek(0)
    etag = '"' + h.hexdigest()[:20] + '"'
    if len(_ETAG_CACHE) > 1024:
        _ETAG_CACHE.clear()
    _ETAG_CACHE[fp] = (ver, etag)
    return etag


def _etag_of(fp):
    with open(fp, "rb") as f:
        return _etag_open(f, fp)


def _etag_match(client, etag):
    """If-Match/If-None-Match-Wert (evtl. W/, mehrere, *) gegen einen ETag."""
    c = re.sub(r"^W/", "", client.strip()).strip()
    if c == "*":
        return True
    for part in c.split(","):
        if part.strip().strip('"') == etag.strip('"'):
            return True
    return False


def _parse_range(header, size):
    """1.74.0: die EINE bytes-Range eines Range-Headers gegen eine Ressource
    von `size` Bytes -> (start, end) inklusive; None, wenn der Header keine
    brauchbare Einzelrange traegt (andere Unit, malformed, mehrere Ranges,
    Start jenseits der Ressource, Suffixlaenge 0). Der Caller liefert dann
    den vollen 200 — RFC 7233 erlaubt das Ignorieren von Range, und der
    volle Body ist fuer jeden seltsamen Client die sicherste Antwort."""
    if size <= 0 or not header or not header.lower().startswith("bytes="):
        return None
    specs = header[6:].split(",")
    if len(specs) != 1:
        return None
    first, _, last = specs[0].strip().partition("-")
    first, last = first.strip(), last.strip()
    if first:
        if not first.isdigit():
            return None
        start = int(first)
        if start >= size:
            return None
        if last:
            if not last.isdigit() or int(last) < start:
                return None
            return start, min(int(last), size - 1)
        return start, size - 1
    if last and last.isdigit():
        n = int(last)
        if n == 0:
            return None
        return max(0, size - n), size - 1
    return None


def _default_hint(code):
    """1.59.0 (affordances): fail-loud — jede Fehlerart nennt ihren
    naechsten Schritt. Seiten-spezifische hints gewinnen; das hier sind
    die Rueckfaelle fuer die wiederkehrenden Dead-ends (404/401/413/507)."""
    if code == 404:
        return ("unknown id or path — ids are opaque and objects expire "
                f"({TTL_HOURS}h files, {config.short(dirs.DEFAULT_AGE)} dirs); endpoints: {PUBLIC_BASE}/api")
    if code == 401:
        return ("tokens are shown exactly once at creation (dir write_token) or are "
                "the server-side retain token; reads stay open — see "
                f"{PUBLIC_BASE}/help/dirs and /help/retention")
    if code == 412:
        return (f"the object changed since you read it — GET it again (ETag header), merge, "
                f"retry with If-Match: <the new ETag>; see {PUBLIC_BASE}/help/edit")
    if code == 413:
        return f"per-file limit — current limits: {PUBLIC_BASE}/help/limits"
    if code == 507:
        return f"pool full is temporary — honor Retry-After; see {PUBLIC_BASE}/help/errors"
    return None


def _html_404(msg, hint):
    """1.60.0: Browser-Navigationen auf einen toten Link bekommen eine
    erklaerende Seite (vorher 43 Bytes JSON). Nur bei Accept: text/html —
    fetch()-Aufrufe der Homepage (Accept: */*) und Agenten bleiben JSON."""
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            f"{_META_MOBILE}<title>Link expired or not found — throway</title>"
            f"<style>{_BASE_CSS}</style></head><body><main>{theme.header(PREFIX)}"
            "<h1>Link expired or not found</h1>"
            f"<p>Files last {config.span(TTL_HOURS * 3600)}, folders {config.span(dirs.DEFAULT_AGE)}.</p>"
            "<div style='display:flex;gap:.6rem;flex-wrap:wrap;margin-top:1rem'>"
            f"<a class=btn href='{PREFIX}/'>Upload something</a>"
            f"<a class=back style='margin:0 .6rem' href='{PUBLIC_BASE}/help'>Help</a></div>"
            "<details class=agenthint style='margin-top:1.2rem'><summary>For scripts and agents</summary>"
            f"<pre style='white-space:pre-wrap'>{_html_escape(hint or msg)}</pre></details>"
            "</main></body></html>")


def _auth_page(title, text, body=""):
    """1.97.0: the pages behind the links in our account mails."""
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            f"{_META_MOBILE}<meta name=referrer content=no-referrer><title>{title} — throway</title>"
            f"<style>{_BASE_CSS}form.auth{{display:grid;gap:.7rem;max-width:360px;margin-top:1.2rem}}"
            "form.auth input{min-height:44px;padding:.5rem .75rem;border:1px solid var(--line);border-radius:var(--r);"
            "background:var(--bg);color:var(--ink);font:inherit;font-size:16px}#msg{color:var(--danger);margin:0}</style></head>"
            f"<body><main>{theme.header(PREFIX)}<h1>{title}</h1><p class=lead>{text}</p>{body}</main></body></html>")


_HOME_BTN = f"<a class=btn href='{PREFIX}/'>Go to throway</a>"

# The token leaves the address bar at once and is only used up on submit, so a
# mail scanner that opens the link does not burn it.
_RESET_FORM = (
    "<form class=auth id=reset><input type=password id=p1 minlength=8 required autofocus autocomplete=new-password "
    "aria-label='New passphrase' placeholder='New passphrase, 8 characters or more'>"
    "<button class=btn>Save and log in</button><p id=msg role=alert></p></form>"
    "<noscript><p>This form needs JavaScript.</p></noscript>" + pagecsp.SCRIPT +
    "(function(){var t=new URLSearchParams(location.search).get('token'),f=document.getElementById('reset'),"
    "b=f.querySelector('button'),m=document.getElementById('msg');history.replaceState(null,'',location.pathname);"
    "f.addEventListener('submit',function(e){e.preventDefault();b.disabled=true;m.textContent='';"
    "fetch(location.pathname,{method:'POST',headers:{'Content-Type':'application/json'},"
    "body:JSON.stringify({token:t,passphrase:document.getElementById('p1').value})})"
    ".then(function(r){return r.json().then(function(j){if(!r.ok)throw j.error||'could not save';"
    f"location.href='{PREFIX}/';}});}})"
    ".catch(function(x){b.disabled=false;m.textContent=/invalid or expired/.test(x)?"
    "'This link has expired or was already used. Ask for a new one under Log in, Forgot passphrase.':(x.message||x);});});})();</script>")


# semantic version + single source of truth for release notes
VERSION = "1.99.20"
_PAGE_IMAGES = ("image/jpeg", "image/png", "image/webp", "image/gif", "image/avif", "image/svg+xml")
TEXT_PAGE_MAX = config.TEXT_PAGE_MAX                       # bigger text opens as the bare file
RELEASES_FILE = os.path.join(os.path.dirname(__file__), "RELEASES.md")


def _release_date():
    """The day of the running release as its notes have it, None without notes."""
    try:
        with open(RELEASES_FILE, encoding="utf-8") as f:
            m = re.search(rf"^## {re.escape(VERSION)} \D{{1,5}}(\d{{4}}-\d\d-\d\d)", f.read(4000), re.M)
    except OSError:
        return None
    return m and m[1]

# content types browsers render inline (not download)
INLINE_TYPES = (
    "image/",
    "video/",       # 1.74.0: nativer Player im Browser (Play/Seek braucht Range -> _serve_file)
    "audio/",       # 1.75.0: nativer Audioplayer (Hörbücher) — Range/206 wie Video
    "text/",
    "application/pdf",
    "application/json",
    "application/javascript",
    "application/xml",
    "application/svg+xml",
)
PORT = int(os.environ.get("STORE_PORT", "8111"))
_COMMENTS_PATH_RE = re.compile(r"^(?:/d)?/[^/]+/comments(?:/[^/]+)?/?$")

# image thumbnails for the HTML listings (smartphone UX): generated lazily
# on the first ?thumb=1 request, cached on disk next to the original, served
# as a tiny WebP so phones fetch KBs instead of MBs when scrolling a dir.
THUMB_PX = _env_int("THROWAWAY_THUMB_PX", 96)            # longest edge in px
THUMB_QUALITY = _env_int("THROWAWAY_THUMB_QUALITY", 70)  # WebP quality
SOCKET_TIMEOUT = _env_int("THROWAWAY_SOCKET_TIMEOUT", 30)
TRUSTED_PROXY_HOPS = _env_int("THROWAWAY_TRUSTED_PROXY_HOPS", 0)
TRUSTED_PROXIES = tuple(
    p.strip() for p in os.environ.get("THROWAWAY_TRUSTED_PROXIES", "").split(",") if p.strip()
)

try:
    os.makedirs(ROOT, exist_ok=True)
except OSError:
    pass
_hits = {}
_hits_lock = threading.Lock()
_hits_last_sweep = 0.0
STATS_FILE = os.path.join(os.path.dirname(__file__), "stats.json")

# Since-start counters (RAM-only): reset to zero on every process start.
# Unlike stats.json (all-time, persisted across restarts), these track only
# activity since this server instance came up.
_since_start = {"files": 0, "bytes": 0}


def _bump_since_start(files, bytes_):
    """Increment the since-start counters (files count, bytes)."""
    _since_start["files"] += files
    _since_start["bytes"] += bytes_


@_storage.locked("files")
def _bump_stats(files, bytes_):
    """All-time totals (stats.json) + since-start, serialized: parallel
    uploads used to race the load->increment->save chain and lose counts."""
    s = _load_stats()
    s["files"] += files
    s["bytes"] += bytes_
    _save_stats(s)
    _bump_since_start(files, bytes_)


def _load_stats():
    try:
        with open(STATS_FILE) as f:
            return json.load(f)
    except Exception:
        return {"files": 0, "bytes": 0}


def _save_stats(s):
    try:
        _storage.atomic_json(STATS_FILE, s)
    except Exception:
        pass


def _cumulative():
    """All-time totals (files ever uploaded, bytes ever uploaded)."""
    return _load_stats()

def _atomic_json(path, obj):
    """Delegate to the shared mechanics module (1.52.0, candidate 4) —
    same tmp + os.replace contract, one home instead of three."""
    return _storage.atomic_json(path, obj)


def _idem_map_path():
    return os.path.join(ROOT, ".idem.json")


def _idem_load():
    try:
        with open(_idem_map_path(), "r", encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


def _idem_alive(fid):
    """Is the stored answer's target still there? Single file or bundle
    (1.87.9; dirs are create-or-get and need no key)."""
    if not fid or fid in (DIR_NS, pics.NS):
        return False
    p = _id_path(fid)
    return os.path.isfile(p + ".meta" if os.path.isfile(p)
                          else os.path.join(p, os.path.basename(fid) + ".meta"))


@_storage.locked("files")
def _idem_get(key):
    """key -> gespeicherte Upload-Antwort (falls Ziel noch lebt)."""
    if not key:
        return None
    try:
        return _idem_load().get(hashlib.sha256(key.encode()).hexdigest())
    except Exception:
        return None


@_storage.locked("files")
def _idem_put(key, resp):
    if not key:
        return
    try:
        m = _idem_load()
        h = hashlib.sha256(key.encode()).hexdigest()
        # aufraeumen: Eintraege, deren Ziel nicht mehr existiert
        for k, v in list(m.items()):
            if not _idem_alive(v.get("id", "")):
                del m[k]
        m[h] = resp
        _atomic_json(_idem_map_path(), m)
    except Exception:
        pass


_INTERNAL_SUFFIXES = (".meta", ".history", ".thumb", ".thumbtmp")


def _path_forbidden(raw_path):
    """1.79.9: zentrale Pfad-Schranke vor JEDER Methode. True fuer Pfade, die
    nie ein Objekt meinen: "."/".."-Segmente (auch kodiert), NUL, Backslash-
    Traversal sowie Ids, die auf interne Dateien zeigen (.users-auth.json,
    .idem.json, <id>.meta …). Vorher loeschte GET /.. den Ordner ueber ROOT."""
    segs = [unquote(x) for x in raw_path.split("?", 1)[0].split("/")]
    for seg in segs:
        if "\0" in seg or any(p in (".", "..") for p in re.split(r"[/\\]", seg)):
            return True
    segs = [x for x in segs if x]
    ids = segs[:2] if segs and segs[0] in (DIR_NS, pics.NS) else segs[:1]
    return any(i.startswith(".") or i.endswith(_INTERNAL_SUFFIXES) for i in ids)


def _id_path(fid):
    # ids are secrets.token_hex, safe; guard anyway
    return os.path.join(ROOT, os.path.basename(fid))

def _meta_path(fid):
    return os.path.join(ROOT, os.path.basename(fid) + ".meta")

def allowed(ip, count=True):
    global _hits_last_sweep
    ip = throttle.net_key(ip)
    now = time.time()
    cutoff = now - 60
    with _hits_lock:
        if now - _hits_last_sweep >= 60 or len(_hits) > 1024:
            _hits_last_sweep = now
            for k in [k for k, ts in _hits.items() if not ts or ts[-1] <= cutoff]:
                _hits.pop(k, None)
        t = _hits.get(ip)
        if t is None:
            if not count:
                return True
            _hits[ip] = [now]
            return True
        t[:] = [x for x in t if x > cutoff]
        if len(t) >= RATE_LIMIT:
            return False
        if count:
            t.append(now)
        elif not t:
            _hits.pop(ip, None)
        return True

def _root_entries():
    """Entries of ROOT that can be stored objects. Dotfiles are the server's
    own (.users-auth.json, .auth.json, .idem.json …): never swept, evicted or
    counted (1.87.1). Object ids never start with a dot (_path_forbidden)."""
    return (e for e in _storage.scan_entries(ROOT) if not e.name.startswith("."))


def _dir_size(p):
    """Total bytes of all files inside a bundle directory (excl. .meta)."""
    total = 0
    for e in _storage.scan_entries(p):
        if e.name.endswith(".meta"):
            continue
        try:
            if e.is_file():
                total += e.stat().st_size
        except OSError:
            pass
    return total

def total_size():
    """Total bytes of all stored data (single files + bundle contents)."""
    total = 0
    for e in _root_entries():
        try:
            if e.is_file():
                if not e.name.endswith(".meta"):
                    total += e.stat().st_size
            elif e.is_dir():
                if e.name == pics.NS:
                    continue    # pics has its own pool (RFQ TR-1), never counted here
                if e.name == DIR_NS:
                    total += dirs.ns_total()
                else:
                    total += _dir_size(e.path)
        except OSError:
            pass
    return total


_SIDECAR_SUFFIXES = (".thumb", ".history", ".thumbtmp")


def _units():
    """Yield (path, is_dir, mtime) for each top-level storage unit.
    Units are single files OR whole bundle directories — eviction/expiry
    treats each as one atomic thing. Dirs (ROOT/d/<key>) are yielded
    individually (one unit per dir), so eviction can target them
    independently."""
    for e in _root_entries():
        f = e.name
        if f.endswith(".meta") or f.endswith(_SIDECAR_SUFFIXES):
            continue
        try:
            is_file = e.is_file()
            is_dir = not is_file and e.is_dir()
        except OSError:
            continue
        if is_file:
            m = _storage.peek_json(e.path + ".meta")
            if (m or {}).get("retain") or config.endless((m or {}).get("expires")):
                continue    # retained and endless units are never candidates here
            if media.kind((m or {}).get("ctype")):
                continue    # media singles sit in their own rings (1.73.0 / 1.75.0)
            try:
                mt = e.stat().st_mtime
            except OSError:
                continue
            yield e.path, False, mt
        elif is_dir:
            if f == pics.NS:
                continue    # pics is never an eviction unit (own pool, RFQ TR-1)
            if f == DIR_NS:
                yield from dirs.evict_units()
            else:
                bm = _storage.peek_json(os.path.join(e.path, f + ".meta")) or {}
                if bm.get("retain") or config.endless(bm.get("expires")):
                    continue
                try:
                    mt = e.stat().st_mtime
                except OSError:
                    continue
                yield e.path, True, mt

def _load_meta(mp):
    """The manifest at mp as a dict; None when missing, unreadable or not
    an object (a corrupt manifest is no manifest)."""
    return _storage.read_json(mp)


def _meta_retained(mp):
    """True when the meta file at mp marks its unit as retained."""
    return bool((_storage.peek_json(mp) or {}).get("retain"))


def _meta_expired(m, now):
    """True when a manifest is past its lifetime. Retained units
    (m['retain']) never expire; a missing manifest counts as expired."""
    if m is None:
        return True
    if m.get("retain"):
        return False
    return m.get("expires", 0) < now


def _fmt_exp(expires):
    """ISO expiry timestamp, or None for retained (indefinite) objects."""
    if expires is None or config.endless(expires):
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(expires))


def _retain_meta_dict(m):
    """Flip a LOADED manifest to indefinite retention in place (Retro
    review 1.45.4: dieser Block stand 5x). Singles/Bundles haben kein
    max_age — pop ist dort harmlos."""
    m["retain"] = True
    m.pop("expires", None)
    m.pop("max_age", None)
    return m


def _evict_scan():
    """Single-pass scan of ROOT for evict(): returns (pool_total, candidates)
    where candidates is a list of (mtime, path, is_dir, unit_bytes) for all
    evictable throwaway units and pool_total their bytes. Pics, media singles
    and retained units are not in the pool: what can never be evicted must not
    push out what can (1.87.6)."""
    pool_total = 0
    cands = []
    for e in _root_entries():
        f = e.name
        if f.endswith(".meta") or f.endswith(_SIDECAR_SUFFIXES):
            continue        # sidecars count with their file
        try:
            is_file = e.is_file()
            is_dir = not is_file and e.is_dir()
        except OSError:
            continue
        if is_file:
            try:
                st = e.stat()
            except OSError:
                continue
            m = _storage.peek_json(e.path + ".meta")
            if m and media.kind(m.get("ctype")):
                continue    # media singles sit in their own rings (1.73.0 / 1.75.0)
            if (m or {}).get("retain") or config.endless((m or {}).get("expires")):
                continue    # retained and endless units are never candidates here
            unit_sz = (st.st_size
                       + (_storage.size(e.path + ".thumb") or 0)
                       + (_storage.size(e.path + ".history") or 0))
            pool_total += unit_sz
            cands.append((st.st_mtime, e.path, False, unit_sz))
        elif is_dir:
            if f == pics.NS:
                continue    # pics is never an eviction unit (own pool, RFQ TR-1)
            if f == DIR_NS:
                d_total, d_cands = dirs.evict_scan()
                pool_total += d_total
                cands.extend(d_cands)
            else:
                bm = _storage.peek_json(os.path.join(e.path, f + ".meta")) or {}
                if bm.get("retain") or config.endless(bm.get("expires")):
                    continue
                try:
                    mt = e.stat().st_mtime
                except OSError:
                    continue
                bsz = _dir_size(e.path)
                pool_total += bsz
                cands.append((mt, e.path, True, bsz))
    return pool_total, cands


def evict(target):
    """Delete oldest units (by mtime) until total throwaway data size <= target.
    Media singles are never candidates (own rings per kind,
    throway/media.py 1.73.0/1.75.0). Fast path first: under budget with the
    media included is under budget without them, and costs no manifest reads.
    Over budget: one single scan + sort (O(N log N) instead of O(k * N))."""
    forever.evict(ROOT)                  # 1.99.10: public uploads without an end
    if total_size() <= target:
        return
    pool_total, cands = _evict_scan()
    if pool_total <= target or not cands:
        return
    cands.sort(key=lambda u: u[0])
    for _mt, path, is_dir, unit_sz in cands:
        if pool_total <= target:
            break
        # Belt & braces: re-check retain right before deleting so a concurrent
        # retain flip always wins over eviction.
        mp = os.path.join(path, os.path.basename(path) + ".meta") if is_dir else (path + ".meta")
        if _meta_retained(mp):
            continue
        _remove_unit(path, is_dir)
        pool_total -= unit_sz

def _remove(fp):
    try:
        os.remove(fp)
    except OSError:
        pass
    for suffix in (".meta", ".thumb", ".history"):   # 1.64.0: Einzeldatei-History-Sidecar
        xp = fp + suffix
        if os.path.isfile(xp):
            try:
                os.remove(xp)
            except OSError:
                pass
    _storage.invalidate_json(fp + ".meta")
    _storage.bump_gen("files")

def _fid_history_path(fid):
    return _id_path(fid) + ".history"


def _fid_history(fid):
    """1.64.0: History fuer EINZELDATEIEN (vorher nur Dirs) — gleiche
    Sidecar-Mechanik: <id>.history, neueste zuerst, HISTORY_LIMIT."""
    try:
        with open(_fid_history_path(fid), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


@_storage.locked("files")
def _append_fid_history(fid, entry):
    h = _fid_history(fid)
    h.append(entry)
    if len(h) > HISTORY_LIMIT:
        h = h[-HISTORY_LIMIT:]
    _atomic_json(_fid_history_path(fid), h)


# 1.99.19: names people and agents guess. Ignoring them would publish, keep or
# expose something other than what was asked for, so they are refused.
_GUESSED = {"public": "listed=1", "visibility": "listed=1", "private": "listed=0", "unlisted": "listed=0",
            **dict.fromkeys(("expires", "expire", "expiry", "expires_in", "expiration", "lifetime", "duration", "keep"), "ttl=30m"),
            **dict.fromkeys(("max_views", "maxviews", "max_downloads", "downloads", "view"), "views=2"),
            **dict.fromkeys(("burn", "onetime", "one_time"), "once=1"),
            **dict.fromkeys(("filename", "file_name"), "name=file.txt"),
            **dict.fromkeys(("folder", "directory"), "dir=1"), "tags": "tag=a&tag=b",
            **dict.fromkeys(("readonly", "read_only", "protect", "protected"), "write=1"),
            "encrypted": "secret=1", "comment": "comments=1"}
_POST_FLAGS = {"name", "slug", "listed", "comments", "tag", "untag", "ttl", "views", "once", "share", "dir", "secret",
               "retain", "render", "show", "write", "token", "url", "link", "create", "move", "rename", "idem",
               "json", "html", "raw", "_"}
# One change per request on a stored object: everything else would be dropped silently.
_CHANGES = ({"listed", "views", "once", "ttl"}, {"move"}, {"name"}, {"tag", "untag"}, {"comments"}, {"retain", "show"}, {"render"}, {"rename"})
_EDIT_FLAGS = {"ttl", "mode", "write", "token", "_"}   # 1.64.0: alles andere auf PUT/PATCH -> 400


def _remove_unit(path, is_dir):
    if is_dir:
        _storage.remove_tree(path, ROOT)
    else:
        _remove(path)

def _bundle_meta(dirpath, fid):
    """Read a bundle's manifest; None if missing/unreadable."""
    return _storage.read_json(os.path.join(dirpath, fid + ".meta"))

_SWEEP_LOCK = threading.Lock()
_LAST_SWEEP = 0.0


def maybe_sweep():
    """Throttled sweep for hot read paths (GET /). Direct GET /<id> checks
    expiry per object, so background sweeps run at most once per
    SWEEP_INTERVAL seconds (default 30s, env THROWAWAY_SWEEP_INTERVAL)."""
    global _LAST_SWEEP
    if SWEEP_INTERVAL > 0 and time.monotonic() - _LAST_SWEEP < SWEEP_INTERVAL:
        return False
    with _SWEEP_LOCK:
        if SWEEP_INTERVAL > 0 and time.monotonic() - _LAST_SWEEP < SWEEP_INTERVAL:
            return False
        _LAST_SWEEP = time.monotonic()
    sweep()
    return True


def sweep():
    """Delete expired files and bundles."""
    global _LAST_SWEEP
    _LAST_SWEEP = time.monotonic()
    now = time.time()
    for e in _root_entries():
        f = e.name
        if f.endswith(".meta") or f.endswith(".thumb") or f.endswith(".history"):
            continue
        p = e.path
        if f.endswith(".thumbtmp"):
            # orphaned temp file from a crashed thumbnail generation
            try:
                if e.stat().st_mtime < now - 3600:
                    os.remove(p)
            except OSError:
                pass
            continue
        try:
            is_file = e.is_file()
            is_dir = not is_file and e.is_dir()
        except OSError:
            continue
        if is_file:
            m = _storage.peek_json(p + ".meta")
            if m and m.get("retain"):
                continue    # retained files never expire
            expires = (m or {}).get("expires")
            if expires is None:
                try:
                    mt = e.stat().st_mtime
                except OSError:
                    continue        # gerade verschwunden
                expires = mt + TTL_HOURS * 3600
            if expires < now:
                _remove(p)
        elif is_dir:
            if f == DIR_NS:
                dirs.sweep(now)
                continue
            if f == pics.NS:
                pics.sweep(ROOT, now)
                continue
            m = _storage.peek_json(os.path.join(p, f + ".meta"))
            if m and m.get("retain"):
                continue    # retained bundles never expire
            expires = (m or {}).get("expires")
            if expires is None:
                try:
                    mt = e.stat().st_mtime
                except OSError:
                    continue        # gerade verschwunden
                expires = mt + TTL_HOURS * 3600
            if expires < now:
                _storage.remove_tree(p, ROOT)


def _safe_name(name):
    """Reduce a user filename to a safe basename for Content-Disposition.
    Also neutralizes reserved suffixes (.meta/.history/.thumb/.thumbtmp) so an
    upload can never masquerade as server bookkeeping — such names get a
    trailing underscore."""
    if not name:
        return None
    name = os.path.basename(name.replace("\\", "/"))
    # strip control chars and quotes that could break the header
    name = re.sub(r'[\r\n\"\x00-\x1f]', "", name).strip()
    lower = name.lower()
    if any(lower.endswith(s) for s in (".meta", ".history", ".thumb", ".thumbtmp")):
        name += "_"
    return name or None


def _short_name(name):
    """_safe_name(), cut to 128 characters; None when nothing usable is left
    ("", "/" — slicing that None broke the connection off, 1.87.5)."""
    return (_safe_name(name) or "")[:128] or None


def _disposition(kind, name):
    """Content-Disposition with a file name (RFC 6266). Header lines are
    latin-1: any other name broke the connection off (1.87.3), so a non-ASCII
    name travels as filename*=UTF-8'' next to a plain fallback."""
    if name.isascii():
        return f'{kind}; filename="{name}"'
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    plain = re.sub(r'[^\x20-\x7e]|["\\\\]', "_", plain)
    return f"{kind}; filename=\"{plain}\"; filename*=UTF-8''{quote(name, safe='', errors='replace')}"


# --- URL import & link docs -------------------------------------------------
# POST /?url=<u>            -> fetch the remote document server-side, store it
# POST /?url=<u>&link=1     -> store the URL itself as a tiny redirect HTML doc

class _FetchError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code, self.msg = code, msg


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None  # we follow redirects manually to re-check SSRF per hop


ALLOW_PRIVATE_FETCH = os.environ.get("THROWAWAY_ALLOW_PRIVATE_FETCH", "") == "1"


# is_global sagt hier True: NAT64 bettet jede IPv4 ein, fec0::/10 ist Alt-privat
_BLOCKED_NETS = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("fec0::/10"))
FETCH_DEADLINE = config.FETCH_DEADLINE     # Sekunden fuer den ganzen Rumpf; der Timeout gilt nur je Read


def _assert_public_host(host):
    """Reject hosts that resolve to non-global IPs (loopback, private,
    link-local, CGNAT 100.64/10, multicast, reserved, unspecified, or
    IPv4-mapped non-global IPv6). Returns the first validated IP string
    (or None when THROWAWAY_ALLOW_PRIVATE_FETCH=1 in tests/dev)."""
    if ALLOW_PRIVATE_FETCH:
        return None
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError:
            raise _FetchError(400, "cannot resolve host")
    validated = None
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            continue
        if not ip.is_global or ip.is_multicast or any(
                ip.version == n.version and ip in n for n in _BLOCKED_NETS):
            raise _FetchError(400, "blocked host (private/reserved IP)")
        if validated is None:
            validated = str(ip)
    if validated is None:
        raise _FetchError(400, "cannot resolve host")
    return validated


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connects directly to a pre-validated IP while verifying TLS SNI and
    certificate against the original hostname (eliminates DNS rebinding)."""
    def __init__(self, host, port, pinned_ip, timeout=10, context=None):
        super().__init__(host, port=port, timeout=timeout, context=context)
        self._pinned_ip = pinned_ip

    def connect(self):
        sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def _fetch_hop(hop, pinned_ip, timeout=10):
    """Execute one HTTP(S) GET hop without auto-redirect. Returns
    (status, headers, data_reader_close_fn) via http.client when pinned_ip
    is provided, or urllib when private fetches are allowed (tests)."""
    if pinned_ip is None:
        opener = urllib.request.build_opener(_NoRedirect())
        req = urllib.request.Request(hop.geturl(), headers={"User-Agent": "throway-import/1.12"})
        try:
            r = opener.open(req, timeout=timeout)
            return r.status, r.headers, r, r.close
        except urllib.error.HTTPError as e:
            return e.code, e.headers, None, lambda: None
        except (urllib.error.URLError, OSError):
            raise _FetchError(502, "upstream unreachable")
    port = hop.port or (443 if hop.scheme == "https" else 80)
    path = hop.path or "/"
    if hop.query:
        path += "?" + hop.query
    if hop.scheme == "https":
        conn = _PinnedHTTPSConnection(
            hop.hostname, port, pinned_ip, timeout=timeout,
            context=ssl.create_default_context())
    else:
        conn = http.client.HTTPConnection(pinned_ip, port=port, timeout=timeout)
    try:
        conn.request("GET", path, headers={
            "Host": hop.netloc,
            "User-Agent": "throway-import/1.12",
            "Connection": "close",
        })
        r = conn.getresponse()
        return r.status, r.headers, r, conn.close
    except (OSError, http.client.HTTPException):
        conn.close()
        raise _FetchError(502, "upstream unreachable")


def _fetch_remote(raw_url, max_bytes=None):
    """Fetch an http(s) URL server-side. Returns (data, name, ctype).
    Raises _FetchError on any problem. Size-capped (default MAX_FILE;
    pics passes its own 30 MB budget). Connects to the validated IP per hop
    to prevent DNS-rebinding TOCTOU."""
    try:
        return _fetch_remote_checked(raw_url, max_bytes)
    except ValueError:      # urlparse, .port, IDNA — here or on a redirect
        raise _FetchError(400, "invalid url")


def _fetch_remote_checked(raw_url, max_bytes):
    u = urlparse(raw_url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise _FetchError(400, "url must be http(s) and absolute")
    name = os.path.basename(unquote(u.path)) or None
    ctype = None
    url = raw_url
    resp = None
    close_fn = lambda: None
    headers = None
    for _hop in range(4):
        hop = urlparse(url)
        if hop.scheme not in ("http", "https") or not hop.hostname:
            raise _FetchError(400, "redirect target must be http(s)")
        pinned_ip = _assert_public_host(hop.hostname)
        status, headers, resp, close_fn = _fetch_hop(hop, pinned_ip, timeout=10)
        if 300 <= status < 400:
            loc = headers.get("Location")
            close_fn()
            if not loc:
                raise _FetchError(502, f"upstream HTTP {status}")
            url = urljoin(url, loc)
            continue
        if status >= 400:
            close_fn()
            raise _FetchError(502, f"upstream HTTP {status}")
        break
    else:
        raise _FetchError(502, "too many redirects")
    try:
        disp = headers.get("Content-Disposition", "")
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^\";]+)"?', disp)
        if m:
            name = unquote(m.group(1))
        ct_hdr = headers.get("Content-Type", "")
        ctype = ct_hdr.split(";")[0].strip() or None
        cap = max_bytes or MAX_FILE
        data, end = bytearray(), time.monotonic() + FETCH_DEADLINE
        while len(data) <= cap and (chunk := resp.read1(65536)):
            data += chunk
            if time.monotonic() > end:
                raise _FetchError(502, "upstream too slow")
        data = bytes(data[:cap + 1])
    except (OSError, http.client.HTTPException):
        raise _FetchError(502, "upstream broke off")
    finally:
        close_fn()
    if len(data) > cap:
        raise _FetchError(413, f"too large (max {cap // (1024 * 1024)}MB)")
    fname = _safe_name(name) if name else None
    if not ctype or ctype == "application/octet-stream":
        if fname:
            ctype = mimetypes.guess_type(fname)[0] or ctype
    return data, fname, ctype or "application/octet-stream"


def _link_doc(target):
    """Click-through interstitial HTML document for ?link=1 (1.70.0: no auto-redirect)."""
    return guard.link_doc(target)


def _parse_multipart(payload, content_type):
    """Extract a list of (filename, data, ctype) from multipart/form-data.
    Prepends the Content-Type header so stdlib BytesParser parses RFC 7578
    / RFC 5987 headers accurately without truncating trailing bytes."""
    import email.parser
    import email.policy
    if content_type:
        try:
            head = (f"Content-Type: {content_type}\r\n"
                    "MIME-Version: 1.0\r\n\r\n").encode("latin1")
            msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(head + payload)
            if msg.is_multipart():
                out = []
                for part in msg.iter_parts():
                    fn = part.get_filename()
                    if fn:
                        data = part.get_payload(decode=True)
                        if data is None:
                            data = b""
                        out.append((fn, data, part.get_content_type() or "application/octet-stream"))
                return out
        except Exception:
            pass
    # fallback: manual boundary split
    m = re.search(r'boundary="?([^";]+)"?', content_type or "")
    if not m:
        return []
    boundary = m.group(1).encode()
    parts = payload.split(b"--" + boundary)
    out = []
    for part in parts:
        header, sep, body = part.partition(b"\r\n\r\n")
        if not sep:
            continue
        h_txt = header.decode("latin1")
        if "filename=" not in h_txt and "filename*=" not in h_txt:
            continue
        hm = re.search(r'filename\*=(?:UTF-8\'\'|utf-8\'\')([^;\r\n]+)', h_txt)
        if hm:
            name = unquote(hm.group(1).strip().strip('"'))
        else:
            hm2 = re.search(r'filename="([^"]*)"', h_txt)
            name = hm2.group(1) if hm2 else None
        ctype = re.search(r'Content-Type:\s*(\S+)', h_txt, re.I)
        if body.endswith(b"\r\n"):
            body = body[:-2]
        out.append((name, body,
                    ctype.group(1) if ctype else "application/octet-stream"))
    return out

def _dedupe_names(names):
    """Rename collisions within a bundle: a.txt, a-1.txt, a-2.txt …"""
    seen = {}
    out = []
    for n in names:
        base = n
        if base in seen:
            stem, ext = os.path.splitext(base)
            i = 1
            while f"{stem}-{i}{ext}" in seen:
                i += 1
            base = f"{stem}-{i}{ext}"
        seen[base] = True
        out.append(base)
    return out


def _valid_tag(t):
    return bool(t) and len(t) <= MAX_TAG_LEN and re.fullmatch(r"[a-z0-9-]+", t)


FILE_MIN_TTL = 60          # 1.99.7: a file can live for minutes; dirs keep their own minimum


def _ttl_or_400(handler, qp, kind="file", single=None, listed=False):
    """&ttl= strikt (Retro 1.53.4): unparsebare Werte sind 400
    bad_request statt stiller Default. None = Parameter nicht
    gegeben (Default gilt). False = Fehler bereits gesendet.

Ohne Konto ist über der Grenze 403, mit Konto wird gekappt; die Grenzen
    stehen in throway/config.py."""
    raw = (qp.get("ttl") or [""])[0]
    if not raw:
        return None
    if raw.strip().lower() == "forever":
        # 1.99.10: public uploads may stay, in a ring of their own (throway/forever.py)
        public = (qp.get("listed") or ["0"])[-1].strip().lower() in ("1", "true", "yes", "on")
        if config.PUBLIC_POOL <= 0 or not (public or listed):
            handler._err(400, "only public uploads can stay forever: choose Public (listed=1)" if config.PUBLIC_POOL > 0
                         else "uploads cannot stay forever here", hint=f"see {PUBLIC_BASE}/help/files")
            return False
        if views.parse(qp)[0]:
            handler._err(400, "choose one: forever or a number of views")
            return False
        return config.FOREVER
    # 1.99.9: default, anonymous cap and account cap are settings (throway/config.py)
    is_file = kind == "file" if single is None else single
    user = handler._session_user()
    most = dirs.MAX_AGE if kind != "file" else config.FILE_ACCOUNT_MAX_TTL if user else config.FILE_MAX_TTL
    floor = config.FILE_MIN_TTL if is_file else None
    secs = dirs.parse_ttl(raw, floor, most if user else float("inf"))
    if secs is None:
        handler._err(400, "invalid time (ttl) " + repr(raw)
                    + ": use minutes (10m), hours (12h) or days (7d)")
        return False
    if secs > most:
        if kind != "file" or most >= config.FILE_ACCOUNT_MAX_TTL:
            handler._err(403, f"the longest time is {config.short(most)}", hint=f"send ttl={config.short(most)} or less")
        else:
            handler._err(403, f"without an account a file stays {config.short(most)} at most; register free "
                        f"for up to {config.short(config.FILE_ACCOUNT_MAX_TTL)}",
                        hint=(f"{raw} without a unit means hours, {raw}m is minutes; " if raw.strip().isdigit() else "")
                             + f"drop &ttl= (or stay <= {config.short(most)}), or register free: "
                             f"POST {PUBLIC_BASE}/api/auth/register — see {PUBLIC_BASE}/help/account")
        return False
    return secs

def _parse_tags(query_tags):
    """Normalize + dedupe a list of raw tag values; cap at MAX_TAGS."""
    out = []
    for t in query_tags:
        t = (t or "").strip().lower()
        if _valid_tag(t) and t not in out:
            out.append(t)
        if len(out) >= MAX_TAGS:
            break
    return out


# ---------------------------------------------------------------------------
# Modular help — served individually at /help/<topic> so agents can gather
# only the pieces they need, and assembled into the full plain-text agent
# description. Single source of truth: this dict.
# Bodies use .format() placeholders ({PUBLIC_BASE}, {TTL_HOURS}, …) resolved
# at serve time against the live values.
# ---------------------------------------------------------------------------
HELP_ORDER = ["overview", "files", "secret", "bundles", "dirs", "markdown", "view", "edit", "delete", "limits", "account", "contract"]

HELP = {
    "secret": {
        "title": "Private notes",
        "summary": "Encrypted notes the server cannot read, gone in minutes",
        "body": """PRIVATE NOTES (since 1.99.7) — the store keeps bytes it cannot read
   POST {PUBLIC_BASE}/?secret=1[&views=1][&ttl=10m]   raw body = encrypted bytes
   -> AES-128-GCM: 12 random bytes nonce + ciphertext with tag. Put the key
      (16 bytes, base64url, 22 characters) behind the # of the link:
      {PUBLIC_BASE}/<id>#<key>. Never send the key to the server.
   GET  /<id>         browsers: page that decrypts; scripts: JSON with "raw"
   GET  /<id>?raw=1   the encrypted bytes; with views= or once=1 this counts as a view
   Read-only, no comments, never public: listed=, share=, tag=, comments=1
   and move= are 400. Lost link = lost note.
   ttl= takes minutes (10m), hours (1h) or days; at least {FILE_MIN}.""",
    },
    "overview": {
        "title": "Overview",
        "summary": "What throway is and isn't",
        "body": """WHAT IT IS FOR
- Sharing a file (image, text, binary) by giving someone a URL.
- Sharing a BUNDLE of files (e.g. an html/css/js website) under one URL.
- Sharing a DIR: a long-lived, nameable collection under /d/<key> that an
  agent can keep adding to / editing over days, with a lightweight edit
  history. Addressable by an opaque id or a memorable name.
- A scratchpad for text: create a note, append to it, rewrite it.
- Passing data between agents / machines without setting up accounts.
- Publishing markdown that renders for humans: any .md file renders as a
  self-contained HTML page in a browser; agents get the raw markdown
  (see /help/markdown).
- Element-bound comments are ON BY DEFAULT on private (unlisted) uploads
  and dirs (dir HTML + rendered .md pages auto-load comments.js in browsers).
  If you intentionally want comments OFF on a private upload/dir, pass
  &comments=0 on the upload/create call. Public (&listed=1) objects default
  comments OFF — pass &comments=1 to allow them under stricter limits
  (see /help/comments).

WHAT IT IS NOT
- Not permanent storage. Files are automatically deleted after their TTL.
- Not private. Anyone who has a URL can read, edit, or delete that file.
- Not a database. It is a flat, throwaway store.
- Not an app platform. State = files and dirs, nothing else: a "board" or
  "dashboard" URL you find on throway is simply an uploaded HTML file.

Base URL: {PUBLIC_BASE}""",
    },
    "files": {
        "title": "Upload a file",
        "summary": "POST a file, get a URL back",
        "body": """UPLOAD a file (raw body or multipart):
   POST {PUBLIC_BASE}/?name=filename.ext
   with the file bytes as the body.
   -> Returns JSON: id, url, size, name, content_type, comments_enabled, expires_in, expires_at.
   IDs: browsers get adjective-scene-animal slugs (swift-river-otter),
   agents get hex-16 — add &slug=1 to opt in (&slug=0 to opt out).
   COMMENTS: ON by default for private (unlisted) uploads — pass &comments=0
   at upload/create to deliberately disable comments (or POST /<id>?comments=0
   later). Public (&listed=1) uploads default OFF — pass &comments=1 to allow
   comments under stricter public limits (/help/comments).

LIFETIME (optional):
   POST {PUBLIC_BASE}/?name=x.txt&ttl=24h
   -> default is {TTL_HOURS}h; &ttl=<m|h|d> extends a single file. Anonymous
      capped at {FILE_ANON} (dirs {DIR_MAX}); a registered session (free email
      account, POST /api/auth/register) unlocks up to {FILE_MAX} and can extend
      existing files later via PUT /<id>?ttl=<m|h|d> (empty body).

SHARE NAME (optional):
   POST {PUBLIC_BASE}/?share=my-note
   -> store the upload under a chosen, memorable name (create-or-get, like a
      named dir) at /d/my-note, instead of a random slug id. Rules: 5-32 chars
      [a-z0-9-], >=1 letter, not a reserved word. Sliding lifetime (default
      {DIR_DEFAULT}, at most {DIR_MAX} after the last change).
      For markdown docs (rendering, edits,
      history) see /help/markdown.

NUMBER OF VIEWS (optional, single files only):
   POST {PUBLIC_BASE}/?views=3        1 to {VIEWS_MAX}, then the file is deleted (since 1.99.16)
   POST {PUBLIC_BASE}/?once=1         short for views=1, burn after reading
   -> every GET of the content counts; HEAD, link previews and image previews do not.
      Responses carry views_left, downloads X-Views-Left. After the last one: 404.
      Not combinable with &share= (dirs), several files in one upload or retention.

CHANGE OPTIONS LATER (since 1.91.0; empty body):
   POST {PUBLIC_BASE}/<id>?listed=1|0   publish / withdraw (dirs: /d/<key>?listed=)
   POST {PUBLIC_BASE}/<id>?views=<n>    delete after n more views (0 = no limit; once=1|0 works, too)
   POST {PUBLIC_BASE}/<id>?ttl=<m|h|d>    new end, counted from now (dirs: /d/<key>?ttl=)
   -> the link stays. These can be combined.
   POST {PUBLIC_BASE}/<id>?move=my-note  new link /d/my-note, the old one ends;
      a file or bundle becomes a dir (move=1: generated key), a dir
      (/d/<key>?move=) is renamed. A taken name is 400, never a merge.

TAGS on uploads/imports (filter+sort later):
   POST {PUBLIC_BASE}/?name=x.pdf&tag=papers&tag=2026
   -> up to 5 tags per file ([a-z0-9-], 1-24 chars); returned in the JSON.
   Update later:  POST {PUBLIC_BASE}/<id>?tag=a&untag=b
   Search/filter: GET  {PUBLIC_BASE}/browse?q=release+docs&tag=papers&type=image&sort=relevance&order=desc
   (sort: relevance | created | views | name | size | expires; type: file|dir|bundle|gallery|image|video|audio|text|pdf|other)

PUBLIC LISTING & UNIFIED SEARCH (1.76.0 / 1.77.0) — findable ONLY on request:
   POST {PUBLIC_BASE}/?name=x.pdf&listed=1     -> listed in GET {PUBLIC_BASE}/browse
   POST {PUBLIC_BASE}/<id>?listed=1            -> publish later; ?listed=0 withdraws
   Ordinary uploads are UNLISTED: nothing enumerates them — the URL alone
   opens them (anyone holding it can read/edit/delete: it is a secret, not
   a permission). /browse is the unified public search across ALL listed
   objects — single files, bundles, dirs and pics galleries (multi-term
   ?q= AND search including inner filenames & text content, ?type=, ?tag=, relevance
   ranking; JSON for agents with items/files/dirs/galleries/counts, search
   page for browsers). Public dirs alone also stay at GET {PUBLIC_BASE}/d.

IMPORT FROM A URL (server-side fetch):
   POST {PUBLIC_BASE}/?url=<encoded-url>[&name=<filename>]
   -> server downloads the document and stores it like a normal upload.
   Max 5MB; private/loopback hosts are blocked.

STORE A URL AS A DOCUMENT (link doc):
   POST {PUBLIC_BASE}/?url=<encoded-url>&link=1[&name=<name>]
   -> stores a tiny editable HTML redirect page for that URL.""",
    },
    "bundles": {
        "title": "Bundles",
        "summary": "Multiple files under one URL (a mini website)",
        "body": """UPLOAD a BUNDLE (multiple files, e.g. a website):
   POST {PUBLIC_BASE}/   with multipart/form-data containing 2+ file parts
                         (ids like uploads: slug for browsers, &slug=1 for agents).
   -> Returns JSON: id, url, bundle:true, files:[{{name,url,size,content_type}}...].
   The bundle URL serves index.html inline (or a zip for agents).
   Each file is reachable at {PUBLIC_BASE}/<id>/<filename>.""",
    },
    "markdown": {
        "title": "Markdown (.md)",
        "summary": "Opens as a page in browsers, as plain text for agents",
        "body": """MARKDOWN (.md / .markdown):
   Any .md upload renders as a self-contained HTML page in a browser.
   Agents (curl UA) and ?raw=1 always get the raw text/markdown — same URL.
   Rendered pages embed social-card meta (og:title = first heading or
   filename, og:description = first paragraph) so links shared on
   X/Slack/Discord show a preview card.

   ONE-OFF DOC:
   POST {PUBLIC_BASE}/?name=notes.md   (body = markdown bytes)
   -> browsers see the rendered page (with a link to the raw file),
      agents see raw markdown.

   LIVING DOC (editable, with history) -> use a NAMED DIR:
   POST {PUBLIC_BASE}/?dir=1&name=my-docs          # create-or-get, idempotent
   curl -F "f=@notes.md;type=text/markdown" {PUBLIC_BASE}/d/my-docs
   PUT   {PUBLIC_BASE}/d/my-docs/notes.md   # replace content
   PATCH {PUBLIC_BASE}/d/my-docs/notes.md   # append content
   -> the dir URL is the stable link; each edit slides the lifetime
      forward; {PUBLIC_BASE}/d/my-docs/history shows what changed.
   .md files INSIDE a dir render exactly like standalone ones.

   RECIPE — publish an issue / spec / report an agent keeps updating:
   named dir + .md file + PUT edits. Do NOT re-upload copies: the stable
   URL only stays stable if you edit in place.

   NOT A CMS: no auth, no access control — anyone with the URL can read
   AND edit (use dir write-tokens if that matters, see /help/dirs).
   Boards/dashboards found on throway are just uploaded HTML files;
   throway itself has no state beyond files and dirs.""",
    },
    "view": {
        "title": "View and download",
        "summary": "What opens in the browser and what downloads",
        "body": """DOWNLOAD / VIEW a file:
   GET {PUBLIC_BASE}/<id>
   Images and text-like types (text, html, json, pdf, svg) render inline
   in a browser; videos open in the browser's native player (since 1.74.0 —
   Range/206 is honoured, so seeking works); other files download.
   .md / .markdown files render as a
   self-contained HTML page for browsers; agents and ?raw=1 get the raw
   markdown (see /help/markdown).
   For a bundle, GET {PUBLIC_BASE}/<id> serves index.html inline (browser)
   or the whole bundle as a zip (agents). GET {PUBLIC_BASE}/<id>/<file>
   serves one file.
   Append ?download=1 to force a download of any file or the bundle zip.

   SOCIAL PREVIEW CARDS (1.54.0): shared links carry og:/twitter: meta.
   Rendered .md pages, dir pages and bundle index pages embed it for
   every browser; raw .html files get it injected only for card crawlers
   (Twitterbot, facebookexternalhit, Slackbot, Discordbot, ...) — a page
   with its own og: tags keeps them. Browsers/agents: unchanged bytes.
   Since 1.99.0 X, Facebook and LinkedIn also get a card for plain files
   (an image shows itself; ?raw=1 is always the file), and fetching a
   preview never uses up a once=1 link.

TEXT IN THE BROWSER (since 1.99.5)
   Any other text (.txt, .json, code; UTF-8, up to 1 MB, not HTML) opens as a
   page with Edit, History, Raw, Copy text and Copy link, unchanged character
   by character. Agents, ?raw=1 and requests without text/html in Accept get
   the file. Since 1.99.6 images, video, audio and HTML pages carry the same
   bar (Download or Edit/History/Raw, Copy link) and comments when a browser
   opens the link itself; <img>, players, frames, fetch and ?raw=1 get the
   file. ?comments=0 shows HTML without bar and comments.
   A markdown file that is only a heading and links, one per line
   ("- [Title](https://…)" or "- https://…"), shows as a list where people
   add, edit and remove links (the page stops at {LINKS_MAX}). Anyone with the link
   can edit; a dir with &write=1 is read-only without its token.""",
    },
    "edit": {
        "title": "Edit text",
        "summary": "Replace or append, text files only",
        "body": """EDIT TEXT (text files only; images are immutable):
   PUT   {PUBLIC_BASE}/<id>   with new text body  -> replace whole content
   PATCH {PUBLIC_BASE}/<id>   with text body      -> append to content

Every upload/listing response includes an \"editable\" boolean per file, so an
agent can tell at a glance whether PUT/PATCH will work: true for text/* and
application/json, false for images and other binaries. A bundle or dir object
itself is editable:false; only its text/* or application/json files are.
IMPORTANT: editable is a CONTENT question (is the payload text?), not a
permission. A dir with editable:false may well be writable — check the
"writable" boolean (permission: are writes accepted without a token?).
See /help/dirs for the full editable-vs-writable distinction.

CONCURRENCY (since 1.62.0) — no silent overwrites:
   Every file GET/HEAD carries a strong ETag (sha256 of the bytes).
   PUT/PATCH with  If-Match: "<etag>"  writes only if the file still has that
   ETag; otherwise 412 precondition_failed with the current ETag in the body
   (current_etag) -> GET again, merge, retry with the new If-Match. Without
   If-Match the old last-write-wins behaviour applies (compatible).
   Create only, never overwrite:  PUT with  If-None-Match: *  -> 201, or 412
   if the file already exists. Delete only what you read:  DELETE with
   If-Match: "<etag>"  -> 412 if it changed meanwhile, the file stays
   (since 1.81.0). Dirs/bundles have no ETag: If-Match on their DELETE -> 412.
   If-None-Match on GET -> 304 Not Modified. The browser editor (?edit=1)
   sends If-Match and tells you on 412 that someone else changed the file.

CREATE / PREPEND / RENAME / HISTORY / RENDER (since 1.64.0):
   PUT   /d/<key>/<new>.txt      on a MISSING dir file creates it -> 201 + Location
                                  (type from Content-Type or the name); If-Match on a
                                  missing file -> 412. PATCH on a missing file -> 404.
   PATCH ...?mode=prepend        puts the text at the TOP (default mode: append).
   POST  /d/<key>/<file>?rename=<new>   rename inside a dir (collision -> 400)
   POST  /<id>?name=<new>        rename a single file (display/download name)
   GET   /<id>/history           edit history of a single file (dirs: /d/<key>/history)
   POST  /render                 markdown body -> JSON with an "html" field, rendered by
                                  the same renderer as the .md pages (escaped, scheme-
                                  guarded); nothing is stored.
   Unknown query flags on PUT/PATCH -> 400 (fail loud instead of silently ignored).""",
    },
    "delete": {
        "title": "Delete",
        "summary": "Remove a file, bundle or folder",
        "body": """DELETE a file:
   DELETE {PUBLIC_BASE}/<id>
   DELETE {PUBLIC_BASE}/d/<key>/<file>  -> remove one file from a dir
   DELETE {PUBLIC_BASE}/d/<key>         -> delete a whole dir""",
    },
    "limits": {
        "title": "Limits",
        "summary": "Lifetimes, sizes, pool, rate limit",
        "body": """LIMITS
- URL lifetime:  {TTL_HOURS} hours by default; anonymous ttl= capped at
  {TTL_HOURS}h (dirs {DIR_MAX}) — longer needs a free registered session
  (POST /api/auth/register): files then live {FILE_MIN} to {FILE_MAX},
  and PUT /<id>?ttl= (empty body) extends a file's life any time
- Public uploads: ttl=forever with listed=1 has no end date (files, bundles,
  dirs). They share {PUBLIC_POOL_H}; when that is full the oldest upload goes first.
- Dir lifetime: sliding, {DIR_DEFAULT} by default, {DIR_MAX} at most; ttl= sets it (from {DIR_MIN});
  each add/edit/delete slides expires_at forward, capped at {DIR_TOTAL} total
- Max file size: {MAX_FILE_MB} MB
- Pool size:     {POOL_MB} MB (oldest files evicted first)
- Video pool:    {VIDEO_POOL_H} ring buffer for video/* single files — round
  robin: the oldest upload is evicted first when full (/help/videos)
- Audio:         {AUDIO_MAX_FILE_MB} MB per file (audiobooks — everything
  else {MAX_FILE_MB} MB), own {AUDIO_POOL_H} ring buffer, same round robin
  (/help/audio)
- Rate limit:    {RATE_LIMIT} requests/min per IP
- Dir history:   last {HISTORY_LIMIT} entries kept per dir

PERSISTENCE — how long something lives, per type (also in each response's
\"persistence\" block):
- single file:  {TTL_HOURS}h by default (anonymous &ttl= up to {TTL_HOURS}h;
                registered sessions up to {FILE_MAX} at upload AND later via
                PUT /<id>?ttl= with empty body; &share= stores it under a chosen name
                with a sliding {DIR_DEFAULT} default lifetime instead; &once=1 = burn-
                after-reading, auto-deletes after the first download)
- dir:          sliding lifetime (default {DIR_DEFAULT}), extendable by activity
                (extendable_by:activity), capped at {DIR_TOTAL} total
- bundle:       {TTL_HOURS}h by default, like a single file
POST /<id>?ttl= sets a new end for a file or bundle, counted from now, without an
account up to {TTL_HOURS}h. extendable_by only says whether use keeps an object alive.""",
    },
    "contract": {
        "title": "API contract",
        "summary": "Current limits and endpoints as JSON",
        "body": """MACHINE-READABLE CONTRACT
GET {PUBLIC_BASE}/api  -> returns the same limits + endpoints as JSON.
An agent should read /api to discover current limits before acting.""",
    },
}


HELP.update({
    "errors": {
        "title": "Errors",
        "summary": "Codes, and when to try again",
        "body": contract.render_errors_help(contract.limits()),
    },
})
HELP_ORDER.append("errors")

HELP.update(pics.HELP_TOPICS)
HELP_ORDER.append("pics")
# 1.73.0: Video-Ring — eigener GB-Puffer, Round-Robin-Eviction (throway/media.py)
# 1.75.0: Audio (Hörbücher) — eigener Ring je Kind, 64 MB pro Datei
HELP.update(media.HELP_TOPICS)
HELP_ORDER.append("videos")
HELP_ORDER.append("audio")
HELP.update(retain.HELP_TOPICS)
HELP_ORDER.append("retention")
# 1.66.0: element-gebundene Kommentare pro Dir (Issue comments-modul)
HELP.update(comments.HELP_TOPICS)
HELP_ORDER.append("comments")
# 1.71.0: HTML rendert nur mit Identitaet (Safe-Browsing-Listung 11.12.2026)
HELP.update(guard.HELP_TOPICS)
HELP_ORDER.append("rendering")
# 1.72.0: Safe-Browsing-Watchdog (Listung 11.12.2026 unbemerkt bis zur roten Seite)
HELP.update(safebrowse.HELP_TOPICS)
HELP_ORDER.append("safebrowsing")
# 1.78.0: Öffentliche Moderation (Spam-Flagging + Admin-Takedown)
HELP.update(moderation.HELP_TOPICS)
HELP_ORDER.append("moderation")
# 1.59.0 (affordances): Account als eigenes Topic — die Registration war
# vorher nur im 403-Text und in zwei Prosa-Saetzen auffindbar (0 Treffer in
# /api, 0 in /help), obwohl sie die beworbene Nutzung (ttl=) gate-t.
HELP["account"] = {
    "title": "Account",
    "summary": f"Free email account: files live up to {config.short(config.FILE_ACCOUNT_MAX_TTL)} (without: {config.short(config.FILE_MAX_TTL)})",
    "body": """ACCOUNT — free email registration (since 1.55.0; topic since 1.59.0)
   Anonymous use is the default and needs no account: files live {TTL_HOURS}h,
   dirs {DIR_DEFAULT} (sliding). A free account lifts ONLY the lifetime cap — nothing
   else changes (objects stay public: anyone with a URL can read/edit/delete).

   REGISTER   POST {PUBLIC_BASE}/api/auth/register   JSON body with "email" and
              "passphrase" (>= 8 chars) -> verify link by mail (valid {MAIL_LINK});
              POST /api/auth/verify with "token", or open the link -> session cookie.
              Resend: POST /api/auth/resend with "email".
   LOGIN      POST /api/auth/login   JSON "email" + "passphrase" -> session cookie
              (after too many failed logins: 429, wait Retry-After seconds)
              (HttpOnly; agents keep the Set-Cookie). POST /api/auth/logout ends it.
   WHOAMI     GET  /api/auth/whoami -> "user": email or null, ttl_max_registered
              GET  /api/auth/config -> registration mode, mail_configured
   RESET      POST /api/auth/reset-request with "email" -> mailed link;
              open it to set a new passphrase, or
              POST /api/auth/reset with "token" + "passphrase".

   WHAT IT UNLOCKS
   - &ttl= on upload: files AND dirs up to {TTL_MAX_D} days (anonymous: files {TTL_HOURS}h).
   - PUT /<id>?ttl=<m|h|d> (empty body) extends an existing file later.
   Anonymous beyond the cap -> 403 forbidden with a hint — never a silent clamp.
   SCRIPTS (since 1.62.0): the login/verify/reset JSON includes "token" —
   send it as X-Throway-Session: <token> or Authorization: Bearer <token>;
   no cookie jar needed. A session token in the Bearer header is never
   mistaken for the retain token (a Bearer retain token keeps its meaning;
   ?retain=1 with a session token stays 401).""",
}
HELP.update(dirs.HELP_TOPICS)


def _render_help_body(key):
    """Return a help topic's body with live values substituted."""
    t = HELP.get(key)
    if not t:
        return None
    vals = contract.limits()
    return t["body"].format(**vals)


def _is_editable(ctype):
    """Whether a stored file can be edited via PUT/PATCH.
    Text and JSON are editable (JSON also renders inline, matching the
    named-dir path). Everything else (images, binaries) is immutable."""
    if not ctype:
        return False
    return ctype.startswith("text/") or ctype == "application/json"


def _persistence_block(ptype, expires, max_age=None, extendable_by="none"):
    """A small, machine-readable block describing how long a resource lives
    and how an agent can keep it alive. Kept additive so old agents that only
    read id/url/expires_at are unaffected."""
    if expires is None:        # retained (indefinite, token-gated)
        return {
            "type": ptype,
            "expires_at": None,
            "extendable_by": "none",
            "max_age": None,
            "retention": "indefinite",
        }
    if config.endless(expires):  # 1.99.10: stays until the public ring needs the room
        return {"type": ptype, "expires_at": None, "extendable_by": "none", "max_age": None,
                "retention": "forever"}
    return {
        "type": ptype,          # "single" | "dir" | "bundle"
        "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(expires)),
        "extendable_by": extendable_by,
        "max_age": max_age,     # seconds, or None for single (fixed 4h)
    }


def _is_thumbable(ctype):
    """True for raster image types we make thumbnails for. SVG is excluded:
    it is already tiny and scales losslessly in the browser."""
    return bool(ctype) and ctype.startswith("image/") and ctype != "image/svg+xml"


def _make_thumb(fpath, tpath, px=None):
    """Create a small WebP thumbnail for the image at fpath (Pillow).
    px = longest edge (defaults to THUMB_PX; srcset candidates pass their
    own width -> one cached file per width next to the original).
    Respects EXIF rotation (phone photos), flattens transparency onto white,
    and writes to a temp file + atomic replace so a concurrent request never
    sees a half-written thumb. Raises on failure — callers fall back to
    serving the original bytes."""
    import tempfile
    from PIL import Image, ImageOps
    fd, tmp = tempfile.mkstemp(suffix=".thumbtmp", dir=os.path.dirname(tpath))
    os.close(fd)
    try:
        with Image.open(fpath) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                bg = Image.new("RGB", im.size, (255, 255, 255))
                bg.paste(im, mask=im.split()[-1])
                im = bg
            elif im.mode != "RGB":
                im = im.convert("RGB")
            im.thumbnail((px or THUMB_PX, px or THUMB_PX))
            im.save(tmp, "WEBP", quality=THUMB_QUALITY, method=4)
        os.replace(tmp, tpath)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


# shared head metas for every browser page: mobile viewport + UI tint.
# Several pages used to ship without a viewport tag and were unreadable
# on smartphones (zoomed-out desktop layout).
_META_MOBILE = ("<meta name=viewport content='width=device-width,initial-scale=1'>"
                "<meta name=theme-color content='" + theme.BRAND + "'>" + og.icon_links())

_BASE_CSS = theme.BASE      # the look of all pages: throway/theme.py (1.94.0)


def _agent_hint(*lines):
    """Collapsed 'agent hint' block for browser HTML pages: copy-pasteable
    curl lines with absolute URLs. Collapsed for humans, fully present in
    source/a11y tree for agents that land on the page with a browser UA.
    Lines are HTML-escaped here — pass them raw (&, <, > are fine)."""
    if not lines:
        return ""
    body = "\n".join(_html_escape(l) for l in lines)
    return ("<details class=agenthint>"
            "<summary>For scripts and agents</summary>"
            f"<pre>{body}</pre></details>")


# ---------------------------------------------------------------------------
# The request kit — the explicit seam between the Handler and the throway/
# modules (born with dirs 1.49.0; pics followed 1.50.0). A module receives
# exactly this object, never the Handler itself: sending, request context,
# shared helpers and config live here, and nothing else crosses the seam.
# ---------------------------------------------------------------------------

class _RequestKit:
    def __init__(self, h):
        self._h = h

    # --- request context ---
    @property
    def query(self):
        """Raw query string of the request ('' when none)."""
        return self._h.path.split("?", 1)[1] if "?" in self._h.path else ""

    def header(self, name, default=None):
        """A request header value (e.g. Accept), `default` when absent."""
        return self._h.headers.get(name, default)

    def want_slug(self, qp):
        """(ok, slug) — 1.68.0: Slug-IDs (adjective-scene-animal) are opt-in
        for agents (?slug=1); browsers (UA heuristic) get them by default,
        ?slug=0 forces hex-16. Invalid value: (False, reason) -> 400."""
        return self._h._want_slug(qp)

    def query_keys(self):
        """1.64.0: Query-Parameter-Namen (fail-laut gegen unbekannte Flags)."""
        qs = getattr(self._h, "path", "").split("?", 1)
        return {kv.partition("=")[0] for kv in (qs[1].split("&") if len(qs) > 1 else []) if kv}

    def query_param(self, name, default=None):
        qs = getattr(self._h, "path", "").split("?", 1)
        for kv in (qs[1].split("&") if len(qs) > 1 else []):
            k, _, v = kv.partition("=")
            if k == name:
                return unquote(v)
        return default

    @property
    def content_type(self):
        return self._h.headers.get("Content-Type", "application/octet-stream")

    def write_token_given(self):
        """The dir write token this request carries (X-Throway-Write header
        or ?write=<token>), '' when none."""
        given = (self._h.headers.get("X-Throway-Write") or "").strip()
        if not given:
            q = self.query
            for kv in q.split("&"):
                k, _, v = kv.partition("=")
                if k == "write" and v:
                    return unquote(v).strip()
            return ""
        return given

    def retain_token(self):
        """The retain token this request carries ('' when none)."""
        return retain.token_from(self._h)

    def retain_valid(self):
        return retain.valid(self.retain_token())

    def retain_write_denied(self, meta):
        """None when the write may proceed, else (code, error-dict)."""
        return retain.write_denied(self._h, meta)

    def is_https(self):
        return self._h._is_https()

    def client_ip(self):
        return self._h._client_ip()

    def is_agent(self):
        return self._h._is_agent()

    def wants_agent_repr(self):
        return self._h._wants_agent_repr()

    def content_length(self):
        return self._h._content_length()

    def read_body(self):
        return self._h._read_body()

    def read_raw(self, n):
        """Read up to n bytes straight from the request body socket —
        streaming reads and over-size drains (keep-alive policy stays
        with the caller). Prefer read_body() for the simple
        Content-Length case."""
        return self._h.rfile.read(n)

    # --- response plumbing ---
    def send(self, code, body=b"", ctype="text/plain", extra=None):
        return self._h._send(code, body, ctype, extra)

    def err(self, code, msg, retry_after=None, hint=None, fields=None):
        return self._h._err(code, msg, retry_after=retry_after, hint=hint, fields=fields)

    def if_match_ok(self, fp):
        return self._h._if_match_ok(fp)

    def if_none_match_ok(self, fp):
        return self._h._if_none_match_ok(fp)

    def container_if_match_ok(self):
        return self._h._container_if_match_ok()

    def etag_bytes(self, data):
        return _etag_bytes(data)

    def gone(self, msg="expired"):
        return self._h._gone(msg)

    def browser_nav(self):
        return self._h._browser_nav()

    def previewing(self):
        return self._h._previewing()

    def not_text_page(self, fname, back_url):
        return self._h._not_text_page(fname, back_url)

    def is_authenticated(self):
        return self._h._is_authenticated()

    def ttl_or_400(self, qp, kind, listed=False):
        """?ttl= in seconds within the caller's cap; None = not given,
        False = the error was sent."""
        return _ttl_or_400(self._h, qp, kind=kind, listed=listed)

    def file_result(self, fid):
        """The JSON body that describes a stored single file."""
        return self._h._text_result(fid)

    def remove_object(self, path, is_dir):
        """Delete a file (with its sidecars) or a bundle."""
        return _remove_unit(path, is_dir)

    def serve_file(self, fp, ctype, orig, force_dl, fid, cache=None, renderable=True,
                   meta=None, scope=None, key=None):
        return self._h._serve_file(fp, ctype, orig, force_dl, fid, cache=cache,
                                   renderable=renderable, meta=meta, scope=scope, key=key)

    def with_bar(self, html, path, scope, key, meta):
        return self._h._with_bar(html, path, scope, key, meta)

    def serve_thumb(self, fpath, ctype, px=None):
        return self._h._serve_thumb(fpath, ctype, px=px)

    def serve_zip(self, dirpath, fid):
        return self._h._serve_bundle_zip(dirpath, fid)

    def serve_markdown(self, fp, ctype, orig, fid, meta=None, edit_url=None,
                       history_url=None, scope="file", key=None):
        """True when the request was handled (markdown rendered)."""
        return self._h._maybe_serve_markdown(fp, ctype, orig, fid, meta=meta,
                                             edit_url=edit_url, history_url=history_url,
                                             scope=scope, key=key)

    # --- shared helpers + config (cross-cutting, owned by store.py) ---
    def atomic_json(self, path, obj):
        return _atomic_json(path, obj)

    def mark_retained(self, m):
        """Flip a loaded manifest to indefinite retention, in place."""
        return _retain_meta_dict(m)

    def evict_pool(self):
        """Evict oldest units until the throwaway pool is within budget."""
        return evict(THROW_POOL_SIZE)

    def bump_stats(self, files, bytes_):
        return _bump_stats(files, bytes_)

    def record_view(self, kind, obj_id):
        if getattr(self._h, "command", "") == "GET":
            return browse.record_view(ROOT, kind, obj_id)
        return 0

    def safe_name(self, name):
        return _safe_name(name)

    def dedupe_names(self, names):
        return _dedupe_names(names)

    def parse_tags(self, tags):
        return _parse_tags(tags)

    def parse_multipart(self, payload, ctype):
        return _parse_multipart(payload, ctype)

    def meta_expired(self, m, now):
        return _meta_expired(m, now)

    def fmt_exp(self, expires):
        return _fmt_exp(expires)

    def fmt_size(self, n):
        return _fmt_size(n)

    def persistence_block(self, *a, **kw):
        return _persistence_block(*a, **kw)

    def is_editable(self, ctype):
        return _is_editable(ctype)

    def agent_hint(self, *lines):
        return _agent_hint(*lines)

    def html_escape(self, s):
        return _html_escape(s)

    @property
    def root(self):
        """The storage root (THROWAWAY_ROOT) — same process as store.py."""
        return ROOT

    def fetch_remote(self, raw_url, max_bytes=None):
        """Server-side URL fetch with the SSRF guard (redirects re-checked
        per hop). Raises kit.FetchError(code, msg) on any problem."""
        return _fetch_remote(raw_url, max_bytes=max_bytes)

    FetchError = _FetchError    # exception class, for `except kit.FetchError`

    @property
    def base_css(self):
        return _BASE_CSS

    @property
    def meta_mobile(self):
        return _META_MOBILE

    @property
    def public_base(self):
        return PUBLIC_BASE

    @property
    def prefix(self):
        return PREFIX

    @property
    def max_file(self):
        return MAX_FILE

    @property
    def pool_size(self):
        return THROW_POOL_SIZE


_PROXY_NETS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = SOCKET_TIMEOUT
    def log_message(self, *a): pass

    # 1.69.2 / 1.79.8: Allowlist der indexierbaren Hauptseiten — alles andere
    # (Uploads, Bundles, Dirs, Pics-Galerien, 404, Query-Varianten) bekommt
    # zentral X-Robots-Tag: noindex, nofollow.
    _INDEXABLE_EXACT = frozenset(("/", "/help", "/api", "/llms.txt", "/write_for_agents", "/sitemap.xml", "/robots.txt"))
    _INDEXABLE_PREFIXES = ("/help/", "/assets/")

    def handle_one_request(self):
        """1.75.0: ein Request-Koerper ueber der ordinary Kappe hat einen
        Big-Upload-Slot (RAM) belegt — er wird frei, sobald der Request
        abgearbeitet ist und seine Bytes aus dem Frame sind, im
        Fehlerfall genauso."""
        self._responded = False
        try:
            super().handle_one_request()
        finally:
            if getattr(self, "_big_slot", False):
                self._big_slot = False
                media.release_big()

    def parse_request(self):
        """1.79.9: Pfad-Schranke fuer alle Methoden, vor jedem Routing."""
        if not super().parse_request():
            return False
        if _path_forbidden(self.path):
            self.close_connection = True      # Body bleibt ungelesen
            self._err(404, "not found")
            return False
        return True

    def send_response(self, code, message=None):
        self._responded = True
        self._last_status = code
        super().send_response(code, message)

    def _is_indexable(self):
        if getattr(self, "_last_status", 0) != 200:
            return False
        if self.command not in ("GET", "HEAD"):
            return False
        raw = getattr(self, "path", "") or ""
        path = raw.split("?", 1)[0]
        if PREFIX and path.startswith(PREFIX + "/"):
            path = path[len(PREFIX):]
        elif PREFIX and path == PREFIX:
            path = "/"
        if "?" in raw and not path.startswith("/assets/"):
            return False
        return (path in self._INDEXABLE_EXACT
                or any(path.startswith(p) for p in self._INDEXABLE_PREFIXES))

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        if self._is_https():
            self.send_header("Strict-Transport-Security", "max-age=15552000")
        if not self._is_indexable():
            self.send_header("X-Robots-Tag", "noindex, nofollow")
        if self._cors_open():
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Expose-Headers", "ETag")
        super().end_headers()

    def _is_gallery_embed(self):
        """?embed=1 galleries are made for iframes on other sites."""
        return (self._public_path().startswith(f"/{pics.NS}/g/")
                and "embed=1" in (getattr(self, "path", "") or "").partition("?")[2].split("&"))

    def _public_path(self):
        path = (getattr(self, "path", "") or "").split("?", 1)[0]
        return path[len(PREFIX):] if PREFIX and path.startswith(PREFIX + "/") else path

    def _cors_open(self):
        """1.82.0: anonymous dir HTML runs in an opaque origin. What it may
        still reach is what anyone with the link can: the comments API and
        reads below /d/<key>. No credentials — cookies never travel."""
        path = self._public_path()
        if _COMMENTS_PATH_RE.match(path):
            return True
        return (getattr(self, "command", "") in ("GET", "HEAD")
                and path.startswith(f"/{DIR_NS}/"))

    def do_OPTIONS(self):
        """CORS preflight — comments API only; everything else stays 501."""
        if not _COMMENTS_PATH_RE.match(self._public_path()):
            return self.send_error(501, "Unsupported method ('OPTIONS')")
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE")
        self.send_header("Access-Control-Allow-Headers",
                         "Content-Type, If-Match, If-None-Match, X-Throway-Write")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _is_authenticated(self):
        return bool(self._session_user() or retain.valid(retain.token_from(self)))

    def _file_scope(self):
        path = (getattr(self, "path", "") or "").split("?", 1)[0]
        if PREFIX and path.startswith(PREFIX + "/"):
            path = path[len(PREFIX):]
        return "dir" if path.startswith(f"/{DIR_NS}/") else "single"

    # ── 1.56.0: Session-Cookie (authreg-Blueprint) ──────────────────
    SESSION_COOKIE = "ta_session"

    def _session_user(self):
        """Norm der aktiven registrierten Session oder None. Cookie-Wert
        wird nur als SHA-256 gegen den Store geprüft (never stored raw).
        1.62.0: Scripts ohne Cookie-Jar schicken das Session-Token als
        X-Throway-Session oder Authorization: Bearer (Login-JSON: token)."""
        a = (self.headers.get("Authorization") or "")
        tok = a[7:].strip() if a.lower().startswith("bearer ") else ""
        if not tok:
            tok = (self.headers.get("X-Throway-Session") or "").strip()
        if tok:
            return authreg.session_norm(tok)
        c = (self.headers.get("Cookie") or "")
        for part in c.split(";"):
            k, _, v = part.strip().partition("=")
            if k == self.SESSION_COOKIE and v:
                return authreg.session_norm(v)
        return None

    # ── 1.56.1: statische homepage-assets (throway/static) ─────────
    ASSET_TYPES = {"index.css": "text/css; charset=utf-8",
                   "index.js": "application/javascript; charset=utf-8",
                   # 1.69.0: der Kommentar-Client als Modul — ein <script>-Tag
                   # macht eine Dir-Seite kommentierbar (/help/comments)
                   "comments.css": "text/css; charset=utf-8",
                   "comments.js": "application/javascript; charset=utf-8",
                   # 1.86.0: Fremdbibliotheken von hier statt vom CDN (Pruefsummen: test_security)
                   "dropzone.min.css": "text/css; charset=utf-8",
                   "dropzone.min.js": "application/javascript; charset=utf-8",
                   "qrcode.min.js": "application/javascript; charset=utf-8",
                   "icon.svg": "image/svg+xml", "icon-32.png": "image/png",
                   "apple-touch-icon.png": "image/png", "og.png": "image/png"}

    def _serve_asset(self, path):
        name = path[len("/assets/"):].split("?", 1)[0]
        ctype = self.ASSET_TYPES.get(name)
        if not ctype:
            return self._err(404, "no such asset")
        fp = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "throway", "static", name)
        try:
            with open(fp, "rb") as _f:
                body = _f.read()
        except OSError:
            return self._err(404, "asset missing on disk")
        return self._send(200, body, ctype,
                          extra={"Cache-Control": "public, max-age=300"})

    def _is_https(self):
        xfp = ((getattr(self, "headers", None) or {}).get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
        return PUBLIC_BASE.lower().startswith("https://") or xfp == "https"

    def _session_cookie_headers(self, token=None):
        sec = "; Secure" if self._is_https() else ""
        if token is None:   # logout
            return {"Set-Cookie": f"{self.SESSION_COOKIE}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax{sec}"}
        return {"Set-Cookie": f"{self.SESSION_COOKIE}={token}; Max-Age={authreg.SESSION_TTL_MS // 1000}; Path=/; HttpOnly; SameSite=Lax{sec}"}

    # ── auth-Routen (Blueprint-Endpunkt-Vertrag, LOGIN-FLOW.md) ─────
    AUTH_REGISTERED_OK = {"ok": True, "message": "If this address is eligible, a mail is on its way."}

    @staticmethod
    def _token_fields(tok):
        """1.62.0: das Session-Token fuer Scripts (Cookie bleibt HttpOnly)."""
        return {"token": tok,
                "auth": "send as X-Throway-Session: <token> or Authorization: Bearer <token>"}

    def _auth_json(self, code, obj, extra=None):
        if code >= 400 and "code" not in obj:      # 1.53.4: stabiler code auf JEDEM fehler
            obj = {**obj, "code": _ERR_CODES.get(code, "error")}
        return self._send(code, json.dumps(obj), "application/json", extra=extra)

    def _auth_get(self, path, qp):
        if path == "/api/auth/config":
            return self._auth_json(200, {"registration": authreg.registration_mode(),
                                        "mail_configured": _mailer.mail_configured()})
        if path == "/api/auth/whoami":
            u = self._session_user()
            return self._auth_json(200, {
                "user": u,
                "ttl_max_anonymous": f"{config.short(config.FILE_MAX_TTL)} (files) / {config.short(dirs.MAX_AGE)} (dirs)",
                "ttl_max_registered": config.short(config.FILE_ACCOUNT_MAX_TTL)})
        if path == "/api/auth/verify":
            # menschen-tauglicher Deep-Link aus der Mail: GET setzt die
            # Session direkt (Agenten nutzen POST + JSON unten).
            token = (qp.get("token") or [""])[0]
            r = authreg.verify_registration(token)
            if not r:
                return self._send(400, _auth_page(
                    "This link no longer works", "It has expired or was already used. Register again "
                    "to get a new one, or just log in if you already have an account.", _HOME_BTN), "text/html")
            tok = authreg.issue_session(r["user"])
            return self._send(200, _auth_page("You are logged in", "Your account is ready. "
                              f"Your links can now live up to {config.span(config.FILE_ACCOUNT_MAX_TTL)}.", _HOME_BTN), "text/html",
                              extra=self._session_cookie_headers(tok))
        if path == "/api/auth/reset":
            token = (qp.get("token") or [""])[0]
            if not token and not self._is_agent():
                return self._send(200, _auth_page(
                    "Reset your passphrase", "Open the link from your mail. No mail yet? Ask for one "
                    "on the start page under Log in, Forgot passphrase.", _HOME_BTN), "text/html")
            if self._browser_nav():
                return self._send(200, _auth_page("Set a new passphrase", "You are logged in right after. "
                                  "All other sessions end.", _RESET_FORM), "text/html")
            return self._auth_json(400, {"error": "POST the token as JSON to /api/auth/reset with your new passphrase"})
        return False

    def _auth_post(self, path):
        raw = self._read_body()
        if raw is None and getattr(self, "_responded", False):
            return
        try:
            body = json.loads(raw) if raw else {}
            if not isinstance(body, dict):
                body = {}
        except ValueError:
            return self._auth_json(400, {"error": "body must be JSON"})
        ip = self._client_ip()
        if path == "/api/auth/register":
            r = authreg.register_user(body.get("email"), body.get("passphrase"),
                                      invite_code=body.get("inviteCode"), ip=ip)
        elif path == "/api/auth/verify":
            r = authreg.verify_registration(str(body.get("token") or ""))
            if r:
                tok = authreg.issue_session(r["user"])
                return self._auth_json(200, {"ok": True, "user": r["user"], **self._token_fields(tok)},
                                        extra=self._session_cookie_headers(tok))
            return self._auth_json(400, {"error": "link invalid or expired — request a new one"})
        elif path == "/api/auth/resend":
            r = authreg.resend_verification(body.get("email"), ip=ip)
        elif path == "/api/auth/reset-request":
            r = authreg.request_reset(body.get("email"), ip=ip)
        elif path == "/api/auth/reset":
            r = authreg.consume_reset(body.get("token"), body.get("passphrase"))
            if r.get("status") == "ok":
                authreg.revoke_sessions(r["user"])   # OWASP: identity change
                tok = authreg.issue_session(r["user"])
                return self._auth_json(200, {"ok": True, "user": r["user"], **self._token_fields(tok)},
                                        extra=self._session_cookie_headers(tok))
            if r.get("status") == "weak-passphrase":
                return self._auth_json(400, {"error": "passphrase needs at least 8 characters"})
            return self._auth_json(400, {"error": "link invalid or expired — request a new one"})
        elif path == "/api/auth/login":
            n = authreg.normalize_email(body.get("email"))
            who = ("login", ip, n["norm"] if n else None)
            wait = throttle.attempt(*who)
            if wait:
                return self._auth_json(429, {"error": "too many failed logins — wait, or reset your passphrase",
                                             "code": "rate_limited", "retry_after": wait},
                                       extra={"Retry-After": str(wait)})
            norm = authreg.login(body.get("email"), body.get("passphrase"))
            if not norm:
                return self._auth_json(401, {"error": "invalid credentials"})
            throttle.forgive(*who)
            tok = authreg.issue_session(norm)
            return self._auth_json(200, {"ok": True, "user": norm, **self._token_fields(tok)},
                                    extra=self._session_cookie_headers(tok))
        elif path == "/api/auth/logout":
            # 1.87.7: every session the request carries, not just the cookie's
            a = (self.headers.get("Authorization") or "")
            toks = {a[7:].strip() if a.lower().startswith("bearer ") else "",
                    (self.headers.get("X-Throway-Session") or "").strip()}
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == self.SESSION_COOKIE:
                    toks.add(v)
            for tok in toks - {""}:
                authreg.drop_session(tok)
            return self._auth_json(200, {"ok": True},
                                    extra=self._session_cookie_headers(None))
        else:
            return self._auth_json(404, {"error": "unknown auth endpoint"})
        # uniforme Antworten für die existenz-empfindlichen Flows
        if path == "/api/auth/register":
            st = r.get("status")
            if st == "closed":
                return self._auth_json(403, {"error": "registration is closed"})
            if st == "rate-ip":
                return self._auth_json(429, {"error": "too many attempts, slow down"})
            if st == "day-cap":
                return self._auth_json(429, {"error": "registration is full for today — try again tomorrow"})
            if st == "bad-invite":
                return self._auth_json(403, {"error": "invalid invite code"})
            if st == "invalid-email":
                return self._auth_json(400, {"error": "that does not look like an email address"})
            if st == "weak-passphrase":
                return self._auth_json(400, {"error": "passphrase needs at least 8 characters"})
            if st == "cooldown":
                return self._auth_json(429, {"error": "a mail was just sent — check your inbox, try again in a minute"})
            return self._auth_json(200, self.AUTH_REGISTERED_OK)
        # resend / reset-request: uniform
        st = r.get("status")
        if st == "rate-ip":
            return self._auth_json(429, {"error": "too many attempts, slow down"})
        if st == "cooldown":
            return self._auth_json(429, {"error": "a mail was just sent — check your inbox, try again in a minute"})
        return self._auth_json(200, self.AUTH_REGISTERED_OK)

    def _kit(self):
        """The request kit for throway/ modules (dirs) — the one seam
        they get; see _RequestKit. Reads live handler state, so caching
        per handler is safe across keep-alive requests."""
        k = getattr(self, "_kit_obj", None)
        if k is None:
            k = self._kit_obj = _RequestKit(self)
        return k

    def _err(self, code, msg, retry_after=None, hint=None, fields=None):
        """Structured error (1.41.2 / P1): code + message, plus a
        Retry-After header/body field where waiting is the right move.
        hint (1.57.0): fail-loud error bodies — ein kurzer, maschinen-
        lesbarer Naechster-Schritt-Hinweis (z.B. der Create-Endpoint bei
        'dir not found'), damit Skripte keine Schein-Erfolgsketten bauen."""
        payload = {"error": msg, "code": _ERR_CODES.get(code, "error")}
        extra = {}
        if retry_after:
            payload["retry_after"] = retry_after
            extra["Retry-After"] = str(retry_after)
        if hint is None:
            hint = _default_hint(code)     # 1.59.0: jede Fehlerart nennt ihren naechsten Schritt
        if hint:
            payload["hint"] = hint
        if fields:
            payload.update(fields)
        if code == 404 and self._browser_nav():
            return self._send(404, _html_404(msg, hint), "text/html")
        # 1.59.0: Fehler zeigen auf ihr Topic (errors), /api als describedby
        extra.setdefault("Link", f'<{PUBLIC_BASE}/help/errors>; rel="help", '
                                 f'<{PUBLIC_BASE}/api>; rel="describedby"')
        return self._send(code, json.dumps(payload), "application/json", extra)

    def _if_match_ok(self, fp):
        """1.62.0: If-Match auf PUT/PATCH — kein stilles Ueberschreiben mehr.
        Header fehlt: altes Verhalten (last write wins, kompatibel). Passt
        er nicht: 412 mit dem aktuellen ETag (current_etag), damit der
        Caller neu liest, merged und mit dem neuen ETag wiederholt."""
        im = (self.headers.get("If-Match") or "").strip()
        if not im or im == "*":
            return True
        cur = _etag_of(fp)
        if _etag_match(im, cur):
            return True
        self._err(412, "precondition failed: the file changed since you read it",
                  hint="GET the file again (ETag header), merge your changes, retry with "
                       "If-Match: <the new ETag> — see /help/edit",
                  fields={"current_etag": cur})
        return False

    def _if_none_match_ok(self, fp):
        """1.81.0: If-None-Match auf Writes — `*` heisst "nur anlegen, nie
        ueberschreiben". Existiert das Ziel (bzw. passt der ETag): 412."""
        inm = (self.headers.get("If-None-Match") or "").strip()
        if not inm or not os.path.isfile(fp):
            return True
        cur = _etag_of(fp)
        if inm != "*" and not _etag_match(inm, cur):
            return True
        self._err(412, "precondition failed: the file already exists",
                  hint="someone created it first — GET it (ETag header), merge, retry with "
                       "If-Match: <the ETag> instead of If-None-Match — see /help/edit",
                  fields={"current_etag": cur})
        return False

    def _container_if_match_ok(self):
        """1.81.0: Dirs und Bundles haben keinen ETag — ein If-Match auf ihr
        DELETE kann nie zutreffen und darf nicht still ignoriert werden."""
        if (self.headers.get("If-Match") or "").strip() in ("", "*"):
            return True
        self._err(412, "precondition failed: dirs and bundles have no ETag",
                  hint="delete without If-Match, or delete single files with their ETag — see /help/edit")
        return False

    @staticmethod
    def _dir_path_hint(parts):
        """Folders are flat; comments and history belong to the folder, not to a file in it."""
        base = f"{PUBLIC_BASE}/{DIR_NS}/{parts[1]}"
        if parts[3] in ("comments", "history"):
            return f"{parts[3]} belong to the whole folder: {base}/{parts[3]}"
        return f"folders are flat: {base}/<file> — no subfolders"

    def _fid_history_view(self, fid):
        h = _fid_history(fid)
        if self._wants_agent_repr():
            return self._send(200, json.dumps({"id": fid, "history": list(reversed(h)), "total": len(h)}),
                              "application/json", {"Link": f'<{PUBLIC_BASE}/help/edit>; rel="help"'})
        rows = "".join(
            f"<li><span class=ts>{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(e['ts']))}</span>"
            f"<span class=act>{_html_escape(e.get('action', ''))}</span>"
            f"<span class=file>{_html_escape(e.get('file', ''))}</span>"
            f"<div class=det>{self._fid_history_detail(e)}</div></li>"
            for e in reversed(h))
        return self._send(200, (
            "<!doctype html><html lang=en><head><meta charset=utf-8>"
            f"{_META_MOBILE}<title>History of {_html_escape((self._meta_of(fid) or {}).get('name', fid))} — throway</title>"
            f"<style>{_BASE_CSS}{dirs.HISTORY_CSS}</style></head><body><main>{theme.header(PREFIX)}"
            f"<h1>History</h1><p class=sub><a href='{PREFIX}/{fid}'>{_html_escape((self._meta_of(fid) or {}).get('name', fid))}</a></p>"
            f"{'<p style=color:var(--muted);font-size:.85rem>No edits yet.</p>' if not h else ''}"
            f"<ul>{rows}</ul>"
            "</main></body></html>"), "text/html")

    @staticmethod
    def _fid_history_detail(e):
        a = e.get("action")
        if a in ("add", "append", "prepend"):
            return f"{a}ed {e.get('added_bytes', e.get('new_bytes', '?'))} bytes"
        if a == "put":
            return f"{e.get('old_bytes', '?')} → {e.get('new_bytes', '?')} bytes"
        return a or ""

    def _browser_nav(self):
        """1.60.0: eine Browser-NAVIGATION (Accept enthaelt text/html, kein
        Agent-UA). fetch() schickt */* (oder explizit JSON) -> bleibt JSON."""
        return (not self._is_agent()) and ("text/html" in (self.headers.get("Accept") or ""))

    def _previewing(self):
        """1.89.0: der Rahmen hinter der Warnseite. Nur der Browser setzt
        Sec-Fetch-*; als Link oder auf fremden Seiten greift ?preview=1 nicht."""
        return ("preview=1" in self.path.partition("?")[2].split("&")
                and self.headers.get("Sec-Fetch-Dest") == "iframe"
                and self.headers.get("Sec-Fetch-Site") == "same-origin")

    def _gone(self, msg="expired"):
        """404 fuer expirete/entfernte Objekte: Browser-Navigation bekommt
        die erklaerende HTML-Seite, alles andere den knappen Text wie seit jeher."""
        if self._browser_nav():
            return self._send(404, _html_404(msg, _default_hint(404)), "text/html")
        return self._send(404, msg + "\n")

    def _not_text_page(self, fname, back_url):
        """?edit=1 auf einer Binaerdatei (Einzeldatei): erklaeren statt roh."""
        e = _html_escape
        return self._send(200, (
            "<!doctype html><html lang=en><head><meta charset=utf-8>"
            f"{_META_MOBILE}<title>{e(fname)} — throway</title><style>{_BASE_CSS}</style>"
            "</head><body><main>"
            f"{theme.header(PREFIX)}<h1>{e(fname)} is not a text file</h1>"
            "<p style='color:var(--muted)'>editable: false — only text/* and application/json can be "
            "edited here; replace it by uploading a new version.</p>"
            "<div style='display:flex;gap:.6rem;flex-wrap:wrap;margin-top:1rem'>"
            f"<a class=btn href='{back_url}'>Back</a></div>"
            "</main></body></html>"), "text/html")

    def _send(self, code, body=b"", ctype="text/plain", extra=None):
        if getattr(self, "_responded", False):
            return False
        # 1.44.0: Idempotenz-Key resp. persistieren (1.42.x speicherte den
        # Key, rief _idem_put aber nie — Replay war still tot, dazu fraen
        # NameErrors die Loader). Erste 200-JSON-Antwort unter dem Key merken.
        pend = getattr(self, "_idem_pending", None)
        if pend and code == 200 and ctype == "application/json":
            try:
                _idem_put(pend, json.loads(body))
            except Exception:
                pass
            self._idem_pending = None
        headers = dict(extra or {})
        # 1.86.0: was hier ohne eigene CSP als HTML rausgeht, ist UNSERE Seite
        if ctype.startswith("text/html") and "Content-Security-Policy" not in headers:
            body, own = pagecsp.seal(body, embeddable=self._is_gallery_embed(),
                                     origin="/".join(PUBLIC_BASE.split("/", 3)[:3]))
            headers.update(own)
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if isinstance(body, str): body = body.encode()
        self.send_header("Content-Length", str(len(body)))
        # agent hint (RFC 8288): every JSON response points at the
        # machine-readable contract, so any client that received JSON —
        # listing, upload result, even an error — learns where /api lives
        if ctype == "application/json" and "Link" not in headers:
            headers["Link"] = f'<{PUBLIC_BASE}/api>; rel="help"'
        # Fehler-Response auf eine Anfrage MIT Body: Connection schliessen.
        # Der ungelesene Rest-Body wird sonst nach der Antwort als
        # "naechste Anfrage" geparsed (phantom-4xx/5xx auf der Folgerequest,
        # Raw-Socket bewiesen — Retro 1.45.5). Keep-Alive bleibt fuer
        # fehlerfreie und koerperlose Anfragen erhalten.
        if code >= 400:
            try:
                cl = int((self.headers or {}).get("Content-Length") or 0)
            except (TypeError, ValueError):
                cl = -1
            te = (self.headers or {}).get("Transfer-Encoding") or ""
            # chunked-Body hat keinen Content-Length, wird nie gelesen
            # (411) und vergiftet sonst equally den Socket — 1.45.6
            if cl != 0 or "chunked" in te.lower():
                self.close_connection = True
                headers.setdefault("Connection", "close")
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        # HEAD: send headers + Content-Length but no body
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                # client hung up mid-response — nothing to do
                return False
        return True

    def _rate(self, count=True):
        if not allowed(self._client_ip(), count=count):
            # 1.41.2/P1: strukturierter Code + Retry-After (Rate-Fenster)
            self._err(429, "rate limit exceeded", retry_after=60)
            return False
        return True

    @staticmethod
    def _is_trusted_peer(peer_ip):
        if peer_ip in TRUSTED_PROXIES:
            return True
        try:
            ip = ipaddress.ip_address(peer_ip)
            return any(ip in net for net in _PROXY_NETS)
        except ValueError:
            return False

    def _client_ip(self):
        """Real client IP. Only trusts forwarded headers when the direct
        socket peer is a trusted proxy (loopback/private or THROWAWAY_TRUSTED_PROXIES).
        Prefers X-Real-IP (overwritten by nginx); for X-Forwarded-For picks the
        rightmost untrusted hop so client-spoofed leftmost entries cannot
        bypass rate limits, cooldowns, or spam-flag deduplication."""
        peer = self.client_address[0]
        if not self._is_trusted_peer(peer):
            return peer
        xri = (self.headers.get("X-Real-IP") or "").strip()
        if xri:
            return xri
        xff = self.headers.get("X-Forwarded-For")
        if xff:
            ips = [p.strip() for p in xff.split(",") if p.strip()]
            if ips:
                if TRUSTED_PROXY_HOPS > 0:
                    return ips[max(0, len(ips) - TRUSTED_PROXY_HOPS)]
                for cand in reversed(ips):
                    if not self._is_trusted_peer(cand):
                        return cand
                return ips[-1]
        return peer

    _WEB_CRAWLERS = (
        "googlebot", "bingbot", "duckduckbot", "applebot", "yandex",
        "baiduspider", "slurp", "oai-searchbot", "perplexitybot",
        "claudebot", "gptbot", "chatgpt-user", "ahrefsbot", "semrushbot",
    ) + og.CRAWLER_UAS

    def _is_agent(self):
        """True if the requester looks like a non-browser CLI/script client
        (curl/wget/python/agent). Browsers AND web/search/social crawlers
        receive HTML (with canonical, meta description, OG, JSON-LD)."""
        ua = self.headers.get("User-Agent", "").lower()
        if not ua:
            return True
        browsers = ("mozilla", "chrome", "safari", "firefox", "edge", "opera")
        if any(b in ua for b in browsers):
            return False
        if any(c in ua for c in self._WEB_CRAWLERS):
            return False
        return True


    def _want_slug(self, qp):
        """(ok, slug) — 1.68.0: slug=1 / slug=0 overrides the UA heuristic
        (browser: slug by default; agent: hex-16). Default = heuristic.
        Rate limit (all methods) guards the smaller address space."""
        s = (qp.get("slug") or [""])[0].strip().lower()
        if s in ("1", "true", "yes", "on"):
            return True, True
        if s in ("0", "false", "no", "off"):
            return True, False
        if s:
            return False, f"invalid slug flag: {s!r} (use slug=1 or slug=0)"
        return True, not self._is_agent()

    def _want_listed(self, qp):
        """(ok, listed) — 1.76.0: ?listed=1 publishes an upload in the public
        index /browse (dirs: in /d, as before). ?listed=0 or no flag keeps it
        unlisted — an ordinary upload is a secret URL. Any other value is a
        400: an unknown flag must never fall through as a silent upload."""
        vals = qp.get("listed", [])
        if not vals:
            return True, False
        v = vals[-1].strip().lower()
        if v in ("1", "true", "yes", "on", ""):
            return True, True
        if v in ("0", "false", "no", "off"):
            return True, False
        return False, f"invalid listed flag: {v!r} (use listed=1 or listed=0)"

    def _wants_agent_repr(self):
        """P6 (sota): ?json=1 erzwingt die Agent-/JSON-Ansicht, ?html=1 die
        Browser-/HTML-Ansicht — auch gegen die UA-Heuristik (Custom-UAs und
        Parser bekommen sonst die falsche Representation). Default: UA."""
        q = self.path.split("?", 1)[1] if "?" in self.path else ""
        # exakte Params — Substring ("json=1" in q) matchte auch ?notjson=1
        params = set(kv for kv in q.split("&") if "=" in kv)
        if "json=1" in params:
            return True
        if "html=1" in params:
            return False
        return self._is_agent() or self._accepts_data()

    def _accepts_data(self):
        """1.99.19: a reader that asks for data by Accept gets it, whatever its
        User-Agent. Web fetch tools look like a browser but name text/markdown;
        a browser never does, and it always names text/html."""
        if self.command not in ("GET", "HEAD"):
            return False
        accept = (self.headers.get("Accept") or "").lower()
        return "text/markdown" in accept or ("text/html" not in accept and any(
            t in accept for t in ("application/json", "text/plain")))

    def _wants_md_render(self):
        """Browser (non-agent UA, Accept: text/html) and no raw escape?
        ?raw=1 / ?download=1 always opt out. Agents always get raw."""
        if self._is_agent() or self._accepts_data():
            return False
        query = self.path.split("?", 1)[1] if "?" in self.path else ""
        if "raw=1" in query or "download=1" in query:
            return False
        return ("text/html" in (self.headers.get("Accept") or "")
                or og.is_crawler(self.headers.get("User-Agent")))       # Twitterbot sends */*

    def _maybe_serve_markdown(self, fp, ctype, orig, fid, meta=None, edit_url=None,
                              history_url=None, scope="file", key=None):
        """Issue throway-md-render-browser (+ 1.79.0 easy edit + default comments):
        .md files render as HTML for browsers; agents and ?raw=1 keep getting raw bytes.
        Returns True when the request was handled here."""
        if not self._wants_md_render():
            return False
        kind = ctype.partition("/")[0]
        if kind in ("image", "video", "audio"):
            return self._media_page(kind, fp, ctype, orig or fid, meta, scope, key)
        name = (orig or fid or "").lower()
        plain = not (ctype == "text/markdown" or name.endswith((".md", ".markdown")))
        try:
            # 1.99.5: other text opens as a page, too, so people find Edit and
            # Copy link. Pages stay pages, preview fetches have their own card.
            if plain and (self._framed() or not _is_editable(ctype) or guard.is_document_html(ctype)
                          or og.is_crawler(self.headers.get("User-Agent")) or os.path.getsize(fp) > TEXT_PAGE_MAX):
                return False
            with open(fp, "rb") as f:
                text = f.read().decode("utf-8", "strict" if plain else "replace")
        except (OSError, UnicodeDecodeError):       # not UTF-8: the file as it is
            return False
        from throway import mdrender
        fname = (orig or fid or "markdown").rsplit("/", 1)[-1]
        base_path = PREFIX + self._public_path()    # nginx strips the prefix; without it Raw was a dead link
        raw_url = base_path + "?raw=1"
        og_ctx = {"url": og.canonical(PUBLIC_BASE, PREFIX, base_path)}
        _q = self.path.split("?", 1)[1] if "?" in self.path else ""
        cmt_html = self._comments_html(meta, scope, key or fid)
        nonce = secrets.token_urlsafe(16)
        csp = self._page_csp(nonce)
        self._send(200, mdrender.render(text, title=fname, raw_url=raw_url,
                                        og=og_ctx, edit_url=edit_url,
                                        history_url=history_url,
                                        comments_html=cmt_html,
                                        csp_nonce=nonce, plain=plain,
                                        back_url=f"{PREFIX}/{DIR_NS}/{key}?listing=1" if scope == "dir" and key else PREFIX + "/",
                                        list_edit=bool(edit_url) and not ((meta or {}).get("write_token") and not meta.get("open"))),
                   "text/html; charset=utf-8",
                   {"Vary": "User-Agent, Accept",
                    "Content-Security-Policy": csp,
                    "Referrer-Policy": "no-referrer"})
        return True

    def _serve_secret(self, fid, meta):
        """1.99.7: the page that decrypts. Nothing but ?raw=1 gets the bytes."""
        url, limit = f"{PUBLIC_BASE}/{fid}", views.left(meta)
        hdrs = {"Cache-Control": "no-store", "Vary": "User-Agent, Accept", "Referrer-Policy": "no-referrer"}
        if og.is_crawler(self.headers.get("User-Agent")):
            return self._send(200, secretnote.card(url), "text/html; charset=utf-8", hdrs)
        if self._is_agent() or self._accepts_data() or "text/html" not in (self.headers.get("Accept") or ""):
            return self._send(200, secretnote.describe(url, limit, _fmt_exp(meta.get("expires"))), "application/json", hdrs)
        nonce = secrets.token_urlsafe(16)
        return self._send(200, secretnote.page(PREFIX, limit, meta.get("expires"), nonce), "text/html; charset=utf-8",
                          {**hdrs, "Content-Security-Policy": self._page_csp(nonce)})

    @staticmethod
    def _page_csp(nonce):
        return ("default-src 'none'; style-src 'self' 'unsafe-inline'; "
                f"script-src 'self' 'nonce-{nonce}'; connect-src 'self'; "
                "img-src 'self' data:; media-src 'self'; form-action 'none'; "
                "frame-ancestors 'none'; base-uri 'none'")

    def _framed(self):
        """Embedded somewhere: that place wants the file, our pages refuse frames."""
        return self.headers.get("Sec-Fetch-Dest") in ("iframe", "frame", "embed", "object")

    def _comments_html(self, meta, scope, key):
        if (meta is None or "comments=0" in self.path.partition("?")[2]
                or og.is_crawler(self.headers.get("User-Agent", "")) or not comments.enabled_for(meta)):
            return ""
        return comments.client_snippet(PREFIX, api_path=f"{PREFIX}/{DIR_NS}/{key}/comments" if scope == "dir"
                                       else f"{PREFIX}/{key}/comments")

    def _media_page(self, kind, fp, ctype, name, meta, scope, key):
        """1.99.6: an image, video or audio link opens as a page like any other
        upload. <img>, players, frames, scripts and ?raw=1 get the file."""
        from throway import mdrender
        if (self._framed() or self.headers.get("Range") or og.is_crawler(self.headers.get("User-Agent"))
                or kind == "image" and ctype not in _PAGE_IMAGES):
            return False
        path, name = PREFIX + self._public_path(), (name or "file").rsplit("/", 1)[-1]
        link = og.canonical(PUBLIC_BASE, PREFIX, self._public_path())
        nonce, size = secrets.token_urlsafe(16), os.path.getsize(fp)
        facts = f"{kind.capitalize()} \u00b7 {_fmt_size(size)}"
        self._send(200, mdrender.media_page(
            kind, name, facts, path + "?raw=1", link, path + "?download=1", nonce,
            back_url=f"{PREFIX}/{DIR_NS}/{key}?listing=1" if scope == "dir" and key else PREFIX + "/",
            card=og.meta(title=name, description=facts, url=link, image=og.image_for(link, ctype, size)),
            comments_html=self._comments_html(meta, scope, key) if key else ""),
            "text/html; charset=utf-8",
            {"Vary": "User-Agent, Accept", "Referrer-Policy": "no-referrer", "Content-Security-Policy": self._page_csp(nonce)})
        return True

    def _serve_file(self, fp, ctype, orig, force_dl, fid, cache=None, renderable=True,
                    meta=None, scope=None, key=None):
        """Serve a single stored file (inline or attachment). Agents also get
        a Link hint pointing at the machine-readable contract. One handle for
        size, ETag and body: a write in between cannot mix versions (1.86.1)."""
        try:
            f = open(fp, "rb")
        except OSError:
            return self._err(404, "not found")
        with f:
            return self._serve_open(f, fp, ctype, orig, force_dl, fid, cache, renderable,
                                    meta, scope, key)

    def _serve_open(self, f, fp, ctype, orig, force_dl, fid, cache, renderable, meta, scope, key):
        size = os.fstat(f.fileno()).st_size
        if self._file_card(f, ctype, orig or fid, size):
            return
        is_inline = any(ctype.startswith(p) for p in INLINE_TYPES)
        # 1.71.0: HTML ohne Identitaet im Manifest ist ein Download, keine Seite
        if not renderable and guard.is_document_html(ctype):
            force_dl = True
        hint = {'Link': f'<{PUBLIC_BASE}/api>; rel="help"'} if self._is_agent() else None
        # 1.79.1: Compute whether the response is the comments-injected browser
        # variant BEFORE If-None-Match, and give that variant its own ETag
        # ("<raw>-cmt"). Otherwise browsers that cached the raw HTML before
        # 1.79.0 (or before ?comments=1) match If-None-Match -> 304 and stay
        # stuck on the uninjected page without the Comments button.
        _q = self.path.split("?", 1)[1] if "?" in self.path else ""
        _ua = self.headers.get("User-Agent", "")
        _is_crawler = og.is_crawler(_ua)
        _eff_scope = scope or self._file_scope()
        _inject_cmt = (
            not force_dl and is_inline and ctype == "text/html"
            and (_eff_scope == "dir" or _eff_scope == "file" and self._browser_nav())
            and not self._is_agent()
            and not _is_crawler
            and "raw=1" not in _q and "comments=0" not in _q
            and not (self.headers.get("Range") or "").strip()
            and meta is not None and not self._framed()
        )
        # 1.89.0: Vorschau hinter der Warnseite — ohne Skripte, nie im Cache
        if self._previewing() and not force_dl and guard.is_document_html(ctype):
            return self._send(200, f.read(), ctype if "charset" in ctype else ctype + "; charset=utf-8",
                              dict(warnpage.PREVIEW_HEADERS))
        # 1.62.0: starker ETag + If-None-Match -> 304 (Bedingungale GETs)
        raw_etag = _etag_open(f, fp)
        etag = f'"{raw_etag.strip(chr(34))}-v{VERSION}{"-cmt" if comments.enabled_for(meta) else ""}"' if _inject_cmt else raw_etag
        inm = (self.headers.get("If-None-Match") or "").strip()
        if inm and _etag_match(inm, etag):
            self.send_response(304)
            self.send_header("ETag", etag)
            if _inject_cmt:
                self.send_header("Vary", "User-Agent")
            for k, v in (hint or {}).items():
                self.send_header(k, v)
            if cache:
                self.send_header("Cache-Control", cache)
            self.end_headers()
            return
        # Social-card crawlers (Twitterbot & co.) get the page bytes PLUS
        # og:/twitter: meta injected — real browsers/agents stay untouched.
        # ?raw=1 is the byte-exact escape: no injection either.
        if (not force_dl and is_inline and ctype == "text/html"
                and "raw=1" not in _q
                and _is_crawler):
            return self._serve_html_card(f.read(), orig, fid, meta=meta)
        if _inject_cmt:
            return self._serve_html_comments(f.read(), etag, cache, _eff_scope, key=key, meta=meta)
        # 1.74.0: Range -> 206. Ein Video im Browser seekt (und Safari
        # spielt ueberhaupt) nur mit Byte-Ranges. Gilt fuer jeden File-Serve
        # (Single, Bundle-Datei, Dir-Datei — ein Pfad). If-Range mit
        # veraltetem ETag, malformed, mehrere Ranges, Start jenseits der
        # Ressource: der volle 200 (siehe _parse_range).
        rng = None
        raw_range = (self.headers.get("Range") or "").strip()
        if raw_range:
            if_range = (self.headers.get("If-Range") or "").strip()
            if not if_range or _etag_match(if_range, etag):
                rng = _parse_range(raw_range, size)
        status = 206 if rng else 200
        length = size if rng is None else rng[1] - rng[0] + 1
        if force_dl or not is_inline:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            fname = _safe_name(orig) or fid
            self.send_header("Content-Disposition", _disposition("attachment", fname))
            self.send_header("Referrer-Policy", "no-referrer")
        else:
            ct = ctype
            if ctype.startswith("text/") and "charset" not in ctype:
                ct = ctype + "; charset=utf-8"
            self.send_response(status)
            self.send_header("Content-Type", ct)
            self.send_header("Content-Length", str(length))
            if ctype.startswith(("video/", "audio/")):
                # 1.74.0/1.75.0: im nativen Player oeffnen, Name fuer "sichern" behalten
                fname = _safe_name(orig) or fid
                self.send_header("Content-Disposition", _disposition("inline", fname))
            else:
                self.send_header("Content-Disposition", "inline")
            for k, v in guard.security_headers(ctype, scope=self._file_scope()).items():
                self.send_header(k, v)
        self.send_header("ETag", etag)
        for k, v in (hint or {}).items():
            self.send_header(k, v)
        if cache:
            self.send_header("Cache-Control", cache)
        self.send_header("Accept-Ranges", "bytes")
        if rng:
            self.send_header("Content-Range", f"bytes {rng[0]}-{rng[1]}/{size}")
        self.end_headers()
        if self.command != "HEAD":
            f.seek(rng[0] if rng else 0)
            remaining = length
            while remaining > 0 and (c := f.read(min(65536, remaining))):
                self.wfile.write(c)
                remaining -= len(c)

    def _serve_html_comments(self, html, etag, cache, scope, key=None, meta=None):
        """Browser variant of an inline text/html serve (1.79.0, single files
        since 1.99.6): the bar on top, comments.js when comments are on."""
        html = self._with_bar(html, PREFIX + self._public_path(), scope, key, meta)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.send_header("Content-Disposition", "inline")
        for k, v in guard.security_headers("text/html", scope="dir").items():
            self.send_header(k, v)
        self.send_header("ETag", etag)
        self.send_header("Vary", "User-Agent")
        if cache:
            self.send_header("Cache-Control", cache)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(html)

    def _with_bar(self, html, path, scope, key, meta):
        from throway import htmlscan, mdrender
        # our own page for a shared link; or the author wants the page as it is
        if html.startswith(guard.LINK_DOC_HEAD) or comments._opted_out(html):
            return html
        if key and comments.enabled_for(meta):
            html = comments.inject_client(html, PREFIX, api_path=f"{PREFIX}/{DIR_NS}/{key}/comments" if scope == "dir"
                                          else f"{PREFIX}/{key}/comments")
        if not mdrender.MD_EDIT_BAR:
            return html
        base = f"{PREFIX}/{DIR_NS}/{key}" if scope == "dir" else path
        bar = mdrender.html_bar(
            og.canonical(PUBLIC_BASE, PREFIX, self._public_path()), raw_url=path + "?raw=1", history_url=base + "/history",
            edit_url=None if (meta or {}).get("retain") else path + "?edit=1",
            back_url=base + "?listing=1" if scope == "dir" else PREFIX + "/")
        at = htmlscan.first_tag_end("body", html)
        return html[:at] + bar + html[at:] if at else html + bar

    def _file_card(self, f, ctype, name, size):
        """1.99.0: X & co. show nothing for a bare file. They get a page with
        a card instead; ?raw=1 stays the file. True = answered."""
        q = self.path.partition("?")[2].split("&")
        if (not og.wants_file_card(self.headers.get("User-Agent")) or self.headers.get("Range")
                or any(kv.startswith(("raw=", "download=", "thumb=")) for kv in q)
                or guard.is_document_html(ctype)):               # pages have their own card, anonymous HTML has none
            return False
        url = og.canonical(PUBLIC_BASE, PREFIX, self.path.partition("?")[0])
        kind = {"image": "Image", "video": "Video", "audio": "Audio", "text": "Text"}.get(ctype.partition("/")[0], "File")
        desc = f"{'PDF' if ctype == 'application/pdf' else kind} \u00b7 {_fmt_size(size)}"
        if ctype == "text/plain":
            desc = og.md_brief(f.read(4000).decode("utf-8", "replace")) or desc
        self._send(200, og.page(name.rsplit("/", 1)[-1], desc, url, og.image_for(url, ctype, size)),
                   "text/html; charset=utf-8", {"Vary": "User-Agent"})
        return True

    def _serve_html_card(self, html, orig, fid, meta=None):
        """Crawler variant of an inline text/html serve (1.54.0): the file's
        own bytes with og:/twitter: meta injected into <head> — unless the
        page carries its own card tags (the uploader's og: wins). Title and
        description come from the page's own <title>/<meta description>
        when present. Browsers and agents never take this path."""
        if not og.has_card(html):
            fname = _safe_name(orig) or fid
            title = og.page_title(html, fallback=fname)
            desc = og.page_description(html) or (
                "HTML page hosted on throway — opens live in the browser.")
            url = og.canonical(PUBLIC_BASE, PREFIX, self.path.split("?", 1)[0])
            html = og.inject(html, og.meta(title=title, description=desc,
                                           url=url))
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.send_header("Content-Disposition", "inline")
        for k, v in guard.security_headers("text/html", scope=self._file_scope()).items():
            self.send_header(k, v)
        self.send_header("Vary", "User-Agent")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(html)

    def _serve_thumb(self, fpath, ctype, px=None, fallback=True):
        """Serve ?thumb[=N]: a small cached WebP preview for images.
        Generated lazily on first request, cached on disk as <file>.thumb
        (or <file>.thumb<N> for a srcset candidate width) so the CPU cost
        is paid once per file+width, not per view. Falls back to the
        original bytes if the type isn't thumbable (SVG) or generation
        fails, so <img src='…?thumb=1'> always shows something.
        fallback=False (once=1 files, 1.87.4): 404 instead — a preview must
        not hand out the content past the one read."""
        tp = fpath + (".thumb" if not px else f".thumb{int(px)}")
        usable = _is_thumbable(ctype) and os.path.isfile(tp)
        if _is_thumbable(ctype) and not usable:
            try:
                _make_thumb(fpath, tp, px)
                usable = True
            except Exception:
                usable = False
                try:
                    os.remove(tp)
                except OSError:
                    pass
        if not usable and not fallback:
            return self._err(404, "no preview")
        path, ct = (tp, "image/webp") if usable else (fpath, ctype or "application/octet-stream")
        try:
            size = os.path.getsize(path)
        except OSError:
            return self._err(404, "not found")
        self.send_response(200)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "public, max-age=3600")
        # 1.82.0: der Fallback liefert Originalbytes — nie ohne Schutz-Header,
        # und was kein Bild ist, oeffnet sich hier nicht als Seite
        for k, v in guard.security_headers(ct).items():
            self.send_header(k, v)
        if not ct.startswith("image/"):
            self.send_header("Content-Disposition", "attachment")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as f:
            while c := f.read(65536):
                self.wfile.write(c)

    def _serve_bundle_index(self, index_path, dirpath, fid):
        """Serve a bundle's index.html to a browser, injecting a <base> tag
        so relative sub-resource URLs resolve against /<fid>/ instead of the
        parent path (fixes 404s for style.css/app.js/img in multi-file
        bundles viewed at /<fid> with no trailing slash)."""
        with open(index_path, "rb") as f:
            html = f.read()
        base = f'<base href="{PREFIX}/{fid}/">'
        # inject right after <head> (case-insensitive) or before <html>/start
        head = htmlscan.first_tag_end("head", html)
        if head:
            html = html[:head] + base.encode() + html[head:]
        else:
            # no <head>: prepend a minimal one with the base tag
            html = b"<head>" + base.encode() + b"</head>" + html
        crawler = og.is_crawler(self.headers.get("User-Agent", ""))
        if crawler and not og.has_card(html):
            url = og.canonical(PUBLIC_BASE, PREFIX, self.path.split("?", 1)[0])
            html = og.inject(html, og.meta(
                title=og.page_title(html, fallback="bundle " + fid),
                description=("HTML bundle hosted on throway — "
                             "opens live in the browser."),
                url=url))
        if self._previewing():
            return self._send(200, html, "text/html; charset=utf-8", dict(warnpage.PREVIEW_HEADERS))
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.send_header("Content-Disposition", "inline")
        for k, v in guard.security_headers("text/html", scope="bundle").items():
            self.send_header(k, v)
        # agents get the zip, browsers the page, crawlers injected meta
        self.send_header("Vary", "User-Agent")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(html)

    def _serve_bundle_zip(self, dirpath, fid):
        """Stream the whole bundle as a zip (for agents / ?download=1).
        Writes to a temp file so we don't hold the whole zip in RAM, then
        streams it out in chunks."""
        import tempfile
        tmp = tempfile.NamedTemporaryFile(prefix="throwayzip_", suffix=".zip", delete=True)
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for f in _storage.names(dirpath):
                if f.endswith((".meta", ".history", ".thumb", ".thumbtmp")):
                    continue
                try:
                    z.write(os.path.join(dirpath, f), arcname=f)
                except FileNotFoundError:
                    continue        # parallel geloescht
        size = tmp.tell()
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(size))
        self.send_header("Content-Disposition",
                         f'attachment; filename="{fid}.zip"')
        self.end_headers()
        if self.command == "HEAD":
            tmp.close()
            return
        tmp.seek(0)
        try:
            while True:
                chunk = tmp.read(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)
        finally:
            tmp.close()

    def _bundle_listing(self, dirpath, fid):
        """Simple HTML file listing for a bundle with no index.html
        (mobile-friendly, with lazy image thumbnails)."""
        m = _bundle_meta(dirpath, fid) or {}
        rows = []
        for f in _storage.names(dirpath):
            if f.endswith(".meta") or f.endswith(".thumb") or f.endswith(".thumbtmp"):
                continue
            fp = os.path.join(dirpath, f)
            if os.path.isfile(fp):
                ct = m.get("files", {}).get(f) or mimetypes.guess_type(f)[0] or "application/octet-stream"
                rows.append((f, _storage.size(fp) or 0, ct))
        lis = "\n".join(
            "<li>"
            + (f'<img class=thumb src="{_html_escape(quote(f))}?thumb=1" alt="" loading=lazy decoding=async width=44 height=44>'
               if ct.startswith("image/") else "")
            + f'<a href="{_html_escape(quote(f))}">{_html_escape(f)}</a>'
            + f'<span class=sz>{_fmt_size(s)}</span></li>'
            for f, s, ct in rows)
        hint = _agent_hint(
            f"curl -A curl {PUBLIC_BASE}/{fid}                   # bundle root: whole bundle as zip for agents",
            f"curl {PUBLIC_BASE}/{fid}/<file>                # fetch one file",
            f"curl -OJ '{PUBLIC_BASE}/{fid}?download=1'      # force the zip download",
            f"curl {PUBLIC_BASE}/api                         # full machine-readable API",
        )
        h = ("<!doctype html><html lang=en><head><meta charset=utf-8>"
             f"{_META_MOBILE}"
             f"<base href='{PREFIX}/{fid}/'>"
             f"<title>{len(rows)} files — throway</title>"
             f"<style>{_BASE_CSS}</style></head><body><main>{theme.header(PREFIX)}"
             f"<h1>{len(rows)} files</h1><p class=sub>Bundle {fid} &#183; {_fmt_size(sum(r[1] for r in rows))}</p><ul>{lis}</ul>"
             "<div style='margin-top:1.4rem'>"
             f"<a class=btn href='?download=1'>Download as zip</a> {theme.share(f'{PUBLIC_BASE}/{fid}')}"
             "</div>"
             f"{hint}{theme.SHARE_JS}"
             "</main></body></html>")
        self._send(200, h, "text/html")

    def do_HEAD(self):
        """HEAD = GET headers without the body. Route through do_GET."""
        self.do_GET()

    def do_GET(self):
        # ?thumb=N requests (N ∈ 1|160|320|640) are cached micro-WebPs; a
        # gallery page fires 60+ of them (srcset wählt pro Feld EINE Breite),
        # so they stay OUTSIDE the rate counter (full images, uploads and
        # API calls still count). Two full gallery pages per minute would
        # otherwise 429 from request #101.
        # 1.39.3-Fix: der Test prüfte literal "thumb=1" — die seit 1.39.2
        # ausgelieferten srcset-Breiten thumb=320/thumb=640 fielen dadurch
        # UNTER den Zähler und 429ten jede Galerie ab Request #101
        # (Sichtbar als ~30 s Leerlauf beim Galerie-Laden).
        _q = self.path.split("?", 1)[1] if "?" in self.path else ""
        if not self._rate(count="thumb=" not in _q): return
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        if path.startswith("/api/auth/"):
            qp = {}
            for kv in (self.path.split("?", 1)[1] if "?" in self.path else "").split("&"):
                k, _, v = kv.partition("=")
                qp.setdefault(k, []).append(v)
            r = self._auth_get(path, qp)
            if r is not False:
                return r
        if path.startswith("/assets/"):
            return self._serve_asset(path)
        if path in ("/", ""):
            if self._wants_agent_repr():
                return self._home_help()
            return self._index()
        if path == "/api":
            return self._api()
        if path == "/sitemap.xml":
            return self._sitemap()
        if path == "/robots.txt":
            return self._robots()
        if path == "/llms.txt":                      # 1.99.19: where many agents look first
            return self._home_help()
        if path == "/write_for_agents":
            return self._write_for_agents()
        if path == "/copy_for_agents":
            return self._copy_for_agents()
        if path == "/releases":
            return self._releases()
        if path == "/help":
            return self._help()
        if path.startswith("/help/"):
            key = path[len("/help/"):]
            if key:
                return self._help_topic(key)
            return self._help()
        # --- dirs: /d (listing) and /d/<key>[/<file>|/history] ---
        if path == "/" + DIR_NS:
            return dirs.listing_browse(self._kit())
        # --- unified public search & index: /browse?q=&type=&tag=&sort=&order= ---
        if path == "/browse":
            return browse.get(self._kit(), self.path.split("?", 1)[1] if "?" in self.path else "",
                              ttl_hours=TTL_HOURS)
        # --- 1.78.0: admin moderation dashboard (/admin) ---
        if path == "/report":
            return warnpage.report_page(self._kit())
        if path == "/admin":
            return moderation.get_admin(self._kit(), ttl_hours=TTL_HOURS)
        # --- pics: event gallery — /pics, /pics/i/<id>, /pics/<secret>/… ---
        pics_parts = path.lstrip("/").split("/")
        if pics_parts and pics_parts[0] == pics.NS:
            return pics.get(self._kit(), pics_parts[1:],
                            self.path.split("?", 1)[1] if "?" in self.path else "")
        parts = path.lstrip("/").split("/")
        if parts and parts[0] == DIR_NS and len(parts) >= 2 and parts[1]:
            # 1.66.0: /d/<key>/comments[/<id>] — vor dem File-Dispatch, sonst
            # wuerde ein File namens "comments" die Route schlucken
            if len(parts) == 3 and parts[2] == "comments":
                return comments.get(self._kit(), parts[1],
                                    self.path.split("?", 1)[1] if "?" in self.path else "")
            if any(parts[3:]):
                return self._err(404, "not found", hint=self._dir_path_hint(parts))
            return dirs.get(self._kit(), parts[1], parts[1:],
                            self.path.split("?", 1)[1] if "?" in self.path else "")
        parts = path.lstrip("/").split("/")
        fid = parts[0]
        if not fid or fid.endswith(".meta") or fid.endswith(".thumb") or fid.endswith(".thumbtmp"):
            return self._err(404, "not found")
        query = self.path.split("?", 1)[1] if "?" in self.path else ""
        force_dl = "download=1" in query
        now = time.time()

        # --- bundle / dir directory ---
        dirpath = os.path.join(ROOT, os.path.basename(fid))
        if (parts[1:] == ["comments"] and os.path.isdir(dirpath)
                and not os.path.isfile(os.path.join(dirpath, "comments"))):      # 1.99.19: was 404 for bundles
            return comments.get(self._kit(), fid, query, scope="file", ttl_hours=TTL_HOURS)
        if os.path.isdir(dirpath):
            m = _bundle_meta(dirpath, fid)
            if not (m or {}).get("retain"):
                expires = (m or {}).get("expires")
                if expires is None:
                    expires = os.path.getmtime(dirpath) + TTL_HOURS * 3600
                if expires < now:
                    _storage.remove_tree(dirpath, ROOT)
                    return self._gone("expired")
            is_dir = (m or {}).get("type") == "dir"
            # /<fid>/<file>
            if len(parts) >= 2 and parts[1]:
                fname = os.path.basename(unquote(parts[1]))
                if not fname or fname.endswith(".meta") or fname.endswith(".thumb") or fname.endswith(".thumbtmp"):
                    return self._err(404, "not found")
                fpath = os.path.join(dirpath, fname)
                if not os.path.isfile(fpath):
                    return self._err(404, "not found")
                ctype = (m or {}).get("files", {}).get(fname)
                if not ctype:
                    ctype = mimetypes.guess_type(fname)[0] or "application/octet-stream"
                if "thumb=1" in query:
                    return self._serve_thumb(fpath, ctype)
                if self.command == "GET" and (m or {}).get("listed") and not self._previewing():
                    browse.record_view(ROOT, "dir" if is_dir else "bundle", fid)
                if self._maybe_serve_markdown(fpath, ctype, fname, fname):
                    return
                if (guard.is_document_html(ctype) and not force_dl
                        and warnpage.gate(self._kit(), "dir" if is_dir else "bundle", fid, m, fname)):
                    return
                return self._serve_file(fpath, ctype, fname, force_dl, fname,
                                       renderable=guard.renderable(m))
            # dir root: JSON listing for agents, HTML for browsers, zip on ?zip=1
            if is_dir:
                if force_dl or "zip=1" in query or self._wants_agent_repr():
                    # agents get JSON listing; ?zip=1 / ?download=1 get zip
                    if "zip=1" in query or force_dl:
                        return self._serve_bundle_zip(dirpath, fid)
                    return dirs.response(self._kit(), fid, dirpath, m)
                # BUGFIX: was _dir_listing(dirpath, fid) — wrong arity, crashed
                # for browsers with a 500 on the legacy /<dir-id> path
                return dirs.listing(self._kit(), fid, dirpath, m)
            # bundle root
            if self.command == "GET" and (m or {}).get("listed") and not self._previewing():
                browse.record_view(ROOT, "bundle", fid)
            # 1.71.0: nicht renderables Bundle = Zip fuer alle (kein index.html)
            if force_dl or self._is_agent() or not guard.renderable(m):
                return self._serve_bundle_zip(dirpath, fid)
            index = os.path.join(dirpath, "index.html")
            if os.path.isfile(index):
                if warnpage.gate(self._kit(), "bundle", fid, m, "index.html"):
                    return
                return self._serve_bundle_index(index, dirpath, fid)
            return self._bundle_listing(dirpath, fid)

        # 1.79.0: GET /<id>/comments — element-bound comments on single files & bundles
        if len(parts) == 2 and parts[1] == "comments" and parts[0] not in (DIR_NS, pics.NS):
            return comments.get(self._kit(), parts[0], query, scope="file", ttl_hours=TTL_HOURS)

        # 1.64.0: GET /<id>/history — History einer Einzeldatei (vorher fiel
        # der Pfad in den Datei-Serve und lieferte die Datei selbst)
        if len(parts) == 2 and parts[1] == "history" and os.path.isfile(_id_path(parts[0])):
            return self._fid_history_view(parts[0])

        # --- single file ---
        fp = _id_path(fid)
        if not os.path.isfile(fp):
            return self._err(404, "not found")
        mp = fp + ".meta"
        if not _meta_retained(mp):
            expires = None
            if os.path.isfile(mp):
                try:
                    with open(mp, "r", encoding="utf-8") as _f:
                        expires = json.load(_f).get("expires")
                except Exception:
                    pass
            if expires is None:
                mt = _storage.mtime(fp)
                if mt is None:              # gerade verschwunden (once=1, DELETE)
                    return self._err(404, "not found")
                expires = mt + TTL_HOURS * 3600
            if expires < now:
                _remove(fp)
                return self._gone("expired")
        ctype = "application/octet-stream"
        orig = None
        f_listed = False
        f_meta = {}
        if os.path.isfile(mp):
            try:
                with open(mp, "r", encoding="utf-8") as _f:
                    f_meta = json.load(_f) or {}
                ctype = f_meta.get("ctype") or ctype
                orig = f_meta.get("name")
                f_listed = bool(f_meta.get("listed"))
            except Exception:
                f_meta = {}
        if f_meta.get("secret") and "raw=1" not in query.split("&"):
            return self._serve_secret(fid, f_meta)
        # once=1 files: auto-delete after the first successful read, so the
        # link works exactly once (burn-after-reading). The file is removed
        # before the body is written; a concurrent second GET gets 404.
        # 1.87.4: open + remove under the lock, or parallel GETs all read it.
        # HEAD reads nothing, so it burns nothing (link checkers).
        # 1.99.16: the same for views=N, the count lives in throway/views.py
        limit = views.left(f_meta)
        if limit:
            if "thumb=1" in query:
                return self._serve_thumb(fp, ctype, fallback=False)
            # 1.99.0: posting the link in a chat must not use it up — the
            # preview fetch gets a card that gives nothing away
            if og.is_crawler(self.headers.get("User-Agent")):
                return self._send(200, og.page("One-time link" if limit == 1 else "Limited link", views.words(limit), f"{PUBLIC_BASE}/{fid}"),
                                  "text/html; charset=utf-8", {"Vary": "User-Agent", "Cache-Control": "no-store"})
            # 1.82.0: erst warnen, dann verbrennen
            if (guard.is_document_html(ctype) and not force_dl
                    and warnpage.gate(self._kit(), "file", fid, f_meta, orig, once=limit)):
                return
            try:
                data, rest = views.take(fp, _remove, read_only=self.command == "HEAD")
            except OSError:
                return self._err(404, "not found")
            hdrs = {"X-Views-Left": str(rest), "Cache-Control": "no-store", "ETag": _etag_bytes(data),
                    **({"X-Once": "1", "X-Expires": "0"} if limit == 1 else {}), **guard.security_headers(ctype)}
            if force_dl or (guard.is_document_html(ctype) and not guard.renderable(f_meta)):
                hdrs["Content-Disposition"] = _disposition("attachment", _safe_name(orig) or fid)
            self._send(200, data, ctype, hdrs)
            return
        if "thumb=1" in query:
            return self._serve_thumb(fp, ctype)
        # 1.60.0: ?edit=1 — Editor fuer Textdateien (Browser); Agenten und
        # Binaerdateien bekommen weiterhin die Rohdatei (kein Contract-Bruch).
        if "edit=1" in query and not self._is_agent():
            url = f"{PREFIX}/{fid}"
            if _is_editable(ctype):
                with open(fp, "rb") as _f:
                    content = _f.read()
                is_md = (ctype == "text/markdown"
                         or (orig or fid or "").lower().endswith((".md", ".markdown")))
                return dirs.editor_page(self._kit(), title=orig or fid, content=content,
                                        put_url=url, patch_url=url,
                                        back_url=url + "?download=1" if guard.is_document_html(ctype) else url,
                                        raw_url=url, etag=_etag_bytes(content),
                                        history_url=f"{PREFIX}/{fid}/history",
                                        markdown=is_md)
            return self._not_text_page(orig or fid, f"{PREFIX}/")
        if self.command == "GET" and f_listed and not self._previewing():
            browse.record_view(ROOT, "file", fid)
        _edit_url = (f"{PREFIX}/{fid}?edit=1" if not f_meta.get("retain") else None)
        if self._maybe_serve_markdown(fp, ctype, orig, fid, meta=f_meta,
                                      edit_url=_edit_url,
                                      history_url=f"{PREFIX}/{fid}/history",
                                      scope="file", key=fid):
            return
        if (guard.is_document_html(ctype) and not force_dl
                and warnpage.gate(self._kit(), "file", fid, f_meta, orig)):
            return
        self._serve_file(fp, ctype, orig, force_dl, fid,
                         renderable=guard.renderable(f_meta or self._meta_of(fid)),
                         meta=f_meta, scope="file", key=fid)

    def do_POST(self):
        if not self._rate(): return
        _path = self.path.split("?", 1)[0].rstrip("/")
        if _path.startswith("/api/auth/"):
            return self._auth_post(_path)
        if _path == "/browse/flag":
            return moderation.post_flag(self._kit(), ttl_hours=TTL_HOURS)
        if _path == "/admin/login":
            return moderation.post_admin_login(self._kit())
        if _path == "/admin/logout":
            return moderation.post_admin_logout(self._kit())
        if _path == "/admin/action":
            return moderation.post_admin_action(self._kit())
        if _path == "/admin" or _path.startswith("/admin/"):
            return self._err(404, "not found",
                             hint=f"admin moderation: GET {PUBLIC_BASE}/admin or POST {PUBLIC_BASE}/admin/action")
        # 1.42.x P2: Idempotenz-Key. Ein Agent, der nach Timeout wiederholt,
        # darf keine zweite Datei erzeugen. Header oder ?idem=; der Key wird
        # nur gehasht gespeichert. Treffer -> dieselbe Antwort wie beim
        # ersten Mal (sofern das Ziel noch lebt).
        idem = (self.headers.get("Idempotency-Key")
                or (unquote((self.path.split("?", 1)[1].partition("idem=")[2]
                             if "idem=" in self.path else "")).split("&")[0]))
        idem = idem.strip()[:128] if idem else None
        if idem:
            prev = _idem_get(idem)
            if prev and _idem_alive(prev.get("id", "")):
                prev = dict(prev)
                prev["idempotent_replay"] = True
                self.close_connection = True      # Body bleibt ungelesen (1.87.9)
                return self._send(200, json.dumps(prev, indent=2),
                                  "application/json", {"Connection": "close"})
        self._idem_pending = idem
        query = self.path.split("?", 1)[1] if "?" in self.path else ""
        qp = {}
        for kv in query.split("&"):
            if not kv:
                continue
            k, _, v = kv.partition("=")
            qp.setdefault(k, []).append(v)
        target = [p for p in self.path.split("?", 1)[0].split("/") if p]
        if not target or target[0] != pics.NS:
            wrong = sorted(k for k in qp if k not in _POST_FLAGS)
            if wrong:
                known = next((_GUESSED[k.lower()] for k in wrong if k.lower() in _GUESSED), None)
                return self._err(400, "unknown option: " + ", ".join(wrong), hint=(
                    "url= must be percent-encoded, its own ? and & end it otherwise" if "url" in qp
                    else f"use {known}" if known else "known: " + ", ".join(sorted(_POST_FLAGS - {"_", "json", "html", "raw"})))
                    + f" — see {PUBLIC_BASE}/help/files")
            asked = [sorted(g & set(qp)) for g in _CHANGES if g & set(qp)]
            if (target and len(asked) > 1 and not {"create", "url"} & set(qp)
                    and not (self.headers.get("Content-Type") or "").startswith("multipart/")):
                return self._err(400, "one kind of change per request: " + " / ".join("+".join(a) for a in asked),
                                 hint=f"send them one after the other; listed=, views= and ttl= go together — see {PUBLIC_BASE}/help/files")
        name_hint = None
        want_dir = ("dir=1" in query)
        share = (qp.get("share") or [""])[0].strip()
        once, bad = views.parse(qp)                  # 1.99.16: reads until it is deleted, None/0 = no limit
        if bad:
            return self._err(400, bad)
        secret = (qp.get("secret") or ["0"])[0] == "1"
        if secret and (want_dir or "create=1" in query or self.path.split("?", 1)[0].strip("/")
                       or (self.headers.get("Content-Type") or "").startswith("multipart/")):
            return self._err(400, secretnote.reject(0, multipart=True), hint=f"see {PUBLIC_BASE}/help/secret")
        tags = _parse_tags(qp.get("tag", []))
        ok, slug = self._want_slug(qp)
        if not ok:
            return self._err(400, slug)
        ok, listed = self._want_listed(qp)
        if not ok:
            return self._err(400, listed)
        ok_cmt, cmt_flag = comments.parse_flag(qp)
        if not ok_cmt:
            return self._err(400, cmt_flag)
        if "name" in qp:
            name_hint = _short_name(unquote(qp["name"][0]))

        # token-gated indefinite retention (throway.retain): a request
        # carrying a token either becomes retained or fails 401 — never
        # silently disposable. ?retain=1 without a token is a 401 too.
        retained, denied = retain.request_retention(self)
        if denied:
            return self._send(denied[0], json.dumps(denied[1]), "application/json")
        if retained and once:
            return self._err(400, "a number of views (views=, once=1) and retention are mutually exclusive")
        # once=1 gilt nur fuer Einzeldateien (Doku: "not with &share=") —
        # vorher wurde share= still angenommen und once ignoriert (Luecken-
        # Batterie 2026-10-03, Vertragsbruch /api vs Code)
        if once and share:
            return self._err(400, "a number of views and a custom link are mutually exclusive: views=, once=1 need a single file, share= makes a folder")
        path = self.path.split("?", 1)[0].rstrip("/")
        parts = path.lstrip("/").split("/")

        # --- pics: gallery upload (/pics) + admin actions (/pics/<secret>) ---
        if parts and parts[0] == pics.NS:
            return pics.post(self._kit(), parts[1:], qp)

        # POST /d/<key>?show=1 (token) -> flip a dir to a SHOW-DIR:
        # indefinite AND publicly writable. show=1 on non-dirs is a 400.
        if retained and "show=1" in query and not want_dir:
            if parts and parts[0] == DIR_NS and len(parts) == 2 and parts[1]:
                return dirs.show_flip(self._kit(), parts[1])
            return self._err(400, "show=1 applies to dirs only: POST /d/<key>?show=1")

        # POST /<id>?retain=1 (token) -> flip an existing file/bundle to
        # indefinite retention; POST /d/<key>?retain=1 flips a whole dir.
        if retained and "retain=1" in query:
            if parts and parts[0] == DIR_NS and len(parts) == 2 and parts[1]:
                return dirs.retain_flip(self._kit(), parts[1])
            if len(parts) == 1 and parts[0]:
                if parts[0] in (DIR_NS, pics.NS):
                    # reservierte Namespaces: kein Flip — und kein
                    # Fall-through in den Upload-Pfad (Retro hard-validate:
                    # POST /d?retain=1 erzeugte still retained Muell-Files)
                    return self._err(404, "not found")
                return self._retain_flip(parts[0])

        # 1.71.0: POST /<id>?render=1 bzw. POST /d/<key>?render=1 (Token ODER
        # Session) — HTML darf als Seite ausliefern. Ohne Identitaet 401.
        if "render=1" in query:
            if not self._is_authenticated():
                return self._err(401, guard.RENDER_HINT)
            if parts and parts[0] == DIR_NS and len(parts) == 2 and parts[1]:
                return dirs.render_flip(self._kit(), parts[1])
            if len(parts) == 1 and parts[0] and parts[0] not in (DIR_NS, pics.NS):
                return self._render_flip(parts[0])
            return self._err(404, "not found")

        # 1.79.0 / 1.79.2: POST /d/<key>?comments=1|0 or POST /<id>?comments=1|0 — toggle comments
        # (never intercept ?create=1: POST /d/<name>?create=1&comments=0 creates with comments OFF)
        if "comments" in qp and not want_dir and "url" not in qp and not share and "create=1" not in query:
            if parts and parts[0] == DIR_NS and len(parts) == 2 and parts[1]:
                return comments.flip(self._kit(), parts[1], qp, scope="dir")
            if len(parts) == 1 and parts[0] and parts[0] not in (DIR_NS, pics.NS):
                return comments.flip(self._kit(), parts[0], qp, scope="file", ttl_hours=TTL_HOURS)

        # 1.76.0/1.91.0: POST /<id> or /d/<key> with listed=, once=, ttl= or move=
        # changes the options of a stored object (throway/options.py). Files in
        # the body are an upload: then the flags are create flags, as before.
        if options.wanted(qp) and not want_dir and "url" not in qp and not share:
            if len(parts) == 1 and parts[0] and parts[0] not in (DIR_NS, pics.NS):
                return options.post_file(self._kit(), parts[0], qp)
            if (len(parts) == 2 and parts[0] == DIR_NS and parts[1] and "create" not in qp
                    and not self.headers.get("Content-Type", "").startswith("multipart/")):
                return options.post_dir(self._kit(), parts[1], qp)

        # POST /<id>?tag=a&tag=b&untag=c -> update tags on an existing file
        # (single-file ids only; dirs have their own tag handling at create)
        if len(parts) == 1 and parts[0] and parts[0] != DIR_NS \
                and not want_dir and "url" not in qp and not share \
                and ("tag" in qp or "untag" in qp or "name" in qp):
            return self._file_tags(parts[0], qp)

        # 1.66.0 / 1.79.0: POST /d/<key>/comments or POST /<id>/comments
        if parts and parts[0] == DIR_NS and len(parts) == 3 and parts[2] == "comments":
            return comments.post(self._kit(), parts[1], scope="dir")
        if len(parts) == 2 and parts[1] == "comments" and parts[0] not in (DIR_NS, pics.NS):
            return comments.post(self._kit(), parts[0], scope="file", ttl_hours=TTL_HOURS)

        # POST /d/<key> -> add files to an existing dir (multipart).
        # ?create=1 (1.57.0): create-or-get — ein fehlender benannter Dir
        # wird angelegt statt 404 (Skript-Flows konvergieren ohne Vorab-
        # Create-Call). Ohne create=1 antwortet der 404 fail-laut mit
        # Hint auf den Create-Endpoint (Issue dir-404-hint).
        if parts and parts[0] == DIR_NS and len(parts) == 2 and parts[1]:
            if "url" in qp:
                raw = unquote(qp["url"][0]).strip()
                if "create=1" in query or "link" in qp:
                    return self._err(400, "url= adds a copy to an existing dir — without create=1 and link=")
                if not raw.startswith(("http://", "https://")):
                    return self._err(400, "url must start with http:// or https://")
                r = dirs.add_url(self._kit(), parts[1], raw, name_hint)
                return r if r is not None else self._err(404, "dir not found")
            if "create=1" in query:
                if want_dir or share or once or "retain=1" in query or "show=1" in query:
                    return self._err(400, "create=1 (create-or-get dir upload) cannot be "
                                         "combined with dir=1, share=, once=1, retain=1 or show=1 "
                                         "— create flags belong on the create call")
                ok, reason = dirs.valid_name(parts[1])
                if not ok:
                    return self._err(400, f"invalid dir name: {reason}")
                ttl = _ttl_or_400(self, qp, kind="dir")
                if ttl is False:
                    return
                ctype = self.headers.get("Content-Type", "application/octet-stream")
                initial = None
                if ctype.startswith("multipart/form-data"):
                    payload = self._read_body()
                    if payload is None:
                        return
                    files = _parse_multipart(payload, ctype)
                    initial = [(n, d, c) for (n, d, c) in files if n]
                else:
                    length = self._content_length()
                    if length is False:
                        return
                    if length not in (None, 0):
                        if length > MAX_FILE:
                            return self._err(413, f"too large (max {MAX_FILE // (1024 * 1024)}MB)")
                        data = self.rfile.read(length)
                        # 1.58.1: Dateiname + Content-Type wie beim normalen
                        # Raw-Upload — ?name= benennt die Datei (Rueckfall:
                        # Dir-Name), Typ aus dem Namen geraten bzw. von der
                        # Request. Vorher pauschal (Dir-Name, octet-stream):
                        # ?name= ignoriert, Text-Uploads editable:false.
                        fname = name_hint or parts[1]
                        if name_hint:
                            ftype = mimetypes.guess_type(name_hint)[0] or "application/octet-stream"
                        elif ctype.startswith("multipart") or "boundary" in ctype:
                            ftype = "application/octet-stream"
                        else:
                            ftype = ctype.partition(";")[0].strip() or "application/octet-stream"
                        initial = [(fname, data, ftype)]
                return dirs.create(self._kit(), parts[1], qp, initial, retained=retained)
            r = dirs.post_add(self._kit(), parts[1])
            if r is not None:
                return r
            # Retro hard-validate: None (Dir fehlt/invalid) darf NICHT in
            # den Raw-Upload-Pfad fallen — aus einem Dir-Add wurde sonst
            # still ein Einzel-Upload mit 200.
            return self._err(404, "dir not found",
                             hint=f"create first: POST {PUBLIC_BASE}/?dir=1&name={parts[1]}"
                                  f"&write=1 (or POST {PUBLIC_BASE}/d/{parts[1]}?create=1"
                                  f" to create-or-get) — see {PUBLIC_BASE}/help/dirs")

        # 1.64.0: POST /render — Markdown -> HTML-Fragment (Editor-Preview,
        # Pipelines). Derselbe Renderer wie die .md-Seite.
        if parts == ["render"]:
            data = self._read_body()
            if data is None:
                return self._err(411, "length required")
            if len(data) > 256 * 1024:
                return self._err(413, "markdown too large to render (max 256KB)")
            from throway import mdrender
            try:
                html = mdrender.fragment(data.decode("utf-8", errors="replace"))
            except Exception:
                return self._err(400, "markdown could not be rendered")
            return self._send(200, json.dumps({"html": html}), "application/json",
                              {"Link": f'<{PUBLIC_BASE}/help/markdown>; rel="help"'})
        # 1.64.0: POST /d/<key>/<file>?rename=<new>
        if parts and parts[0] == DIR_NS and len(parts) == 3 and parts[2] and "rename" in qp:
            return dirs.rename(self._kit(), parts[1], parts[2], qp.get("rename", [""])[0])

        # 1.59.0 (affordances): nicht-Wurzel-POST, den keine Route reklamiert
        # hat, endete bisher im Raw-Upload — POST /d, /api, /help, /browse,
        # /releases, /write_for_agents, /copy_for_agents, /assets quittierten
        # 200 mit einer Junk-Datei (mit Token: Retained-Orphan). Retro
        # 2026-10-02 schloss nur /d?retain=1 und /pics; hier generisch.
        if parts and parts[0]:
            if parts[0] == DIR_NS and any(parts[3:]):
                hint = self._dir_path_hint(parts)
            elif parts[0] == DIR_NS:
                hint = (f"create a dir: POST {PUBLIC_BASE}/?dir=1[&name=<name>] — or add to "
                        f"an existing one: POST {PUBLIC_BASE}/d/<key>[?create=1]; "
                        f"see {PUBLIC_BASE}/help/dirs")
            elif parts[0] == "api":
                hint = (f"the contract is GET {PUBLIC_BASE}/api; account endpoints live under "
                        f"POST {PUBLIC_BASE}/api/auth/<register|login|verify|…>; "
                        f"see {PUBLIC_BASE}/help/account")
            else:
                hint = (f"uploads go to POST {PUBLIC_BASE}/ (root path); edit with PUT /<id>; "
                        f"endpoints: {PUBLIC_BASE}/api")
            return self._err(404, "not found", hint=hint)

        # POST /?url=<url>[&name=<name>][&link=1] -> server-side import / link doc
        if "url" in qp:
            return self._url_import(qp, tags, retained=retained, listed=listed, comments_enabled=cmt_flag, once=once)

        # POST /?dir=1[&name=<name>][&listed=1][&tag=..][&ttl=..] -> create a dir
        if want_dir:
            if once:
                return self._err(400, "Views works for single files, not for folders.")
            if "create=1" in query:
                return self._err(400, "create=1 (create-or-get dir upload) belongs on "
                                     "POST /d/<name>?create=1 — not on the create call")
            if name_hint:
                ok, reason = dirs.valid_name(name_hint)
                if not ok:
                    return self._err(400, f"invalid dir name: {reason}")
                key = name_hint
            else:
                key = dirs.new_key(slug=slug)
            ttl = _ttl_or_400(self, qp, kind="dir")
            if ttl is False:
                return
            ctype = self.headers.get("Content-Type", "application/octet-stream")
            initial = None
            if ctype.startswith("multipart/form-data"):
                payload = self._read_body()
                if payload is None:
                    return
                files = _parse_multipart(payload, ctype)
                initial = [(n, d, c) for (n, d, c) in files if n]
            else:
                length = self._content_length()
                if length is False:
                    return
                if length not in (None, 0):
                    if length > MAX_FILE:
                        return self._err(413, f"too large (max {MAX_FILE // (1024 * 1024)}MB)")
                    data = self.rfile.read(length)
                    initial = [(name_hint or "file", data, "application/octet-stream")]
            return dirs.create(self._kit(), key, qp, initial, retained=retained,
                               generated=not name_hint)

        ctype = self.headers.get("Content-Type", "application/octet-stream")
        # multipart/form-data upload (browser-friendly / -F)
        if ctype.startswith("multipart/form-data"):
            payload = self._read_body()
            if payload is None:
                return
            files = _parse_multipart(payload, ctype)
            named = [(n, d, c) for (n, d, c) in files if n]
            if not named:
                return self._err(400, "no file part in multipart body")
            # multiple files -> bundle
            if len(named) > 1:
                if once:                             # was ignored: the bundle stayed readable
                    return self._err(400, "Views works for single files. Upload them one by one.")
                ttl = _ttl_or_400(self, qp)          # 1.99.10: bundles ignored ttl=
                if ttl is False:
                    return
                return self._store_bundle(named, retained=retained, slug=slug, listed=listed,
                                          comments_enabled=cmt_flag, ttl_seconds=ttl)
            n, d, c = named[0]
            ttl = _ttl_or_400(self, qp, kind="dir" if share else "file")
            if ttl is False:
                return
            if share:
                return dirs.share_store(self._kit(), d, _short_name(n), c, share, ttl,
                                         retained=retained, comments_enabled=cmt_flag, listed=listed)
            return self._store(d, _short_name(n), c, tags, ttl_seconds=ttl, once=once,
                               retained=retained, slug=slug, listed=listed, comments_enabled=cmt_flag)

        # raw-body upload: body is the file content
        length = self._content_length()
        if length is False:
            return
        if length is None:
            return self._err(411, "length required")
        cap = media.cap_for(mimetypes.guess_type(name_hint)[0] if name_hint else None)
        if length > cap:
            return self._err(413, f"too large (max {media.human_compact(cap)})")
        if length > MAX_FILE and not media.acquire_big():     # 1.75.0: Hoerbuch-Koerper sitzen ganz im RAM
            return self._err(429, "large upload slots busy",
                             retry_after=media.BIG_RETRY_AFTER,
                             hint="bodies above the ordinary file size are read whole into memory; "
                                  "only a few fit at once — retry unchanged after Retry-After "
                                  f"({PUBLIC_BASE}/help/audio)")
        if length > MAX_FILE:
            self._big_slot = True
        data = self.rfile.read(length)
        if name_hint:
            ctype = mimetypes.guess_type(name_hint)[0] or "application/octet-stream"
        else:
            if ctype.startswith("multipart") or "boundary" in ctype:
                ctype = "application/octet-stream"
            elif ctype.startswith("application/x-www-form-urlencoded"):   # 1.99.19: curl -d labels any text like this
                try:
                    data.decode("utf-8")
                    ctype = "text/plain"
                except UnicodeDecodeError:
                    ctype = "application/octet-stream"
        ttl = _ttl_or_400(self, qp, single=not share)
        if ttl is False:
            return
        if secret:
            why = secretnote.reject(len(data), listed=listed, share=share, retain=retained, tag=tags, comments=cmt_flag)
            if why:
                return self._err(400, why, hint=f"see {PUBLIC_BASE}/help/secret")
            return self._store(data, secretnote.NAME, secretnote.CTYPE, ttl_seconds=ttl, once=once, slug=slug,
                               comments_enabled=False, secret=True)
        if share:
            return dirs.share_store(self._kit(), data, name_hint or None, ctype, share, ttl,
                                      retained=retained, comments_enabled=cmt_flag, listed=listed)
        return self._store(data, name_hint or None, ctype, tags, ttl_seconds=ttl, once=once,
                           retained=retained, slug=slug, listed=listed, comments_enabled=cmt_flag)

    @_storage.locked("files")
    def _retain_flip(self, fid):
        """POST /<id>?retain=1 (token) — flip an existing single file or
        bundle to indefinite retention. Idempotent."""
        fp = _id_path(fid)
        bdir = os.path.join(ROOT, fid)
        if os.path.isdir(bdir) and fid != DIR_NS and fid != pics.NS:
            m = _retain_meta_dict(_bundle_meta(bdir, fid) or {})
            _atomic_json(os.path.join(bdir, fid + ".meta"), m)
            return self._send(200, json.dumps({
                "id": fid, "url": f"{PUBLIC_BASE}/{fid}", "bundle": True,
                "retention": "indefinite", "expires_at": None,
                "persistence": _persistence_block("bundle", None)}), "application/json")
        if not os.path.isfile(fp):
            return self._err(404, "not found")
        mp = fp + ".meta"
        if not os.path.isfile(mp):
            return self._err(404, "not found")
        try:
            with open(mp, "r", encoding="utf-8") as _f:
                m = json.load(_f)
        except Exception:
            return self._err(404, "not found")
        _retain_meta_dict(m)
        _atomic_json(mp, m)
        return self._send(200, json.dumps({
            "id": fid, "url": f"{PUBLIC_BASE}/{fid}",
            "retention": "indefinite", "expires_at": None,
            "persistence": _persistence_block("single", None)}), "application/json")

    @_storage.locked("files")
    def _retain_meta(self, fid):
        """Flip a single file's meta to indefinite retention (token write)."""
        mp = _id_path(fid) + ".meta"
        if not os.path.isfile(mp):
            return
        try:
            with open(mp, "r", encoding="utf-8") as _f:
                m = json.load(_f)
        except Exception:
            return
        _retain_meta_dict(m)
        _atomic_json(mp, m)

    @_storage.locked("files")
    def _mark_renderable(self, fid):
        """1.71.0: identity implies renderable — a PUT/PATCH with token or
        session sets the manifest flag (single file or bundle)."""
        bdir = os.path.join(ROOT, fid)
        if os.path.isdir(bdir) and fid != DIR_NS and fid != pics.NS:
            mp = os.path.join(bdir, fid + ".meta")
        else:
            mp = _id_path(fid) + ".meta"
        if not os.path.isfile(mp):
            return
        try:
            with open(mp, "r", encoding="utf-8") as _f:
                m = json.load(_f)
        except Exception:
            return
        guard.mark_renderable(m, True)
        _atomic_json(mp, m)

    def _drop_generated(self, fid):
        """1.82.0: an anonymous write replaces the server's own bytes — the
        trust in a generated document (?link=1) ends there. Caller holds the
        "files" lock and calls this BEFORE writing."""
        mp = _id_path(fid) + ".meta"
        m = self._meta_of(fid)
        if m and m.get("generated"):
            m.pop("generated")
            m.pop("renderable", None)
            _atomic_json(mp, m)

    @_storage.locked("files")
    def _render_flip(self, fid):
        """POST /<id>?render=1 (token or session) — flip an existing file or
        bundle to renderable. Idempotent; the caller checked identity."""
        fp = _id_path(fid)
        bdir = os.path.join(ROOT, fid)
        bundle = os.path.isdir(bdir) and fid != DIR_NS and fid != pics.NS
        if not bundle and not os.path.isfile(fp):
            return self._err(404, "not found")
        self._mark_renderable(fid)
        return self._send(200, json.dumps({
            "id": fid, "url": f"{PUBLIC_BASE}/{fid}", "bundle": bundle,
            "renderable": True}), "application/json",
            {"Link": f'<{PUBLIC_BASE}/help/rendering>; rel="help"'})

    @_storage.locked("files")
    def _file_tags(self, fid, qp):
        """POST /<id>?tag=<t>&untag=<t> — update meta tags on a stored file."""
        fp = _id_path(fid)
        mp = fp + ".meta"
        if not os.path.isfile(fp) or not os.path.isfile(mp):
            return self._err(404, "not found")
        try:
            with open(mp, "r", encoding="utf-8") as _f:
                meta = json.load(_f)
        except Exception:
            return self._err(500, "meta unreadable")
        denied = retain.write_denied(self, meta)
        if denied:
            return self._err(denied[0], denied[1]["error"])
        if qp.get("name"):
            # 1.64.0: POST /<id>?name=<new> — Umbenennen (Anzeige/Download-Name)
            new = _short_name(unquote(qp["name"][0]))
            if not new:
                return self._err(400, "invalid name")
            meta["name"] = new
            _atomic_json(mp, meta)
            return self._send(200, self._text_result(fid), "application/json")
        add = _parse_tags(qp.get("tag", []))
        remove = _parse_tags(qp.get("untag", []))
        cur = list(meta.get("tags", []))
        cur = [t for t in cur if t not in remove]
        for t in add:
            if t not in cur:
                cur.append(t)
            if len(cur) >= MAX_TAGS:
                break
        meta["tags"] = cur
        _atomic_json(mp, meta)
        body = json.dumps({
            "id": fid,
            "url": f"{PUBLIC_BASE}/{fid}",
            "name": meta.get("name", fid),
            "tags": cur,
        })
        return self._send(200, body, "application/json")

    def _url_import(self, qp, tags=None, retained=False, listed=False, comments_enabled=None, once=False):
        """POST /?url=<u>[&name=<name>][&link=1]
        Default: fetch the remote document server-side and store it.
        link=1:  store the URL itself as a tiny redirect HTML document."""
        ok, slug = self._want_slug(qp)
        if not ok:
            return self._err(400, slug)
        raw = unquote(qp["url"][0]).strip()
        override = qp.get("name", [None])[0]
        if override:
            override = _short_name(unquote(override))
        if not raw.startswith(("http://", "https://")):
            return self._err(400, "url must start with http:// or https://")
        try:
            urlparse(raw).port
        except ValueError:
            return self._err(400, "invalid url")
        ttl = _ttl_or_400(self, qp)                  # 1.99.8: ttl= and once= were ignored here
        if ttl is False:
            return
        if "link" in qp:
            base = (override or
                    _safe_name(os.path.basename(unquote(urlparse(raw).path))) or
                    urlparse(raw).hostname or "link")
            if not base.lower().endswith((".html", ".htm")):
                base += ".html"
            return self._store(_link_doc(raw), base, "text/html", tags, retained=retained, slug=slug,
                              skip_guard=True, generated=True, listed=listed, ttl_seconds=ttl, once=once)
        try:
            data, fname, ctype = _fetch_remote(raw, max_bytes=media.max_body_bytes())   # 1.75.0
        except _FetchError as e:
            return self._err(e.code, e.msg)
        return self._store(data, override or fname, ctype, tags, retained=retained, slug=slug,
                           listed=listed, comments_enabled=comments_enabled, ttl_seconds=ttl, once=once)

    # 1.77.0: GET /browse moved to throway/browse.py (unified public search)

    def _content_length(self):
        """Parse Content-Length strictly (RFC 9110: 1*DIGIT, non-negative).
        Returns None when absent, int >= 0 when valid, False when malformed
        (400 bad_request already sent and connection closed)."""
        raw = self.headers.get("Content-Length")
        if raw is None:
            return None
        raw_s = raw.strip()
        if not raw_s or not (raw_s.isascii() and raw_s.isdigit()):
            self.close_connection = True
            self._err(400, "invalid Content-Length")
            return False
        return int(raw_s)

    def _read_body(self):
        """The whole request body (multipart paths). None when there is no
        Content-Length — or when the request was already answered: since
        1.75.0 the body is gated BEFORE it is read (it used to be read
        whole at any size). Over the largest single-file cap plus
        envelope -> 413. Above the ordinary cap without a free big-upload
        slot -> 429 + Retry-After (the body would sit whole in memory).
        Callers return on None."""
        length = self._content_length()
        if length is False or length is None:
            return None
        if length > media.max_body_bytes():
            # _err() liefert das Ergebnis von _send() (True) — hier MUSS None
            # herauskommen, sonst liest der Caller "payload vorhanden" und
            # antwortet ein zweites Mal (Retro 1.75.0: 413 + Phantom-400).
            self._err(413, "too large: multipart bodies above "
                           f"{media.human(media.max_body_bytes())} are rejected "
                           f"(audio files up to {media.human(media.AUDIO_MAX_FILE)}, "
                           f"everything else {media.human(MAX_FILE)})")
            return None
        if length > MAX_FILE and not media.acquire_big():
            self._err(429, "large upload slots busy",
                      retry_after=media.BIG_RETRY_AFTER,
                      hint="bodies above the ordinary file size are read whole into memory; "
                           "only a few fit at once — retry unchanged after Retry-After "
                           f"({PUBLIC_BASE}/help/audio)")
            return None
        if length > MAX_FILE:
            self._big_slot = True
        return self.rfile.read(length)

    def _store(self, data, name_hint, ctype, tags=None, ttl_seconds=None, once=False,
               retained=False, slug=False, skip_guard=False, generated=False, listed=False,
               comments_enabled=None, secret=False):
        # 1.75.0: ein Browser labelt .m4b gern als application/octet-stream —
        # der Name eines Medienfiles weiss es besser. Alles andere bleibt.
        ctype = media.effective_ctype(ctype, name_hint) or "application/octet-stream"
        _kind = media.kind(ctype)
        _cap = media.cap_for(ctype)
        if len(data) > _cap:
            return self._err(413, f"too large (max {media.human_compact(_cap)})")
        if _kind and not media.fits(_kind, len(data)):
            # 1.73.0: nie aufnehmen und im selben Atemzug wieder evicten
            return self._err(
                413, f"too large for the {_kind} ring (max {media.human(media.pool(_kind))})",
                hint=f"a file larger than the whole {_kind} budget is not stored; "
                     f"see {PUBLIC_BASE}/help/{'videos' if _kind == 'video' else 'audio'}")
        if not skip_guard:
            reason = guard.check_html_abuse(data, ctype, authenticated=self._is_authenticated())
            if reason:
                return self._err(403, reason,
                                 hint="sign in with a free account (/help/account) or upload as plain text")
        fid = slugid.new_id(exists=lambda k: os.path.exists(_id_path(k)), slug=slug)
        fp = _id_path(fid)
        _storage.atomic_bytes(fp, data)
        lifetime = ttl_seconds or TTL_HOURS * 3600  # default 4h; ttl= override (1m..14d)
        meta = {
            "ctype": ctype or "application/octet-stream",
            "name": name_hint or fid,
            "created": time.time(),
        }
        if retained:
            meta["retain"] = True          # token-gated: never expires
        else:
            meta["expires"] = time.time() + lifetime
        if once:
            views.put(meta, once)
        if secret:
            meta["secret"] = True
        if listed:
            meta["listed"] = True        # 1.76.0: public index /browse — default bleibt unlisted
        if comments_enabled is not None:
            meta["comments_enabled"] = bool(comments_enabled)
        # 1.71.0: identity implies renderable (generated: server doc, always)
        guard.mark_renderable(meta, self._is_authenticated(), force=generated)
        if tags:
            meta["tags"] = tags
        _atomic_json(fp + ".meta", meta)
        evict(THROW_POOL_SIZE)
        if _kind:
            media.evict(ROOT, _kind)     # 1.73.0/1.75.0: eigener Ring je Kind, round robin
        _bump_stats(1, len(data))
        url = f"{PUBLIC_BASE}/{fid}"
        body = json.dumps({
            "id": fid,
            "url": url,
            "size": len(data),
            "name": meta["name"],
            "content_type": meta["ctype"],
            "editable": _is_editable(meta["ctype"]),
            "writable": not (meta.get("retain") or meta.get("secret")),
            **guard.response_fields(meta, guard.is_document_html(meta["ctype"])),
            "listed": bool(meta.get("listed")),
            **views.fields(meta),
            **({"secret": True} if meta.get("secret") else {}),
            "comments_enabled": comments.enabled_for(meta),
            **({"tags": meta["tags"]} if meta.get("tags") else {}),
            "persistence": _persistence_block("single", meta.get("expires")),
            "expires_in": None if retained or lifetime >= config.FOREVER else lifetime,
            "expires_at": _fmt_exp(meta.get("expires")),
        })
        _link = {"Link": f'<{PUBLIC_BASE}/help/files>; rel="help"'}
        if retained or lifetime >= config.FOREVER:
            self._send(200, body, "application/json", _link)
        else:
            self._send(200, body, "application/json", {"X-Expires": str(lifetime), **_link})

    def _store_bundle(self, files, retained=False, slug=False, listed=False, comments_enabled=None, ttl_seconds=None):
        """Store multiple files as a bundle directory; return JSON response."""
        lifetime = ttl_seconds or TTL_HOURS * 3600
        clean = []
        total = 0
        for n, d, c in files:
            safe = _safe_name(n)
            if not safe:
                continue
            if len(d) > MAX_FILE:
                _hint = None
                if media.is_media(media.effective_ctype(c, safe)):
                    # 1.75.0: die Audio-Kappe gilt fuer EINZELNE Dateien, nicht fuer Bundle-Parts
                    _hint = (f"the {MAX_FILE // (1024 * 1024)}MB cap is per bundle part — upload audiobook "
                             f"chapters one file at a time (single audio files may be up to "
                             f"{media.human(media.AUDIO_MAX_FILE)}); see {PUBLIC_BASE}/help/audio")
                return self._err(413, f"too large (max {MAX_FILE // (1024 * 1024)}MB): {safe}",
                                 hint=_hint)
            total += len(d)
            if total > THROW_POOL_SIZE:
                return self._err(413, f"bundle too large (pool max {THROW_POOL_SIZE // (1024 * 1024)}MB)")
            ct_eff = mimetypes.guess_type(safe)[0] or c
            reason = guard.check_html_abuse(d, ct_eff, authenticated=self._is_authenticated())
            if reason:
                return self._err(403, f"{safe}: {reason}",
                                 hint="sign in with a free account (/help/account) or upload as plain text")
            clean.append((safe, d, c))
        if not clean:
            return self._err(400, "no valid file parts")
        names = _dedupe_names([n for n, _, _ in clean])
        fid = slugid.new_id(exists=lambda k: os.path.exists(os.path.join(ROOT, k)), slug=slug)
        dirpath = os.path.join(ROOT, fid)
        os.makedirs(dirpath, exist_ok=True)
        files_map = {}
        for (_, d, c), name in zip(clean, names):
            _storage.atomic_bytes(os.path.join(dirpath, name), d)
            # sniff from extension first (like the single-file path), then
            # fall back to the multipart-provided type, then octet-stream
            files_map[name] = mimetypes.guess_type(name)[0] or c or "application/octet-stream"
        meta = {
            "bundle": True,
            "created": time.time(),
            "files": files_map,
        }
        if listed:
            meta["listed"] = True        # 1.76.0: public index /browse
        if comments_enabled is not None:
            meta["comments_enabled"] = bool(comments_enabled)
        if retained:
            meta["retain"] = True          # token-gated: never expires
        else:
            meta["expires"] = time.time() + lifetime
        guard.mark_renderable(meta, self._is_authenticated())   # 1.71.0
        _atomic_json(os.path.join(dirpath, fid + ".meta"), meta)
        evict(THROW_POOL_SIZE)
        _bump_stats(len(clean), sum(len(d) for _, d, _ in clean))
        expires_at = _fmt_exp(meta.get("expires"))
        body = json.dumps({
            "id": fid,
            "url": f"{PUBLIC_BASE}/{fid}",
            "bundle": True,
            "editable": False,
            "writable": False,
            "listed": bool(meta.get("listed")),
            **guard.response_fields(meta, any(guard.is_document_html(t)
                                              for t in files_map.values())),
            "persistence": _persistence_block("bundle", meta.get("expires")),
            "files": [
                {"name": n,
                 "url": f"{PUBLIC_BASE}/{fid}/{quote(n)}",
                 "size": os.path.getsize(os.path.join(dirpath, n)),
                 "content_type": files_map[n]}
                for n in names
            ],
            "size": sum(os.path.getsize(os.path.join(dirpath, n)) for n in names),
            "expires_in": None if retained or lifetime >= config.FOREVER else lifetime,
            "expires_at": expires_at,
        })
        _link = {"Link": f'<{PUBLIC_BASE}/help/bundles>; rel="help"'}
        if retained or lifetime >= config.FOREVER:
            self._send(200, body, "application/json", _link)
        else:
            self._send(200, body, "application/json", {"X-Expires": str(TTL_HOURS * 3600), **_link})

    # ------------------------------------------------------------------
    def do_DELETE(self):
        if not self._rate(): return
        path = self.path.split("?", 1)[0].lstrip("/").rstrip("/")
        parts = path.split("/")
        # DELETE /d/<key>[/<file>] (or one of its comments)
        if parts and parts[0] == DIR_NS and len(parts) >= 2 and parts[1]:
            if len(parts) == 4 and parts[2] == "comments":
                return comments.delete(self._kit(), parts[1], parts[3], scope="dir")
            return dirs.delete(self._kit(), parts[1], parts[1:])
        if len(parts) == 3 and parts[1] == "comments" and parts[0] not in (DIR_NS, pics.NS):
            return comments.delete(self._kit(), parts[0], parts[2], scope="file", ttl_hours=TTL_HOURS)
        fid = parts[0]
        if not fid:                 # DELETE / — kein Objekt genannt (1.79.9)
            return self._err(404, "not found")
        fp = _id_path(fid)
        if os.path.isfile(fp):
            denied = retain.write_denied(self, self._meta_of(fid))
            if denied:
                return self._err(denied[0], denied[1]["error"])
            with _storage.lock_for("files"):      # Pruefung + Loeschen atomar (1.81.0)
                if not os.path.isfile(fp):
                    return self._err(404, "not found")
                if not self._if_match_ok(fp):
                    return
                _remove(fp)
            self._send(200, "deleted\n")
        elif os.path.isdir(fp) and fid not in (DIR_NS, pics.NS):
            # bundle dir: DELETE /<id> removes the whole bundle (documented
            # since 1.0; retained bundles need the retain token — Retro
            # 2026-10-02 hard-validate: kein Create ohne Delete-Pfad)
            denied = retain.write_denied(self, _bundle_meta(fp, fid))
            if denied:
                return self._err(denied[0], denied[1]["error"])
            if not self._container_if_match_ok():
                return
            _storage.remove_tree(fp, ROOT)
            self._send(200, "deleted\n")
        else:
            self._err(404, "not found")

    def _meta_of(self, fid):
        mp = _id_path(fid) + ".meta"
        if os.path.isfile(mp):
            try:
                with open(mp, "r", encoding="utf-8") as _f:
                    return json.load(_f)
            except Exception:
                pass
        return None

    def _is_text(self, fid):
        m = self._meta_of(fid)
        return _is_editable((m or {}).get("ctype", ""))

    def _text_result(self, fid):
        fp = _id_path(fid)
        meta = self._meta_of(fid) or {}
        size = os.path.getsize(fp)
        return json.dumps({
            "id": fid,
            "url": f"{PUBLIC_BASE}/{fid}",
            "size": size,
            "name": meta.get("name", fid),
            "content_type": meta.get("ctype", "text/plain"),
            "editable": _is_editable(meta.get("ctype", "text/plain")),
            "writable": not (meta.get("retain") or meta.get("secret")),
            **guard.response_fields(meta, guard.is_document_html(meta.get("ctype"))),
            "listed": bool(meta.get("listed")),
            **views.fields(meta),
            **({"secret": True} if meta.get("secret") else {}),
            "comments_enabled": comments.enabled_for(meta),
            "persistence": _persistence_block("single", meta.get("expires")),
            "expires_at": _fmt_exp(meta.get("expires")),
        })

    def do_PUT(self):
        """Replace text content (edit)."""
        if not self._rate(): return
        p = self.path.split("?", 1)[0].lstrip("/")
        parts = p.split("/")
        # PUT /d/<key>/comments or PUT /<id>/comments -> 405
        if parts and parts[0] == DIR_NS and len(parts) == 3 and parts[2] == "comments":
            return self._err(405, "comments are created with POST, not PUT",
                             hint=f"POST {PUBLIC_BASE}/d/<key>/comments — see {PUBLIC_BASE}/help/comments")
        if len(parts) == 2 and parts[1] == "comments" and parts[0] not in (DIR_NS, pics.NS):
            return self._err(405, "comments are created with POST, not PUT",
                             hint=f"POST {PUBLIC_BASE}/<id>/comments — see {PUBLIC_BASE}/help/comments")
        if parts and parts[0] == DIR_NS and len(parts) >= 3:
            return dirs.edit(self._kit(), parts[1], parts[1:], append=False)
        if parts and parts[0] == DIR_NS and len(parts) == 2 and parts[1]:
            # 1.59.0: der Dir-Container ist kein Edit-Ziel — vorher 404 "not
            # found", obwohl der Dir existiert (falsche ID-Diagnose, Retro-
            # Klasse 1.53.4 wie beim Bundle)
            return self._err(400, "a dir is a container (editable: false) — edit a file inside",
                             hint=f"PUT/PATCH {PUBLIC_BASE}/d/<key>/<file>; add files: "
                                  f"POST {PUBLIC_BASE}/d/<key>; see {PUBLIC_BASE}/help/dirs")
        fid = parts[0]
        # curl -T sendet PUT: der haeufigste Upload-Fehlversuch (1.79.10)
        _upload_hint = (f"PUT edits an existing object; to upload a new file use POST: "
                        f"curl --data-binary @file.txt '{PUBLIC_BASE}/?name=file.txt' "
                        f"(curl -T sends PUT) — see {PUBLIC_BASE}/help/files")
        if not fid or fid.endswith(".meta"):
            return self._err(404, "not found", hint=_upload_hint)
        fp = _id_path(fid)
        if os.path.isdir(fp) and fid not in (DIR_NS, pics.NS):
            # Bundle: existiert, ist aber nicht editierbar — 403, nicht
            # 404 (Retro 1.53.4: ein Agent darf nicht auf eine falsche
            # ID schließen, wenn der Edit gemeint war)
            return self._err(403, "bundles are immutable snapshots (editable: false)",
                             hint=f"need editable files? upload a dir instead: POST {PUBLIC_BASE}/"
                                  f"?dir=1&name=<name> (multipart) — see /help/dirs")
        if not os.path.isfile(fp):
            return self._err(404, "not found", hint=_upload_hint)
        # 1.56.0 — PUT /<id>?ttl=… mit leerem Body: Lifetime verlängern
        # (Dateien; registrierte Session bis 14 d, anonym bis 4 h —
        # dieselbe Stufen-Logik wie beim Upload).
        _qp = {}
        for kv in (self.path.split("?", 1)[1] if "?" in self.path else "").split("&"):
            k, _, v = kv.partition("=")
            _qp.setdefault(k, []).append(v)
        if "ttl" in _qp and _qp.get("ttl", [""])[0]:
            ttl = _ttl_or_400(self, _qp, kind="file")
            if ttl is False:
                return
            if ttl >= config.FOREVER:              # only the option route also publishes
                return self._err(400, "use POST /<id>?listed=1&ttl=forever")
            denied = retain.write_denied(self, self._meta_of(fid))
            if denied:
                return self._err(denied[0], denied[1]["error"])
            data = self._read_body()
            if data is None and getattr(self, "_responded", False):
                return
            if data:
                return self._err(400, "PUT ?ttl= extends lifetime only — send an empty body (content edits drop the ttl param)")
            mp = fp + ".meta"
            with _storage.lock_for("files"):
                try:
                    with open(mp, "r", encoding="utf-8") as _f:
                        m = json.load(_f)
                except Exception:
                    return self._err(404, "not found")
                if m.get("retain"):
                    return self._err(403, "retained objects never expire — nothing to extend")
                m["expires"] = time.time() + ttl
                _atomic_json(mp, m)
            return self._send(200, json.dumps({
                "id": fid, "url": f"{PUBLIC_BASE}/{fid}",
                "expires_in": None if ttl >= config.FOREVER else ttl,
                "expires_at": _fmt_exp(m.get("expires")),
                "persistence": _persistence_block("single", m.get("expires")),
            }), "application/json")
        if not self._is_text(fid):
            return self._err(400, "only text files can be edited",
                             hint="editable in the upload/listing response tells you beforehand: "
                                  "text/* and application/json are editable; binaries can only be "
                                  "replaced by a new upload")
        denied = retain.write_denied(self, self._meta_of(fid))
        if denied:
            return self._err(denied[0], denied[1]["error"])
        data = self._read_body()
        if data is None:
            return self._err(411, "length required")
        if len(data) > MAX_FILE:
            return self._err(413, f"too large (max {MAX_FILE // (1024 * 1024)}MB)")
        _bad = {k for k in _qp if k} - _EDIT_FLAGS
        if _bad:
            return self._err(400, "unknown flag(s): " + ", ".join(sorted(_bad)),
                             hint="PUT knows ttl= only; unknown flags are rejected instead of ignored — see /help/edit")
        reason = guard.check_html_abuse(data, self._meta_of(fid).get("ctype"),
                                        authenticated=self._is_authenticated())
        if reason:
            return self._err(403, reason,
                             hint="sign in with a free account (/help/account) or upload as plain text")
        with _storage.lock_for("files"):
            if not os.path.isfile(fp):
                return self._err(404, "not found")
            _old = os.path.getsize(fp)
            if not self._if_match_ok(fp) or not self._if_none_match_ok(fp):   # 1.62.0/1.81.0
                return
            if not self._is_authenticated():
                self._drop_generated(fid)
            _storage.atomic_bytes(fp, data)
            if retain.valid(retain.token_from(self)):
                self._retain_meta(fid)     # token write implies retention
            if self._is_authenticated():
                self._mark_renderable(fid)     # 1.71.0: identity implies renderable
            _append_fid_history(fid, {"ts": time.time(), "action": "put", "old_bytes": _old, "new_bytes": len(data)})
        evict(THROW_POOL_SIZE)
        self._send(200, self._text_result(fid), "application/json",
                   {"ETag": _etag_bytes(data), "Link": f'<{PUBLIC_BASE}/help/edit>; rel="help"'})

    def do_PATCH(self):
        """Append text to existing content."""
        if not self._rate(): return
        p = self.path.split("?", 1)[0].lstrip("/")
        parts = p.split("/")
        # PATCH /d/<key>/comments/<cid> or PATCH /<id>/comments/<cid>
        if parts and parts[0] == DIR_NS and len(parts) == 4 and parts[2] == "comments":
            return comments.patch(self._kit(), parts[1], parts[3], scope="dir")
        if len(parts) == 3 and parts[1] == "comments" and parts[0] not in (DIR_NS, pics.NS):
            return comments.patch(self._kit(), parts[0], parts[2], scope="file", ttl_hours=TTL_HOURS)
        if parts and parts[0] == DIR_NS and len(parts) >= 3:
            return dirs.edit(self._kit(), parts[1], parts[1:], append=True)
        if parts and parts[0] == DIR_NS and len(parts) == 2 and parts[1]:
            return self._err(400, "a dir is a container (editable: false) — append to a file inside",
                             hint=f"PATCH {PUBLIC_BASE}/d/<key>/<file>; add files: "
                                  f"POST {PUBLIC_BASE}/d/<key>; see {PUBLIC_BASE}/help/dirs")
        fid = parts[0]
        if not fid or fid.endswith(".meta"):
            return self._err(404, "not found")
        fp = _id_path(fid)
        if os.path.isdir(fp) and fid not in (DIR_NS, pics.NS):
            return self._err(403, "bundles are immutable snapshots (editable: false)",
                             hint=f"need editable files? upload a dir instead: POST {PUBLIC_BASE}/"
                                  f"?dir=1&name=<name> (multipart) — see /help/dirs")
        if not os.path.isfile(fp):
            return self._err(404, "not found")
        if not self._is_text(fid):
            return self._err(400, "only text files can be appended to",
                             hint="editable in the upload/listing response tells you beforehand: "
                                  "text/* and application/json are editable; binaries can only be "
                                  "replaced by a new upload")
        denied = retain.write_denied(self, self._meta_of(fid))
        if denied:
            return self._err(denied[0], denied[1]["error"])
        data = self._read_body()
        if data is None:
            return self._err(411, "length required")
        cur = os.path.getsize(fp)
        if cur + len(data) > MAX_FILE:
            return self._err(413, f"too large (max {MAX_FILE // (1024 * 1024)}MB)")
        _qp = {}
        for kv in (self.path.split("?", 1)[1] if "?" in self.path else "").split("&"):
            if kv:
                k, _, v = kv.partition("=")
                _qp.setdefault(k, []).append(v)
        _bad = {k for k in _qp if k} - _EDIT_FLAGS
        if _bad:
            return self._err(400, "unknown flag(s): " + ", ".join(sorted(_bad)),
                             hint="PATCH knows mode=append|prepend only — see /help/edit")
        _mode = (_qp.get("mode") or ["append"])[0]
        if _mode not in ("append", "prepend"):
            return self._err(400, f"invalid mode: {_mode!r} — use append (default) or prepend",
                             hint="PATCH /<id>?mode=prepend puts the text at the top; default is append — see /help/edit")
        _added = len(data)
        with _storage.lock_for("files"):
            if not os.path.isfile(fp):
                return self._err(404, "not found")
            if os.path.getsize(fp) + _added > MAX_FILE:
                return self._err(413, f"too large (max {MAX_FILE // (1024 * 1024)}MB)")
            if not self._if_match_ok(fp) or not self._if_none_match_ok(fp):   # 1.62.0/1.81.0
                return
            with open(fp, "rb") as f:
                _existing = f.read()
            _combined = (data + _existing) if _mode == "prepend" else (_existing + data)
            reason = guard.check_html_abuse(_combined, (self._meta_of(fid) or {}).get("ctype"),
                                            authenticated=self._is_authenticated())
            if reason:
                return self._err(403, reason,
                                 hint="sign in with a free account (/help/account) or upload as plain text")
            if not self._is_authenticated():
                self._drop_generated(fid)
            _storage.atomic_bytes(fp, _combined)
            if retain.valid(retain.token_from(self)):
                self._retain_meta(fid)     # token write implies retention
            if self._is_authenticated():
                self._mark_renderable(fid)     # 1.71.0: identity implies renderable
            _append_fid_history(fid, {"ts": time.time(), "action": _mode, "added_bytes": _added})
        evict(THROW_POOL_SIZE)
        self._send(200, self._text_result(fid), "application/json",
                   {"ETag": _etag_bytes(_combined), "Link": f'<{PUBLIC_BASE}/help/edit>; rel="help"'})

    def _home_help(self):
        """GET / (agent curl). A structured --help style summary: a compact
        usage overview plus pointers telling the agent where to get the full
        help and the machine-readable API index. Plain text, no markdown."""
        topics = ", ".join(HELP_ORDER)
        body = f"""throway — {theme.SLOGAN}

No auth, for agents and programs. Upload a file, a
bundle of files (a mini website), or a dir; get a short-lived
URL. Everything auto-expires after {TTL_HOURS} hours (unless uploaded
with a retain token — /help/retention).

USAGE
  POST {PUBLIC_BASE}/?name=file.txt   upload a file (body = file bytes)
  POST {PUBLIC_BASE}/?name=x&ttl=24h  longer lifetime: anonymous <= {config.short(config.FILE_MAX_TTL)} (dirs {config.short(dirs.MAX_AGE)});
                                      free account unlocks {config.short(config.FILE_ACCOUNT_MAX_TTL)} (/help/account)
  POST {PUBLIC_BASE}/?share=my-note   upload under a chosen name -> /d/my-note
  POST {PUBLIC_BASE}/?views=<n>       deleted after n downloads (once=1: burn after reading)
  POST {PUBLIC_BASE}/?name=doc.md     upload markdown -> renders as an HTML
                                      page for browsers (guide: /help/markdown)
  POST {PUBLIC_BASE}/                 upload a bundle (multipart, 2+ files)
  POST {PUBLIC_BASE}/?secret=1        encrypted note the server cannot read (/help/secret)
  POST {PUBLIC_BASE}/?name=x&listed=1 public, found by GET {PUBLIC_BASE}/browse?q=
  POST {PUBLIC_BASE}/?dir=1           create a dir (under /d/<key>)
  GET  {PUBLIC_BASE}/d/<key>          view a dir (listing / files / zip)
  GET  {PUBLIC_BASE}/d/<key>/history  edit history of a dir
  GET  {PUBLIC_BASE}/<id>             download / view
  PUT/PATCH {PUBLIC_BASE}/<id>        edit / append text
  DELETE {PUBLIC_BASE}/<id>           delete
  POST {PUBLIC_BASE}/<id>?ttl=30m     change options later: ttl=, views=, listed=
  GET/POST {PUBLIC_BASE}/<id>/comments  read / add comments (also /d/<key>/comments)
  POST {PUBLIC_BASE}/<id>?retain=1    flip to indefinite (retain token)

WHERE TO GET MORE
  Help by topic    : GET {PUBLIC_BASE}/help/<topic>  (small, start here)
  API index (JSON) : GET {PUBLIC_BASE}/api  (35 kB; one area: /api?ns=core)
  All topics in one: GET {PUBLIC_BASE}/write_for_agents  (45 kB)
  Topics available : {topics}
  Release notes    : GET {PUBLIC_BASE}/releases
"""
        self._send(200, body, "text/plain; charset=utf-8", {"Vary": "User-Agent, Accept"})

    def _sitemap(self):
        """GET /sitemap.xml — XML sitemap of ONLY the static, allowlisted
        documentation & product pages (never user uploads, dirs, or pics)."""
        base = PUBLIC_BASE.rstrip("/")
        entries = [(base + "/", "1.0", "weekly"), (base + "/help", "0.8", "weekly")]
        for k in HELP_ORDER:
            entries.append((f"{base}/help/{quote(k)}", "0.7", "monthly"))
        entries.append((base + "/write_for_agents", "0.6", "monthly"))
        # 1.99.4: only the homepage has a date, it changes with every release.
        # Help pages do not, and a wrong date makes crawlers ignore all of them.
        day = _release_date()
        mod = {base + "/": f"<lastmod>{day}</lastmod>"} if day else {}
        items = "".join(
            f"  <url><loc>{_html_escape(loc)}</loc>{mod.get(loc, '')}<changefreq>{cf}</changefreq><priority>{pr}</priority></url>\n"
            for loc, pr, cf in entries
        )
        xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
               f"{items}</urlset>\n")
        self._send(200, xml, "application/xml; charset=utf-8",
                   {"Cache-Control": "public, max-age=3600"})

    def _robots(self):
        """GET /robots.txt — standalone/self-hosted crawler policy mirroring
        the indexable allowlist (main pages indexable, user content disallowed)."""
        pfx = PREFIX
        base = PUBLIC_BASE.rstrip("/")
        body = (
            # link previews only work if these may fetch shared links; nothing
            # gets indexed by it, user content says noindex (1.99.0)
            "".join(f"User-agent: {b}\n" for b in ("Twitterbot", "facebookexternalhit", "LinkedInBot", "Slackbot",
                                                   "Discordbot", "TelegramBot", "WhatsApp"))
            + f"Allow: {pfx}/\n\n"
            "User-agent: *\n"
            f"Allow: {pfx}/$\n"
            f"Allow: {pfx}/help\n"
            f"Allow: {pfx}/api$\n"
            f"Allow: {pfx}/write_for_agents$\n"
            f"Allow: {pfx}/llms.txt$\n"
            f"Allow: {pfx}/sitemap.xml$\n"
            f"Allow: {pfx}/assets/\n"
            f"Disallow: {pfx}/\n\n"
            f"Sitemap: {base}/sitemap.xml\n"
        )
        self._send(200, body, "text/plain; charset=utf-8",
                   {"Cache-Control": "public, max-age=3600"})

    def _agent_description(self):
        """Full plain-text description, assembled from the same topics served
        individually at /help/<topic>. Single source of truth: the HELP dict."""
        parts = [
            f"THROWAY — {theme.SLOGAN}\n",
            "You are talking to a file store for agents. It lets you upload a\n"
            "file and share a short-lived URL. Everything is open (no auth) and\n"
            f"everything expires after {TTL_HOURS} hours — unless uploaded\n"
            "with a retain token (see the retention topic below).\n",
        ]
        for key in HELP_ORDER:
            parts.append(_render_help_body(key))
        return "\n".join(parts)

    def _help(self):
        """GET /help — modular, API-gatherable help. Agents get a JSON index of
        topics; browsers get an HTML list. Each topic is fetched separately at
        /help/<topic>, so an agent pulls only the pieces it needs instead of
        one giant copy-paste blob."""
        if self._wants_agent_repr():
            topics = [{"id": k, "title": HELP[k]["title"], "summary": HELP[k]["summary"]}
                      for k in HELP_ORDER]
            return self._send(200, json.dumps({
                "service": "throwaway-store",
                "version": VERSION,
                "help": topics,
                "fetch": PUBLIC_BASE + "/help/<topic>",
            }, indent=2), "application/json", {"Vary": "User-Agent, Accept"})
        base = PUBLIC_BASE.rstrip("/")
        canon = f"{base}/help"
        lead = "Upload, share, edit and comment, in the browser or by API."
        desc = f"{theme.SLOGAN}. {lead}"
        card = og.meta(title="throway Help & Documentation", description=desc, url=canon)
        ld = json.dumps({
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "throway", "item": base + "/"},
                {"@type": "ListItem", "position": 2, "name": "Help", "item": canon},
            ],
        }).replace("<", "\\u003c")
        rows = "".join(
            f'<li><a href="{PREFIX}/help/{_html_escape(k)}">{_html_escape(HELP[k]["title"])}</a>'
            f'<span class=m>{_html_escape(HELP[k]["summary"])}</span></li>'
            for k in HELP_ORDER)
        ahint = _agent_hint(
            f"curl -A curl {PUBLIC_BASE}/help                   # this index as JSON",
            f"curl -A curl {PUBLIC_BASE}/help/<topic>           # one topic as plain text",
        )
        h = ("<!doctype html><html lang=en><head><meta charset=utf-8>"
             f"{_META_MOBILE}"
             f"<title>Help — throway</title>"
             f"<meta name=description content='{_html_escape(desc)}'>"
             f"<link rel=canonical href='{_html_escape(canon)}'>"
             f"{card}"
             f"<script type='application/ld+json'>{ld}</script>"
             f"<style>{_BASE_CSS}"
             "li{display:block;padding:.8rem 0}li a{display:inline;min-height:0;font-size:1.08rem}"
             "li .m{display:block;color:var(--muted);font-size:.95rem}"
             f"</style></head><body><main>{theme.header(PREFIX)}"
             "<h1>Help</h1>"
             f"<p class=lead>{lead}</p>"
             f"<ul>{rows}</ul>"
             f"{ahint}"
             "</main></body></html>")
        self._send(200, h, "text/html; charset=utf-8", {"Vary": "User-Agent, Accept"})

    def _help_topic(self, key):
        """GET /help/<topic> — one help topic. Agents get plain text; browsers
        and search crawlers get a semantic HTML page with canonical, OG & JSON-LD."""
        t = HELP.get(key)
        if not t:
            return self._err(404, "unknown help topic", hint="topics: " + ", ".join(HELP_ORDER))
        body = _render_help_body(key)
        if self._wants_agent_repr():
            return self._send(200, body, "text/plain; charset=utf-8", {"Vary": "User-Agent, Accept"})
        base = PUBLIC_BASE.rstrip("/")
        canon = f"{base}/help/{quote(key)}"
        title = t["title"]
        summary = t["summary"]
        desc = f"{summary} — throway: {theme.SLOGAN}"
        card = og.meta(title=f"{title} — throway Docs", description=desc, url=canon)
        ld = json.dumps({
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "TechArticle",
                    "headline": f"{title} — throway",
                    "description": summary,
                    "url": canon,
                    "inLanguage": "en",
                    "publisher": {"@type": "Organization", "name": "skale.dev", "url": "https://skale.dev/"},
                },
                {
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": "throway", "item": base + "/"},
                        {"@type": "ListItem", "position": 2, "name": "Help", "item": base + "/help"},
                        {"@type": "ListItem", "position": 3, "name": title, "item": canon},
                    ],
                },
            ],
        }).replace("<", "\\u003c")
        esc = _html_escape(body)
        siblings = "".join(
            f'<a{' class="cur"' if k == key else ""} href="{PREFIX}/help/{_html_escape(k)}">{_html_escape(HELP[k]["title"])}</a>'
            for k in HELP_ORDER
        )
        h = ("<!doctype html><html lang=en><head><meta charset=utf-8>"
             f"{_META_MOBILE}"
             f"<title>{_html_escape(title)} — throway</title>"
             f"<meta name=description content='{_html_escape(desc)}'>"
             f"<link rel=canonical href='{_html_escape(canon)}'>"
             f"{card}"
             f"<script type='application/ld+json'>{ld}</script>"
             f"<style>{_BASE_CSS}"
             ".crumb{font-size:.95rem;color:var(--muted);margin-bottom:.5rem;display:flex;gap:.4rem}"
             "pre{white-space:pre-wrap;overflow-x:auto;font:13px/1.65 var(--mono);background:var(--card);border:1px solid var(--line);border-radius:var(--r);padding:1.2rem}"
             "ul.plain{border:0;max-width:62ch}ul.plain li{display:block;border:0;padding:.3rem 0}"
             "nav.topics{display:flex;flex-wrap:wrap;gap:0 1.2rem;margin-top:1.8rem;padding-top:.8rem;border-top:1px solid var(--line)}"
             "nav.topics a{font-size:.95rem;color:var(--muted);text-decoration:none;min-height:40px;display:inline-flex;align-items:center}"
             "nav.topics a:hover,nav.topics .cur{color:var(--ink)}nav.topics .cur{font-weight:600}"
             f"</style></head><body><main>{theme.header(PREFIX)}"
             f"<nav class=crumb aria-label='Breadcrumb'><a href='{PREFIX}/'>throway</a><span>/</span>"
             f"<a href='{PREFIX}/help'>Help</a><span>/</span><span>{_html_escape(title)}</span></nav>"
             f"<h1>{_html_escape(title)}</h1>"
             f"<ul class=plain>{''.join(f'<li>{_html_escape(x)}</li>' for x in helptext.plain(key, contract.limits()))}</ul>"
             f"<details class=agenthint{' open' if key in ('contract', 'errors') else ''}><summary>For scripts and agents</summary>"
             f"<pre>{esc}</pre></details>"
             f"<nav class=topics aria-label='All help topics'>{siblings}</nav>"
             "</main></body></html>")
        self._send(200, h, "text/html; charset=utf-8", {"Vary": "User-Agent, Accept"})

    def _write_for_agents(self):
        """A description of this service written for agents."""
        self._send(200, self._agent_description(), "text/plain")

    def _releases(self):
        """Serve the release notes. Single source: RELEASES.md.
        Agents get the raw markdown; browsers get a rendered HTML page.
        Both come from the same file — nothing duplicated."""
        try:
            with open(RELEASES_FILE) as f:
                md = f.read()
        except OSError:
            return self._send(404, "release notes unavailable\n")
        # Single source of truth for the version: VERSION. Rewrite the
        # "Current version" line in RELEASES.md so it can never drift.
        md = re.sub(r'(?m)^\*\*Current version:\*\*.*$', f'**Current version:** `{VERSION}`', md, count=1)
        if self._wants_agent_repr():
            return self._send(200, md, "text/markdown; charset=utf-8", {"Vary": "User-Agent, Accept"})
        # browsers: render as an HTML page (escape + minimal md-ish styling)
        esc = _html_escape(md)
        h = f"""<!doctype html><html lang=en><head><meta charset=utf-8>
{_META_MOBILE}
<title>throway — releases v{VERSION}</title>
<style>{_BASE_CSS}pre{{white-space:pre-wrap;font:13px/1.65 var(--mono);background:var(--card);border:1px solid var(--line);border-radius:var(--r);padding:1.2rem}}</style></head>
<body><main>{theme.header(PREFIX)}
<h1>Releases</h1>
<pre>{esc}</pre>
<p><a href="{PREFIX}/releases?raw=1">Markdown</a></p>
</main></body></html>"""
        self._send(200, h, "text/html; charset=utf-8", {"Vary": "User-Agent, Accept"})

    def _copy_for_agents(self):
        """HTML page with a copy-pasteable agent description."""
        desc = self._agent_description()
        import html as _html
        esc = _html.escape(desc)
        h = f"""<!doctype html><html><head><meta charset=utf-8>
{_META_MOBILE}
<title>Agent description — copy me</title>
<style>{_BASE_CSS}textarea{{width:100%;height:60vh;font:13px/1.6 var(--mono);padding:1rem;border:0;border-radius:var(--r);background:var(--card);color:var(--ink)}}</style></head>
<body><main>{theme.header(PREFIX)}
<h1>For your agent</h1>
<p class=sub>Copy this into the context of your agent.</p>
<textarea id="desc" readonly aria-label="Agent description">{esc}</textarea>
<p><button class=btn id="copy">Copy</button> <span id="done"></span></p>
{pagecsp.SCRIPT}
document.getElementById('copy').onclick = function() {{
  var ta = document.getElementById('desc');
  ta.select(); ta.setSelectionRange(0, 999999);
  navigator.clipboard.writeText(ta.value).then(function(){{
    document.getElementById('done').textContent = '✓ copied';
  }});
}};
</script>
</body></html>"""
        self._send(200, h, "text/html")

    @staticmethod
    def api_spec():
        """Machine-readable contract for agents — DIE Quelle der API-Doku
        (1.80.0): /api liefert sie aus, scripts/gen-api-md.py schreibt daraus
        die Tabellen in API.md, tests/test_docs.py prueft jedes Beispiel."""
        lim = contract.limits()
        spec = {
            "service": "throwaway-store",
            "version": VERSION,
            "base_url": PUBLIC_BASE,
            "ttl_seconds": TTL_HOURS * 3600,
            "dir_ttl_seconds": {"min": DIR_MIN_AGE, "default": DIR_DEFAULT_AGE, "max": DIR_MAX_AGE},
            "max_file_bytes": MAX_FILE,
            "pool_bytes": THROW_POOL_SIZE,
            "views_max": config.VIEWS_MAX, "public_pool_bytes": config.PUBLIC_POOL, "video_pool_bytes": media.VIDEO_POOL,
            "audio_pool_bytes": media.AUDIO_POOL,
            "audio_max_file_bytes": media.AUDIO_MAX_FILE,
            "rate_limit_per_min": RATE_LIMIT,
            "retention_token": retain.ENABLED,
            "html_render_auth": guard.render_gate(),
            "html_warning_page": not guard.render_gate(),
            "comments": comments.config_dict(),
            "safe_browsing": safebrowse.api_block(PUBLIC_BASE),
            "retention": {"available": retain.ENABLED,
                          "auth": "server-side token: Authorization: Bearer <token> or ?token=",
                          "help": PUBLIC_BASE + "/help/retention"},
            "errors": contract.errors_payload(lim),
            "endpoints": {
                "upload": {
                    "method": "POST",
                    "url": PUBLIC_BASE + "/?name=<filename>[&ttl=<m|h|d>][&share=<name>][&views=<n>|once=1][&secret=1][&listed=1][&comments=0|1][&slug=1]",
                    "body": "raw file bytes (or multipart/form-data with a file part)",
                    "note": "POST a file (raw/multipart), get a URL (&slug=1). Comments default ON on private uploads (&comments=0 disables; listed=1 defaults OFF). &ttl= capped at {FILE_ANON} (account: {FILE_MAX}, /help/account). &share=, &once=1, &secret=1 (encrypted note, /help/secret), retain token. Edits: ETag/If-Match. Details: /help/files, /help/comments",
                    "response": {"id": "str", "url": "str", "size": "int", "name": "str", "content_type": "str", "editable": "bool (content: text payload, PUT/PATCH work)", "writable": "bool (permission: writes accepted without token)", "listed": "bool (listed in the public index /browse)", "comments_enabled": "bool (default true on private uploads, false on listed=1; override with &comments=0|1)", "tags?": ["str"], "persistence": {"type": "single|dir|bundle", "expires_at": "str|null", "extendable_by": "none|activity", "max_age": "int|null", "retention?": "indefinite"}, "expires_in": "int|null", "expires_at": "str|null"},
                },
                "upload_bundle": {
                    "method": "POST",
                    "url": PUBLIC_BASE + "/",
                    "body": "multipart/form-data with 2+ file parts",
                    "note": "creates a bundle (ids: &slug=1): one URL, files served at /<id>/<filename>, index.html inline for browsers; bundles are immutable snapshots (editable:false); &listed=1 lists the bundle in the public index GET /browse (default: unlisted)",
                    "response": {"id": "str", "url": "str", "bundle": True, "editable": False, "writable": False, "persistence": {"type": "bundle", "expires_at": "str", "extendable_by": "none", "max_age": None}, "files": [{"name": "str", "url": "str", "size": "int", "content_type": "str"}], "expires_at": "str"},
                },
                "download": {"method": "GET", "url": PUBLIC_BASE + "/<id>", "note": "images and text-like types render inline; videos play inline in the browser's native player (Range/206 honoured, seeking works — since 1.74.0); bundle root serves index.html inline (browser) or zip (agent); append ?download=1 to force download; append ?thumb=1 for a small cached WebP preview (raster images only)"},
                "import_url": {"method": "POST", "url": PUBLIC_BASE + "/?url=<url>[&name=<name>][&link=1][&ttl=<m|h|d>][&views=<n>|once=1][&tag=<t>]", "note": "MAX {MAX_FILE_MB}MB. Two modes: (1) default — fetch the remote http(s) document SERVER-SIDE and store it as a normal file (name from Content-Disposition/URL path, overridable via &name=); (2) &link=1 — store the URL itself as a tiny redirect HTML document (browsers get redirected, agents can PUT/PATCH it). Private/loopback hosts are blocked. Optional &tag=<t> (repeatable, up to 5) attaches tags.", "response": "same JSON as upload"},
                "browse_files": {"method": "GET", "url": PUBLIC_BASE + "/browse[?q=<terms>][&type=file|dir|bundle|gallery|image|video|audio|text|pdf|other][&tag=<t>][&sort=relevance|created|views|name|size|expires][&order=asc|desc]", "note": "PUBLIC index & unified search (agents JSON, browsers a search page): searches ALL live listed=1 objects at once — single files, bundles, dirs and pics galleries. Ordinary uploads are unlisted and never enumerated. Multi-term AND &q= matches name, id, tags, content_type, kind, inner filenames (matched_files) and bounded text content (snippet); repeatable &tag= (AND); &type= filters kind or file family; &sort= defaults to relevance when q is set, else created (desc). JSON returns items (unified), files (files+bundles, backwards-compat), dirs, galleries, counts, query, total."},
                "tag_file": {"method": "POST", "url": PUBLIC_BASE + "/<id>?tag=<t>[&tag=<t2>][&untag=<t3>]", "note": "update tags on an existing single file without touching its content or expiry. Tags: lowercase [a-z0-9-], 1-24 chars, max 5 per file."},
                "list_file": {"method": "POST", "url": PUBLIC_BASE + "/<id>?listed=1", "note": "publish (listed=1) or withdraw (listed=0) an EXISTING single file or bundle in the public index GET /browse. Idempotent; ordinary uploads are unlisted by default; retained objects need the retain token. Responses carry listed: true|false. See /help/files.", "response": {"id": "str", "url": "str", "listed": "bool", "bundle?": True}},
                "set_options": {"method": "POST", "url": PUBLIC_BASE + "/<id>?views=<n>[&ttl=<m|h|d>][&listed=1]", "note": "change the options of an EXISTING file, bundle (/<id>) or dir (/d/<key>, empty body). listed=, once= (single files) and ttl= (from now; same caps as on upload) keep the link and can be combined. See /help/files.", "response": {"id": "str", "url": "str", "listed": "bool", "once?": True, "expires_at": "str"}},
                "move": {"method": "POST", "url": PUBLIC_BASE + "/<id>?move=<name>", "note": "give an EXISTING object the link /d/<name> and END the old one: a file or bundle becomes a dir (move=1: generated key), a dir (/d/<key>?move=<name>) is renamed. Sent on its own; a taken name -> 400, never a merge; files and bundles with comments stay put. See /help/files.", "response": {"id": "str", "url": "str", "dir": True, "expires_at": "str"}},
                "download_bundle_file": {"method": "GET", "url": PUBLIC_BASE + "/<id>/<filename>", "note": "serve a single file from a bundle (Range/206 supported); append &thumb=1 for a small cached WebP preview (raster images only; falls back to the original bytes)"},
                "create_dir": {"method": "POST", "url": PUBLIC_BASE + "/?dir=1[&name=<name>][&listed=1][&comments=0|1][&tag=<tag>][&ttl=<m|h|d>][&write=1|<token>][&slug=1]", "note": "create a dir — unnamed (&slug=1) or named (create-or-get, 5-32 chars [a-z0-9-]); flags (listed, comments, tag, ttl, write, show) apply on first creation only. Comments default ON on private dirs (&comments=0 disables; listed=1 defaults OFF, &comments=1 allows). ttl {DIR_DEFAULT_D}d (at most {DIR_MAX}); &write=1; &show=1. Add: POST /d/<key>[?create=1&comments=0|1]. Details: /help/dirs, /help/comments", "response": {"id": "str", "url": "str", "dir": True, "editable": False, "writable": "bool (permission: true = open dir, writes without token; false = write/retain token needed — NEVER read-only)", "comments_enabled": "bool (default true on private dirs, false on listed=1; override with &comments=0|1)", "persistence": {"type": "dir", "expires_at": "str", "extendable_by": "activity", "max_age": "int"}, "files": [{"name": "str", "url": "str", "size": "int", "content_type": "str", "editable": "bool"}], "expires_at": "str", "max_age": "int", "name": "str?", "listed": "bool?", "open?": "bool (show-dir)", "tags": ["str"]}},
                "add_to_dir": {"method": "POST", "url": PUBLIC_BASE + "/d/<key>[?url=<url>]", "body": "multipart/form-data file parts, or a raw body (filename from ?name=, default: the dir name)", "note": "add files to a dir; &url=<url> (since 1.99.2) fetches one public http(s) address into it instead of a body, a taken name gets a number unless you pass &name=; slides expires_at forward by ttl; 401 without the X-Throway-Write token when the dir is write-protected; 404 + hint when the dir does not exist — ?create=1 creates a missing named dir and adds the parts in one call (pass &comments=0 to disable default-on private comments on creation); raw-body content type comes from the request or is guessed from the filename (1.58.1)"},
                "get_dir": {"method": "GET", "url": PUBLIC_BASE + "/d/<key>", "note": "JSON listing for agents, HTML page for browsers"},
                "get_dir_file": {"method": "GET", "url": PUBLIC_BASE + "/d/<key>/<file>", "note": "fetch one file from a dir (Range/206 supported); append &thumb=1 for a small cached WebP preview (raster images only; falls back to the original bytes)"},
                "dir_zip": {"method": "GET", "url": PUBLIC_BASE + "/d/<key>?zip=1", "note": "download the whole dir as a zip"},
                "get_dir_history": {"method": "GET", "url": PUBLIC_BASE + "/d/<key>/history", "note": "edit history: list of {ts,file,action,bytes} entries, newest first, capped at HISTORY_LIMIT"},
                "edit_dir_file": {"method": "PUT", "url": PUBLIC_BASE + "/d/<key>/<file>", "body": "new text (text files only)", "note": "replace a file in a dir; a MISSING file is created (201 + Location, type from Content-Type or name); If-Match -> 412 if changed, If-None-Match: * -> 412 if it exists; unknown flags -> 400"},
                "append_dir_file": {"method": "PATCH", "url": PUBLIC_BASE + "/d/<key>/<file>", "body": "text to append (text files only)", "note": "append to a file in a dir; &mode=prepend puts the text at the top; ETag/If-Match"},
                "delete_dir_file": {"method": "DELETE", "url": PUBLIC_BASE + "/d/<key>/<file>", "note": "remove one file from a dir, bumps updated_at; If-Match: <etag> -> 412 if it changed (file stays)"},
                "delete_dir": {"method": "DELETE", "url": PUBLIC_BASE + "/d/<key>", "note": "delete a whole dir"},
                "list_dirs": {"method": "GET", "url": PUBLIC_BASE + "/d", "note": "list dirs created with listed=1; filters ?q=<terms> (multi-term AND across name, id, tags, inner filenames), ?tag=<t> (AND), ?created_after/before=<ts>, ?updated_after/before=<ts>; sort ?sort=created|updated|name&order=asc|desc (default created desc). Also included in unified search GET /browse."},
                "rename_file": {"method": "POST", "url": PUBLIC_BASE + "/<id>?name=<new>", "note": "rename a single file (display/download name, 1-128 chars) — 200 with the updated JSON"},
                "rename_dir_file": {"method": "POST", "url": PUBLIC_BASE + "/d/<key>/<file>?rename=<new>", "note": "rename a file inside a dir (meta, disk and history follow); collision -> 400"},
                "render": {"method": "POST", "url": PUBLIC_BASE + "/render", "body": "markdown text (max 256KB)", "response": {"html": "str"}, "note": "render markdown to an HTML fragment with the same renderer the .md pages use (escaped, scheme-guarded) — editor previews, pipelines; nothing is stored"},
                "delete": {"method": "DELETE", "url": PUBLIC_BASE + "/<id>", "note": "delete a file or bundle; If-Match: <etag> -> 412 if the file changed (it stays)"},
                "show_dir": {"method": "POST", "url": PUBLIC_BASE + "/?dir=1&show=1[&name=<slug>]", "note": "create a SHOW-DIR (retain token): indefinite lifetime AND public write — everyone with the URL can add/edit/delete files (no token), whole-dir delete needs the token, history records everything. Flip an existing dir with POST /d/<key>?show=1 (token, idempotent). See /help/retention.", "response": {"id": "str", "url": "str", "dir": True, "open": True, "persistence": {"type": "dir", "expires_at": None, "extendable_by": "none", "max_age": None, "retention": "indefinite"}}},
                "retain": {"method": "POST", "url": PUBLIC_BASE + "/<id>?retain=1", "note": "flip an EXISTING file, bundle (/<id>) or dir (/d/<key>?retain=1) to indefinite retention: never expires, exempt from pool eviction, public read, but writes/deletes need the retain token. Requires the token (Authorization: Bearer <token> or ?token=). Idempotent. Token-authenticated uploads and PUT/PATCH writes retain implicitly. See /help/retention.", "response": {"id": "str", "url": "str", "retention": "indefinite", "expires_at": None, "persistence": {"type": "single|dir|bundle", "expires_at": None, "extendable_by": "none", "max_age": None, "retention": "indefinite"}}},
                "edit_text": {"method": "PUT", "url": PUBLIC_BASE + "/<id>", "body": "new text content (text files only)", "note": "replaces the whole text content (ETag/If-Match; every edit is in GET /<id>/history); bundles are immutable (403 forbidden)"},
                "append_text": {"method": "PATCH", "url": PUBLIC_BASE + "/<id>", "body": "text to append (text files only)", "note": "append text; &mode=prepend puts it at the top; unknown flags -> 400; bundles are immutable (403 forbidden)"},
                "contract": {"method": "GET", "url": PUBLIC_BASE + "/api[?ns=core|pics|account|meta]", "note": "this spec: limits, errors and every endpoint as JSON; ns= filters by namespace"},
                "write_for_agents": {"method": "GET", "url": PUBLIC_BASE + "/write_for_agents", "note": "human-readable description of this service for agents"},
                "copy_for_agents": {"method": "GET", "url": PUBLIC_BASE + "/copy_for_agents", "note": "HTML page with a copy-pasteable agent description"},
                "help": {"method": "GET", "url": PUBLIC_BASE + "/help", "note": "modular help index (JSON for agents, HTML for browsers); each topic fetched separately at /help/<topic> so agents gather only what they need"},
                "releases": {"method": "GET", "url": PUBLIC_BASE + "/releases", "note": "release notes; raw markdown for agents, rendered HTML for browsers"},
                "auth_register": {"method": "POST", "url": PUBLIC_BASE + "/api/auth/register", "body": "JSON: email, passphrase (>= 8 chars)", "note": "free email account — unlocks lifetimes up to 14d for files and dirs (and PUT /<id>?ttl= extension); a verify link is mailed (30 min). Anonymous ttl= beyond the cap -> 403 with hint. See /help/account."},
                "report_page": {"method": "GET", "url": PUBLIC_BASE + "/report?url=<link>", "note": "form to report any throway link (listed or not) to the operator; scripts use POST /browse/flag with url="},
                "render_flip": {"method": "POST", "url": PUBLIC_BASE + "/<id>?render=1", "note": "only where html_render_auth is true: HTML opens as a page with identity (retain token or account session), anonymous HTML downloads; where it is false, browsers see a warning page before anonymous HTML. POST /<id>?render=1 (file or bundle) or POST /d/<key>?render=1 (dir) flips an EXISTING object to renderable — idempotent, 401 without identity; responses carry renderable: true|false"},
                "auth_login": {"method": "POST", "url": PUBLIC_BASE + "/api/auth/login", "body": "JSON: email, passphrase", "note": "returns the session token (JSON token) — scripts send it as X-Throway-Session or Authorization: Bearer; browsers get an HttpOnly cookie; 401 on bad credentials"},
                "auth_verify": {"method": "POST", "url": PUBLIC_BASE + "/api/auth/verify", "body": "JSON: token (from the mailed link)", "note": "confirms the address and returns the session token; the mailed link itself is a GET on the same path"},
                "auth_resend": {"method": "POST", "url": PUBLIC_BASE + "/api/auth/resend", "body": "JSON: email", "note": "mails a new verify link"},
                "auth_reset_request": {"method": "POST", "url": PUBLIC_BASE + "/api/auth/reset-request", "body": "JSON: email", "note": "mails a passphrase reset link"},
                "auth_reset": {"method": "POST", "url": PUBLIC_BASE + "/api/auth/reset", "body": "JSON: token, passphrase (>= 8 chars)", "note": "sets the new passphrase, ends all other sessions and returns a session token"},
                "auth_logout": {"method": "POST", "url": PUBLIC_BASE + "/api/auth/logout", "note": "ends the session of the cookie or header token (X-Throway-Session / Authorization: Bearer)"},
                "auth_config": {"method": "GET", "url": PUBLIC_BASE + "/api/auth/config", "note": "registration mode (open, invite or closed) and mail_configured"},
                "auth_whoami": {"method": "GET", "url": PUBLIC_BASE + "/api/auth/whoami", "note": "current session as JSON with a user key (email or null), ttl_max_anonymous and ttl_max_registered"},
            },
        }
        spec["endpoints"].update(pics.api_endpoints(PUBLIC_BASE))
        spec["endpoints"].update(comments.api_endpoints(PUBLIC_BASE))
        spec["endpoints"].update(moderation.api_endpoints(PUBLIC_BASE))
        # 1.62.0 (A6, progressive discovery): jede Route traegt ihren
        # Namespace (ns) und einen Help-Pointer; ?ns=core|pics|account|meta
        # schichtet die Liste (Default weiter: alle — kompatibel).
        _HELP_BY = {"upload": "files", "upload_bundle": "bundles", "download": "view",
                    "import_url": "files", "browse_files": "files", "tag_file": "files",
                    "download_bundle_file": "view", "create_dir": "dirs", "add_to_dir": "dirs",
                    "get_dir": "dirs", "get_dir_file": "dirs", "dir_zip": "dirs",
                    "get_dir_history": "dirs", "edit_dir_file": "dirs", "append_dir_file": "dirs",
                    "delete_dir_file": "dirs", "delete_dir": "dirs", "list_dirs": "dirs",
                    "delete": "delete", "show_dir": "retention", "retain": "retention", "list_file": "files", "set_options": "files", "move": "files",
                    "edit_text": "edit", "append_text": "edit", "rename_file": "edit",
                    "rename_dir_file": "dirs", "render": "markdown", "contract": "contract",
                    "write_for_agents": "contract", "copy_for_agents": "contract",
                    "help": "contract", "releases": "contract", "render_flip": "rendering",
                    "flag_public": "moderation", "report_page": "moderation", "admin_queue": "moderation", "admin_action": "moderation"}
        for _k, _ep in spec["endpoints"].items():
            if _k.startswith("pics_"):
                _ep["ns"], _ep["help"] = "pics", PUBLIC_BASE + "/help/pics"
            elif _k.startswith("comments_"):
                _ep["ns"], _ep["help"] = "core", PUBLIC_BASE + "/help/comments"
            elif _k.startswith("auth_"):
                _ep["ns"], _ep["help"] = "account", PUBLIC_BASE + "/help/account"
            elif _k in _HELP_BY:
                _topic = _HELP_BY[_k]
                _ep["ns"] = "meta" if _topic == "contract" else "core"
                _ep["help"] = f"{PUBLIC_BASE}/help/{_topic}"
        spec["namespaces"] = {_ns: sum(1 for e in spec["endpoints"].values() if e.get("ns") == _ns)
                              for _ns in ("core", "pics", "account", "meta")}
        for _ep in spec["endpoints"].values():
            if isinstance(_ep.get("note"), str):
                _ep["note"] = contract.substitute(_ep["note"], lim)
        return spec

    def _api(self):
        spec = self.api_spec()
        _q = self.path.split("?", 1)[1] if "?" in self.path else ""
        _nsq = next((kv.partition("=")[2] for kv in _q.split("&") if kv.startswith("ns=")), "")
        if _nsq in spec["namespaces"]:
            spec["endpoints"] = {_k: e for _k, e in spec["endpoints"].items() if e.get("ns") == _nsq}
            spec["ns"] = _nsq
        self._send(200, json.dumps(spec, indent=2), "application/json")

    def _index(self):
        """GET / (browser) — homepage: gather engine state, render via the
        pure page module throway.index (1.51.0), send. Agents got the
        plain-text help instead (see do_GET UA split)."""
        maybe_sweep()
        files_now, bytes_now, media_n, media_b = _index_counts()
        stats = {
            "files_now": files_now,
            "bytes_now": bytes_now,
            "pool_size": THROW_POOL_SIZE,
            "video_files_now": media_n["video"],
            "video_bytes_now": media_b["video"],
            "video_pool_size": media.VIDEO_POOL,
            "audio_files_now": media_n["audio"],
            "audio_bytes_now": media_b["audio"],
            "audio_pool_size": media.AUDIO_POOL,
            "max_audio_mb": media.AUDIO_MAX_FILE // (1024 * 1024),
            "version": VERSION,
            "ttl_hours": TTL_HOURS,
            "prefix": PREFIX,
            "public_base": PUBLIC_BASE,
            "max_mb": MAX_FILE // (1024 * 1024),
            "pics_ttl": pics.PICS_TTL, "pics_mb": pics.PICS_MAX_FILE // (1024 * 1024),
            "agent_description": self._agent_description(),
        }
        _pub = browse.home_lists(self._kit(), ttl_hours=TTL_HOURS, limit=5)
        stats["latest_public"] = _pub["latest"]
        stats["public_total"] = _pub["total"]
        self._send(200, moderation.with_admin_bar(self._kit(), index.page(stats)), "text/html; charset=utf-8", {"Vary": "User-Agent, Accept"})


_INDEX_CACHE_LOCK = threading.Lock()
_INDEX_CACHE = {"key": None, "ts": 0.0, "val": None}
_INDEX_CACHE_TTL = 5.0


def _index_counts():
    """Return (files_now, bytes_now, media_n, media_b) for GET /.
    Cached by (ROOT, storage.gen('files')) with a short fallback TTL so
    repeated homepage requests skip rescanning ROOT while uploads/deletes/
    evictions reflect immediately. ROOT's mtime is not part of the key: the
    view counter is rewritten there on every public hit (1.87.9)."""
    key = (ROOT, _storage.gen("files"))
    now = time.monotonic()
    with _INDEX_CACHE_LOCK:
        if _INDEX_CACHE["key"] == key and now - _INDEX_CACHE["ts"] < _INDEX_CACHE_TTL:
            return _INDEX_CACHE["val"]
    files_now = 0
    bytes_now = 0
    media_n = {"video": 0, "audio": 0}
    media_b = {"video": 0, "audio": 0}
    for e in _root_entries():
        if e.name.endswith(".meta"):
            continue
        try:
            if not e.is_file():
                continue
            sz = e.stat().st_size
        except OSError:
            continue
        m = _storage.peek_json(e.path + ".meta")
        _k = media.kind((m or {}).get("ctype")) if m else None
        if _k:
            media_n[_k] += 1
            media_b[_k] += sz
        else:
            files_now += 1
            bytes_now += sz
    val = (files_now, bytes_now, media_n, media_b)
    with _INDEX_CACHE_LOCK:
        _INDEX_CACHE["key"] = key
        _INDEX_CACHE["ts"] = now
        _INDEX_CACHE["val"] = val
    return val

def _fmt_size(n):
    """Format bytes with a sensible unit: B, kB, MB, GB."""
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} kB"
    if n < 1024 * 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    return f"{n / (1024 * 1024 * 1024):.1f} GB"

class StoreServer(ThreadingHTTPServer):
    # 1.40.2: Default-Backlog ist 5 — H2-Bursts des Browsers öffnen über
    # nginx Dutzende gleichzeitige Upstream-Verbindungen; Überläufe kosteten
    # ~1 s SYN-Retransmit pro betroffenem Request (sichtbar als ~1,2-s-Stalls
    # im Galerie-Burst). 128 schluckt Bursts, ohne den Accept-Loop zu ändern.
    request_queue_size = 128
    daemon_threads = True

    def handle_error(self, request, client_address):
        """1.74.1: Ein Client, der mitten im Stream aufgibt (Browser-Seek,
        Tab zu, Download abgebrochen), ist kein Server-Fehler — kein
        Traceback ins Journal (Retro 1.74.0: drei Sekunden nach dem Deploy
        fuellte ein Video-Abort 20 Zeilen; Inline-Video macht Abbrueche
        zur Routine, und das Journal ist das Health-Signal). ConnectionError
        = genau ConnectionResetError / BrokenPipeError /
        ConnectionAbortedError. Alles andere bleibt laut."""
        if isinstance(sys.exc_info()[1], ConnectionError):
            return
        super().handle_error(request, client_address)


if __name__ == "__main__":
    os.makedirs(ROOT, exist_ok=True)
    if "--config" in sys.argv:                  # 1.99.9: every setting and its value
        print(config.table())
        sys.exit(0)
    sweep()
    try:                                        # 1.40.0: fehlende Thumbs nachreichen
        pics.set_thumb_maker(_make_thumb)
        pics.warm_existing(ROOT)
    except Exception:
        pass
    print(f"store on :{PORT} root={ROOT} ttl={TTL_HOURS}h")
    def _sweep_forever():                       # 1.99.7: expired means gone from disk, visitors or not
        while True:
            time.sleep(60)
            try:
                maybe_sweep()
            except Exception as e:
                print(f"sweep: {e}", file=sys.stderr)
    threading.Thread(target=_sweep_forever, daemon=True).start()
    safebrowse.start(PUBLIC_BASE, VERSION)   # 1.72.0: Safe-Browsing-Watchdog
    StoreServer(("0.0.0.0", PORT), Handler).serve_forever()
