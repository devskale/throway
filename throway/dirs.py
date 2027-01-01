"""dirs — the unified dir storage for throway (see /help/dirs).

One concept under /d/<key>: a workspace directory with a <key>.meta
manifest + a <key>.history log, addressable by opaque slug id (1.67.0; legacy
hex runs out) or by name
(create-or-get). Sliding lifetime, optional write token, edit history,
whole-dir zip. Extracted from store.py in 1.49.0; the dir domain lives
here, the HTTP routing stays in store.py.

ROOT is read from THROWAWAY_ROOT — the same env var store.py reads, in
the same process, so both always agree.

Interface (the whole surface store.py needs to know):

    get(kit, key, parts, query)     dispatch GET  /d/<key>[/<file>|/history]
    listing_browse(kit)             dispatch GET  /d (listed dirs only)
    create(kit, key, qp, initial_files, retained)
                                    POST /?dir=1 (create-or-get; multipart
                                    parts on an existing named dir ADD)
    post_add(kit, key)              POST /d/<key> — add multipart files.
                                    None = dir missing (dispatcher 404s);
                                    True = a guard already answered.
    share_store(kit, data, name_hint, ctype, share, ttl_seconds, retained)
                                    POST /?share=<name> — single file under
                                    a chosen name at /d/<name> (dir machinery)
    edit(kit, key, parts, append)   PUT/PATCH /d/<key>/<file>
    delete(kit, key, parts)         DELETE /d/<key>[/<file>]
    show_flip(kit, key)             POST /d/<key>?show=1 (token)
    retain_flip(kit, key)           POST /d/<key>?retain=1 (token)
    response(kit, key, dirpath, meta, write_token=None)
                                    JSON dir response (also the legacy
                                    /<dir-id> GET path in store.py)
    listing(kit, key, dirpath, meta)
                                    HTML dir listing (legacy path too)
    sweep(now)                      delete expired dirs (engine sweep hook)
    ns_total()                      bytes across all dirs (pool accounting)
    evict_units()                   yield (path, True, mtime) per
                                    non-retained dir (engine eviction hook)
    parse_ttl(s)                    &ttl= parsing, clamped [MIN_AGE, MAX_AGE]
    NS / MIN_AGE / MAX_AGE / DEFAULT_AGE / ABS_MAX / HISTORY_LIMIT
                                    config (env-tuned here; store.py aliases)
    HELP_TOPICS                     entries for /help

The kit is the seam (architecture review 2026-10-04): this module never
sees the Handler, only the request kit store.py builds per request.
Everything below the interface line is implementation; tests drive it
through HTTP.
"""
import hmac
import json
import mimetypes
import os
import re
import secrets

from throway import storage as _storage
import time
from urllib.parse import quote, quote_plus, unquote, unquote_plus

from throway import guard, htmlscan, og, pagecsp, retain, slugid, warnpage


def _env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


NS = "d"
ROOT = os.environ.get("THROWAWAY_ROOT", "/srv/storage2/throway")

MIN_AGE = _env_int("THROWAWAY_DIR_MIN_AGE", 4 * 3600)               # min sliding lifetime (4h)
MAX_AGE = _env_int("THROWAWAY_DIR_MAX_AGE", 14 * 24 * 3600)         # max sliding lifetime (14 days)
DEFAULT_AGE = _env_int("THROWAWAY_DIR_DEFAULT_AGE", 7 * 24 * 3600)  # default when &ttl= not given
ABS_MAX = _env_int("THROWAWAY_DIR_ABS_MAX", 30 * 24 * 3600)         # absolute lifetime ceiling (30d)
HISTORY_LIMIT = _env_int("THROWAWAY_HISTORY_LIMIT", 50)             # history entries kept per dir

RESERVED_NAMES = {
    "api", "index", "d", "releases", "llms", "llms-full", "llms_full",
    "write_for_agents", "copy_for_agents", "store", "static", "favicon",
    "robots", "sitemap", "assets", "health", "browse", "list", "pics",
    "admin", "report",
}


# --- mutation lock -----------------------------------------------------------

_LOCK = _storage.lock_for("dirs")   # 1.52.0: Mechanik im storage-Modul


def _locked(fn):
    """Serialize dir mutations (RLock, reentrant). Retro 2026-10-02
    hard-validate: read-modify-write races on meta/history lost files
    under parallel writes (show-dirs are parallel writers by design)."""
    def wrapper(*a, **kw):
        with _LOCK:
            return fn(*a, **kw)
    return wrapper


# --- storage helpers ---------------------------------------------------------

def _path(key):
    """On-disk path for a dir, keyed by id or name (always ROOT/d/<key>;
    ids are hex, names are [a-z0-9-] — both share the /d namespace, so
    they never collide with file/bundle ids at ROOT/<id>)."""
    return os.path.join(ROOT, NS, os.path.basename(key))


def _meta_path(key):
    return os.path.join(_path(key), key + ".meta")


def _meta(key):
    return _storage.read_json(_meta_path(key))


def _peek_meta(key):
    return _storage.peek_json(_meta_path(key))


def _history_path(key):
    return os.path.join(_path(key), key + ".history")


def _history(key):
    """Read a dir's history log (list of entries, newest last)."""
    hp = _history_path(key)
    if os.path.isfile(hp):
        try:
            with open(hp, "r", encoding="utf-8") as _f:
                return json.load(_f)
        except Exception:
            pass
    return []


@_locked
def _append_history(kit, key, entry):
    """Append a history entry, trimmed to HISTORY_LIMIT newest."""
    h = _history(key)
    h.append(entry)
    if len(h) > HISTORY_LIMIT:
        h = h[-HISTORY_LIMIT:]
    kit.atomic_json(_history_path(key), h)


def _touch(meta, now):
    """Slide a dir's expiry forward by its TTL on activity, capped at an
    absolute ceiling from creation. Returns the new expires timestamp
    (None for retained dirs — they never expire)."""
    if meta.get("retain"):
        meta["updated"] = now
        return None
    ttl = meta.get("max_age", DEFAULT_AGE)
    created = meta.get("created", now)
    # sliding: now + ttl, but never beyond created + ABS_MAX
    expires = min(now + ttl, created + ABS_MAX)
    meta["expires"] = expires
    meta["updated"] = now
    return expires


def _size(p):
    """Total bytes of all files inside a dir (excl. .meta/.history)."""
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


def _retain(kit, key):
    """Flip a dir's manifest to indefinite retention. True on success."""
    m = _meta(key)
    if not m:
        return False
    if not m.get("retain"):
        kit.mark_retained(m)
        kit.atomic_json(_meta_path(key), m)
    return True


# --- name / ttl rules --------------------------------------------------------

def valid_name(name):
    """Validate a named-dir name per the ruling. Returns (ok, reason).
    Rules: len >4 and <=32; charset [a-z0-9-]; >=1 letter; not reserved."""
    if not name:
        return False, "name required"
    if not (5 <= len(name) <= 32):
        return False, "name must be 5-32 chars"
    if not re.fullmatch(r"[a-z0-9-]+", name):
        return False, "name must be lowercase letters, digits, hyphens"
    if not re.search(r"[a-z]", name):
        return False, "name must contain a letter"
    if name in RESERVED_NAMES:
        return False, "reserved name"
    return True, None


def is_opaque_id(s):
    """True for generated ids: legacy hex-16 (pre-1.67.0 objects live
    on until they expire) or slug-slug-slug (1.67.0+, throway.slugid).
    A dir key is an opaque id (unnamed) or a valid name. Classification
    only — create() takes the intent from its caller (generated=), it
    never infers it from the shape."""
    return slugid.is_opaque_id(s)


def new_key(slug=True):
    """Fresh unnamed dir key: adjektiv-ort-tier (1.68.0; hex-16 for
    slug=False — agents without ?slug=1), collision-checked against the
    /d namespace (ids and names share one disk namespace)."""
    return slugid.new_id(exists=lambda k: os.path.exists(_path(k)), slug=slug)


def parse_ttl(s):
    """Parse a &ttl= value into seconds, clamped to [MIN_AGE, MAX_AGE].
    Accepts plain hours (number), 'h' suffix, or 'd' suffix. Returns None if unparseable."""
    if not s:
        return None
    s = s.strip().lower()
    m = re.fullmatch(r"(\d+)\s*(h|d)?", s)
    if not m:
        return None
    n = int(m.group(1))
    unit = m.group(2)
    if unit == "d":
        secs = n * 24 * 3600
    else:
        secs = n * 3600  # bare number or 'h' = hours
    if secs <= 0:
        return None
    return max(MIN_AGE, min(secs, MAX_AGE))


# --- write gates -------------------------------------------------------------

def _write_denied(kit, key):
    """Issue throway-dir-write-token: None when writing is allowed, else
    an (http_code, json_error) tuple. Dirs without a write_token stay
    open as ever (backward compatible). Protected dirs require the
    token via the X-Throway-Write header or ?write=<token>, compared
    constant-time."""
    m = _meta(key)
    if not m:
        return None
    if m.get("write_token"):
        given = kit.write_token_given()
        if not given:
            return (401, {"code": "write_denied",
                          "error": "write token required: send the X-Throway-Write "
                                   "header or ?write=<token>",
                          "hint": "the token was shown exactly once in the create response "
                                  "(write_token); without it this dir is read-only for you — "
                                  "reads, history and zip stay open; see /help/dirs"})
        if not hmac.compare_digest(given.encode(), m["write_token"].encode()):
            return (401, {"code": "write_denied", "error": "invalid write token",
                          "hint": "tokens are compared exactly and create-or-get never "
                                  "re-reveals them; see /help/dirs"})
    if m.get("open"):
        return None      # show-dir: everyone with the URL may write
    return kit.retain_write_denied(m)


def _write_guard(kit, key):
    """Send the 401 when _write_denied fires; True = request handled.
    A token-authenticated write also retains the dir (write implies
    retention)."""
    denied = _write_denied(kit, key)
    if denied:
        kit.send(denied[0], json.dumps(denied[1]), "application/json")
        return True
    if retain.valid(kit.retain_token()):
        _retain(kit, key)
    return False


# --- write path --------------------------------------------------------------

def _guard_files(kit, files):
    """Reject anonymous HTML phishing/redirector uploads in dirs (1.70.0)."""
    auth = kit.is_authenticated()
    for n, d, c in files:
        safe = kit.safe_name(n) or n or ""
        ct_eff = mimetypes.guess_type(safe)[0] or c
        reason = guard.check_html_abuse(d, ct_eff, authenticated=auth)
        if reason:
            kit.err(403, f"{safe}: {reason}" if safe else reason,
                    hint="sign in with a free account (/help/account) or upload as plain text")
            return True
    return False


def _files_rejected(kit, files, used=0):
    """Checks before anything is written: a usable name, sizes, the HTML guard.
    True = an error was sent. used = bytes already in the dir."""
    named = [(kit.safe_name(n), d) for n, d, _ in files if kit.safe_name(n)]
    if not named:
        kit.err(400, "no usable file name")
        return True
    for safe, d in named:
        if len(d) > kit.max_file:
            kit.err(413, f"too large (max 5MB): {safe}")
            return True
        used += len(d)
        if used > kit.pool_size:
            kit.err(413, "dir too large (pool max 100MB)")
            return True
    return _guard_files(kit, files)


@_locked
def _write_files(kit, key, dirpath, meta, files, create=False):
    """Write new files into a dir, update meta + stats + history.
    Returns (files_map, added_bytes, added_count)."""
    clean = []
    total = 0
    for n, d, c in files:
        safe = kit.safe_name(n)
        if not safe:
            continue
        if len(d) > kit.max_file:
            return None
        total += len(d)
        if total > kit.pool_size:
            return None
        clean.append((safe, d, c))
    if not clean:
        return None
    files_map = meta.get("files", {})
    existing = set(os.listdir(dirpath))
    meta_name = key + ".meta"
    existing.discard(meta_name)
    existing.discard(key + ".history")
    added = 0
    added_bytes = 0
    written = []
    for n, d, c in clean:
        safe = kit.safe_name(n)
        if not safe:
            continue
        name = kit.dedupe_names([safe] + [x for x in existing if x != safe])[0]
        _storage.atomic_bytes(os.path.join(dirpath, name), d)
        files_map[name] = mimetypes.guess_type(name)[0] or c or "application/octet-stream"
        existing.add(name)
        written.append((name, len(d)))
        added += 1
        added_bytes += len(d)
    meta["files"] = files_map
    guard.mark_renderable(meta, kit.is_authenticated())   # 1.71.0: write implies
    _touch(meta, time.time())
    kit.atomic_json(_meta_path(key), meta)
    # History am ERFOLGsort (CR 1.48.2): NUR die neu geschriebenen
    # Namen (deduped) — files_map enthaelt auch die alten Dateien
    for name, nbytes in written:
        # 1.60.0: added_bytes gleich beim Add loggen (vorher fehlte es —
        # die History-Seite zeigte "added ? bytes")
        _append_history(kit, key, {"ts": time.time(), "action": "add", "file": name,
                                   "added_bytes": nbytes})
    kit.bump_stats(added, added_bytes)
    return (files_map, added_bytes, added)


# --- dispatch: create / add / share ------------------------------------------

@_locked
def create(kit, key, qp, initial_files=None, retained=False, generated=False):
    """Create (or get, if it already exists) a dir. key is a name
    (generated=False: create-or-get) or a server-generated id
    (generated=True: slug-slug-slug, 1.67.0+ — legacy hex-16 before).
    initial_files is a list of (name, data, ctype) or None."""
    now = time.time()
    dirpath = _path(key)
    existing = _meta(key)
    # create-or-get gilt fuer Named-Dirs ODER, wenn unter dem Key schon ein
    # Entry liegt ("name-first", 1.67.0). Die Absicht liefert der Aufrufer
    # (generated=), nicht das Muster: ein Name wie "swift-river-otter"
    # bleibt Name (meta["name"], Listing-Titel), auch wenn er slug-foermig
    # ist — und ein frisch generierter Key nie ein fremder Dir.
    if existing is not None or not generated:
        if existing is not None:
            if kit.meta_expired(existing, now):
                _storage.remove_tree(dirpath, ROOT)
                existing = None
            else:
                if initial_files:
                    # P5 (sota): create-or-get mit Multipart-Parts fuegt
                    # die Parts hinzu (gleiches Verhalten wie POST
                    # /d/<key>) statt sie still zu verwerfen — ein
                    # Agent-Retry-Loop konvergiert so ohne Datenverlust.
                    if _write_guard(kit, key):
                        return True   # 401 bereits gesendet
                    meta = _meta(key) or existing
                    dp = _path(key)
                    if _files_rejected(kit, initial_files, _size(dp)):
                        return True
                    _write_files(kit, key, dp, meta, initial_files)
                    kit.evict_pool()
                    return response(kit, key, dp, meta)
                return response(kit, key, dirpath, existing)
    if initial_files and _files_rejected(kit, initial_files):
        return True
    os.makedirs(dirpath, exist_ok=True)
    ttl = parse_ttl((qp.get("ttl") or [""])[0]) or DEFAULT_AGE
    qs = kit.query
    listed = "listed=1" in qs
    show = "show=1" in qs
    from throway import comments as _comments
    ok_cmt, cmt_flag = _comments.parse_flag(qp)
    if not ok_cmt:
        return kit.err(400, cmt_flag)
    tags = kit.parse_tags(qp.get("tag", []))
    write_flag = (qp.get("write") or [""])[0].strip()
    write_token = None
    if write_flag:
        if write_flag == "1":
            write_token = secrets.token_hex(24)
        elif re.fullmatch(r"[A-Za-z0-9._-]{8,64}", write_flag):
            write_token = write_flag
        else:
            return kit.err(400, "invalid write token: use write=1 (server generates) "
                          "or 8-64 chars [A-Za-z0-9._-]")
    meta = {
        "type": "dir",
        "created": now,
        "updated": now,
        "listed": listed,
        "tags": tags,
        "files": {},
    }
    if retained and show:
        meta["retain"] = True          # show-dir: indefinite ...
        meta["open"] = True            # ... and publicly writable
    elif retained:
        meta["retain"] = True          # token-gated: never expires
    else:
        meta["expires"] = now + ttl
        meta["max_age"] = ttl
    if generated:
        meta["id"] = key
    else:
        meta["name"] = key
    if write_token:
        meta["write_token"] = write_token
    if cmt_flag is not None:
        meta["comments_enabled"] = cmt_flag
    guard.mark_renderable(meta, kit.is_authenticated())   # 1.71.0
    kit.atomic_json(_meta_path(key), meta)
    # write initial files (+ history: P5 verlangt 3 adds bei 3 Parts)
    if initial_files:
        _write_files(kit, key, dirpath, meta, initial_files, create=True)
    kit.evict_pool()
    return response(kit, key, dirpath, meta, write_token=write_token)


def post_add(kit, key):
    """POST /d/<key> — add multipart files to an existing dir.
    Returns None when the dir is missing/invalid (the dispatcher answers
    404), True when a guard already answered — Retro hard-validate:
    None must NOT fall through into the raw-upload path."""
    dirpath = _path(key)
    if not os.path.isdir(dirpath):
        return None
    # Body VOR dem Write-Guard lesen + Guard-Return True (nicht None):
    # sonst (a) sendet der Dispatcher nach dem Guard-401 noch ein 404
    # hinterher (Retro review 1.45.4: verifizierte Doppel-Response)
    # und (b) vergiftet der ungelesene Body den Keep-Alive-Socket —
    # die Bytes gelten als naechste Anfrage (phantom-400).
    ctype = kit.content_type
    if not ctype.startswith("multipart/form-data"):
        return kit.err(400, "dir add requires multipart")
    payload = kit.read_body()
    if payload is None:
        return kit.err(411, "length required")
    files = kit.parse_multipart(payload, ctype)
    named = [(n, d, c) for (n, d, c) in files if n]
    done, m = _add_named(kit, key, dirpath, named)
    if m is None:
        return done
    kit.evict_pool()
    if form_browser(kit):            # 1.60.0: Formular -> zurueck zur Dir-Seite (PRG)
        return redirect_dir(kit, key)
    return response(kit, key, dirpath, m)


@_locked
def _add_named(kit, key, dirpath, named):
    """The locked part of post_add: guard, load, check and write see ONE
    manifest. Loaded outside the lock it was written back stale, and parallel
    adds dropped each other's files and comments (1.87.2). Returns
    (post_add's result, None) when nothing was stored, else (None, manifest)."""
    if _write_guard(kit, key):
        return True, None      # 401 bereits gesendet — NICHT None als Ergebnis
    m = _meta(key)
    if not m or m.get("type") != "dir":
        return None, None
    if kit.meta_expired(m, time.time()):
        _storage.remove_tree(dirpath, ROOT)
        return kit.err(404, "expired"), None
    if not named:
        return kit.err(400, "no file parts"), None
    if _files_rejected(kit, named, _size(dirpath)):
        return True, None
    _write_files(kit, key, dirpath, m, named)
    return None, m


@_locked
def share_store(kit, data, name_hint, ctype, share, ttl_seconds=None,
                retained=False, comments_enabled=None):
    """POST /?share=<name> — store a single file under a chosen, memorable
    name (create-or-get, like a named dir) at /d/<name>. Reuses the dir
    machinery: sliding lifetime (default 7d, ttl= clamped [4h,14d])."""
    ok, reason = valid_name(share)
    if not ok:
        return kit.err(400, f"invalid share name: {reason}")
    if len(data) > kit.max_file:
        return kit.err(413, "too large (max 5MB)")
    fname = name_hint or "file"
    if _guard_files(kit, [(fname, data, ctype)]):
        return True
    key = share
    dirpath = _path(key)
    now = time.time()
    meta = _meta(key)
    if kit.meta_expired(meta, now):
        _storage.remove_tree(dirpath, ROOT)
        meta = None
    if meta is not None:
        if _write_guard(kit, key):
            return
        # der Guard kann die Dir soeben retained gemacht haben
        # (write implies retention) — Meta neu laden, sonst schreibt
        # _write_files das stale Meta zurueck (Retro hard-validate)
        meta = _meta(key)
    if meta is None:
        os.makedirs(dirpath, exist_ok=True)
        ttl = ttl_seconds or DEFAULT_AGE
        meta = {
            "type": "dir",
            "created": now,
            "updated": now,
            "listed": False,
            "tags": [],
            "files": {},
            "name": key,
        }
        if retained:
            meta["retain"] = True          # token-gated: never expires
        else:
            meta["expires"] = now + ttl
            meta["max_age"] = ttl
        if comments_enabled is not None:
            meta["comments_enabled"] = bool(comments_enabled)
        kit.atomic_json(_meta_path(key), meta)
    fname = name_hint or "file"
    r = _write_files(kit, key, dirpath, meta, [(fname, data, ctype)], create=True)
    if r is None:
        return kit.err(413, "store failed (too large?)")
    kit.evict_pool()
    return response(kit, key, dirpath, meta)


# --- dispatch: read paths ----------------------------------------------------

def get(kit, key, parts, query):
    """GET /d/<key>[/<file>] — listing, a file, zip, or history."""
    dirpath = _path(key)
    m = _meta(key)
    now = time.time()
    if not m or m.get("type") != "dir":
        return kit.err(404, "not found")
    if kit.meta_expired(m, now):
        _storage.remove_tree(dirpath, ROOT)
        return kit.gone("expired")
    force_dl = "download=1" in query
    # /d/<key>/history
    if len(parts) >= 2 and parts[1] == "history" and len(parts) == 2:
        return _history_view(kit, key, dirpath, m)
    # /d/<key>/<file>
    if len(parts) >= 2 and parts[1]:
        fname = os.path.basename(unquote(parts[1]))
        if not fname or fname.endswith(".meta") or fname.endswith(".history") or fname.endswith(".thumb") or fname.endswith(".thumbtmp"):
            return kit.err(404, "not found")
        fpath = os.path.join(dirpath, fname)
        ctype = m.get("files", {}).get(fname) or mimetypes.guess_type(fname)[0] or "application/octet-stream"
        if not os.path.isfile(fpath):
            # 1.65.0: ?edit=1 auf eine fehlende Datei = Editor im Create-Modus
            # (PUT legt an, 201). Ohne edit=1 weiterhin 404 (Vertrag unveraendert).
            if "edit=1" in query and not kit.is_agent() and not fname.endswith((".meta", ".history", ".thumb")):
                base = f"{kit.prefix}/{NS}/{key}"
                return editor_page(kit, title=fname, content=b"", put_url=f"{base}/{quote(fname)}",
                                   patch_url=f"{base}/{quote(fname)}", back_url=base,
                                   raw_url=f"{base}/{quote(fname)}", history_url=f"{base}/history",
                                   protected=bool(m.get("write_token")) and not m.get("open"),
                                   create=True, markdown=ctype == "text/markdown")
            return kit.err(404, "not found")
        if "thumb=1" in query:
            return kit.serve_thumb(fpath, ctype)
        # 1.60.0: ?edit=1 — Editor fuer Text (Browser); Agenten + Binaer
        # bekommen weiterhin die Rohdatei (kein Contract-Bruch).
        if "edit=1" in query and not kit.is_agent():
            if not kit.is_editable(ctype):
                return _not_text_page(kit, fname, f"{kit.prefix}/{NS}/{key}")
            with open(fpath, "rb") as _f:
                content = _f.read()
            base = f"{kit.prefix}/{NS}/{key}"
            return editor_page(kit, title=fname, content=content,
                               put_url=f"{base}/{quote(fname)}", patch_url=f"{base}/{quote(fname)}",
                               back_url=base, raw_url=f"{base}/{quote(fname)}",
                               history_url=f"{base}/history",
                               protected=bool(m.get("write_token")) and not m.get("open"),
                               etag=kit.etag_bytes(content), markdown=ctype == "text/markdown")
        if (guard.is_document_html(ctype) and not force_dl
                and warnpage.gate(kit, "dir", key, m, fname)):
            return
        if m.get("listed") and not kit.previewing():
            kit.record_view("dir", key)
        file_url = f"{kit.prefix}/{NS}/{key}/{quote(fname)}"
        if kit.serve_markdown(fpath, ctype, fname, fname, meta=m,
                              edit_url=f"{file_url}?edit=1",
                              history_url=f"{kit.prefix}/{NS}/{key}/history",
                              scope="dir", key=key):
            return
        return kit.serve_file(fpath, ctype, fname, force_dl, f"{NS}/{key}/{fname}",
                              renderable=guard.renderable(m), meta=m, scope="dir", key=key)
    if m.get("listed") and not kit.previewing():
        kit.record_view("dir", key)
    # root: zip on ?zip=1 / ?download=1
    if "zip=1" in query or force_dl:
        return kit.serve_zip(dirpath, key)
    # JSON for agents, HTML for browsers
    if kit.wants_agent_repr():
        return response(kit, key, dirpath, m)
    # Issue throway-dir-index-landing: browsers get index.html inline
    # when present (parity with bundles) — ?listing=1 forces the listing.
    index_f = os.path.join(dirpath, "index.html")
    # 1.71.0: index.html nur als Seite, wenn der Dir renderable ist — sonst Listing
    if os.path.isfile(index_f) and "listing=1" not in query and guard.renderable(m):
        if warnpage.gate(kit, "dir", key, m, "index.html"):
            return
        return _serve_index(kit, index_f, dirpath, key, meta=m)
    return listing(kit, key, dirpath, m)


def _serve_index(kit, index_path, dirpath, key, meta=None):
    """Serve a dir's index.html to a browser like a bundle root: inject a
    <base> tag so relative links resolve against /d/<key>/, plus a small
    footer link back to the file listing and comments.js when enabled."""
    with open(index_path, "rb") as f:
        html = f.read()
    base = f'<base href="{kit.prefix}/{NS}/{key}/">'
    head = htmlscan.first_tag_end("head", html)
    if head:
        html = html[:head] + base.encode() + html[head:]
    else:
        html = b"<head>" + base.encode() + b"</head>" + html
    footer = ('<div style="margin:2rem 0 0;padding:.6rem .9rem;border-top:1px solid #e5e7eb;'
              'font:.8rem system-ui,sans-serif;color:#6b7280">'
              '<a href="?listing=1" style="color:#2563eb">files &amp; history</a>'
              ' · throway</div>')
    if b"</body>" in html:
        html = html.replace(b"</body>", footer.encode() + b"</body>", 1)
    else:
        html += footer.encode()
    if kit.previewing():
        return kit.send(200, html, "text/html; charset=utf-8", dict(warnpage.PREVIEW_HEADERS))
    extra_hdrs = {"Content-Disposition": "inline",
                  **guard.security_headers("text/html", scope="dir")}
    from throway import comments as _comments
    if ("comments=0" not in kit.query and "raw=1" not in kit.query
            and _comments.enabled_for(meta)):
        html = _comments.inject_client(html, kit.prefix,
                                       api_path=f"{kit.prefix}/{NS}/{key}/comments")
        extra_hdrs["Vary"] = "User-Agent"
    kit.send(200, html, "text/html; charset=utf-8", extra_hdrs)


def response(kit, key, dirpath, meta, write_token=None, etag=None, status=200, location=None):
    """JSON response for a dir (agents). write_token appears only in
    the creation response — never re-revealed on create-or-get."""
    files = []
    total = 0
    for f in _storage.names(dirpath):
        if f.endswith(".meta") or f.endswith(".history") or f.endswith(".thumb") or f.endswith(".thumbtmp"):
            continue
        fp = os.path.join(dirpath, f)
        sz = _storage.size(fp) if os.path.isfile(fp) else None
        if sz is None:
            continue
        total += sz
        ctype = meta.get("files", {}).get(f, "application/octet-stream")
        files.append({"name": f, "url": f"{kit.public_base}/{NS}/{key}/{quote(f)}", "size": sz,
                      "content_type": ctype, "editable": kit.is_editable(ctype)})
    expires = meta.get("expires")    # None for retained dirs
    resp = {
        "id": key,
        "url": f"{kit.public_base}/{NS}/{key}",
        "dir": True,
        "editable": False,
        "persistence": kit.persistence_block("dir", expires,
                                             max_age=meta.get("max_age"),
                                             extendable_by="activity"),
        "files": files,
        "size": total,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(meta.get("created", 0))),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(meta.get("updated", meta.get("created", 0)))),
        "expires_at": kit.fmt_exp(expires),
        "max_age": meta.get("max_age"),
    }
    if meta.get("name"):
        resp["name"] = meta["name"]
    if meta.get("listed"):
        resp["listed"] = True
    if meta.get("open"):
        resp["open"] = True
    if meta.get("write_token"):
        resp["write_protected"] = True
    # writable = dir-level permission fact: may ANYONE with the URL write
    # (add/edit/delete) without a token? Distinct from editable (content
    # type). false when a write token or retain token gates writes.
    resp["writable"] = not (meta.get("write_token")
                            or (meta.get("retain") and not meta.get("open")))
    # 1.71.0/1.82.0: HTML als Seite, mit Warnseite davor? /help/rendering
    resp.update(guard.response_fields(meta, any(
        guard.is_document_html(t) for t in (meta.get("files") or {}).values())))
    if write_token:
        resp["write_token"] = write_token
        resp["write_note"] = ("store this token now — writes need it as the "
                              "X-Throway-Write header or ?write=")
    if meta.get("tags"):
        resp["tags"] = meta["tags"]
    from throway import comments as _comments
    resp["comments_enabled"] = _comments.enabled_for(meta)
    # 1.66.0: Kommentare leben im Manifest — hier nur die Zaeler, die Liste
    # steht unter /d/<key>/comments (throway.comments)
    from throway import comments as _comments
    c_total, c_open = _comments.counts(meta)
    if c_total:
        resp["comments_total"] = c_total
        resp["comments_open"] = c_open
    hdrs = {"X-Expires": str(expires)} if expires is not None else {}
    hdrs["Link"] = f'<{kit.public_base}/help/dirs>; rel="help"'   # 1.59.0: Topic-Link
    if etag:
        hdrs["ETag"] = etag                                           # 1.62.0: neuer Stand nach PUT/PATCH
    if location:
        hdrs["Location"] = location                                   # 1.64.0: create-on-PUT (201)
    return kit.send(status, json.dumps(resp), "application/json", hdrs)


def listing(kit, key, dirpath, meta):
    """HTML page for a dir viewed in a browser — mobile-friendly, with
    lazy image thumbnails (tiny WebP via ?thumb=1, loaded on scroll)."""
    files = meta.get("files", {})
    esc = kit.html_escape
    rows = []
    total = 0
    for f in _storage.names(dirpath):
        if (f.endswith(".meta") or f.endswith(".history")
                or f.endswith(".thumb") or f.endswith(".thumbtmp")):
            continue
        fp = os.path.join(dirpath, f)
        sz = _storage.size(fp) if os.path.isfile(fp) else None
        if sz is not None:
            ct = files.get(f) or mimetypes.guess_type(f)[0] or "application/octet-stream"
            total += sz
            rows.append((f, sz, ct))
    lis = ""
    for f, s, ct in rows:
        q = esc(quote(f))
        thumb = (f'<img class=thumb src="{q}?thumb=1" alt="" loading=lazy decoding=async width=44 height=44>'
                 if ct.startswith("image/") else "<span class=fico aria-hidden=true></span>")
        acts = ""
        if kit.is_editable(ct):
            acts += f"<a class=lnk href='{q}?edit=1'>edit</a>"
        acts += f"<a class=lnk href='{q}?download=1'>raw</a>"
        acts += f"<button class=lnk type=button data-ren='{q}' title='rename'>rename</button>"
        acts += f"<button class='lnk danger' type=button data-del='{q}'>delete</button>"
        lis += (f"<li>{thumb}<a href='{q}'>{esc(f)}</a>"
                f"<span class=sz>{kit.fmt_size(s)}</span><span class=acts>{acts}</span></li>")
    tags = "".join(f'<span class=tag>{kit.html_escape(t)}</span>' for t in meta.get("tags", []))
    title = meta.get("name") or key
    # agent hint: collapsed for humans, fully in source/a11y-tree for agents
    # that land on the HTML page with a browser UA. Absolute URLs so every
    # line is copy-paste runnable from anywhere.
    durl = f"{kit.public_base}/{NS}/{key}"
    hint = kit.agent_hint(
        f"curl -A curl {durl}                          # JSON listing: files[] with url, size, editable",
        f"curl {durl}/<file>                       # fetch a single file",
        f"curl -OJ '{durl}?zip=1'                      # whole dir as one zip",
        f"curl -X PUT --data-binary @local {durl}/<file>  # replace a text file (PATCH appends)",
        f"curl -A curl {durl}/history                  # edit history (JSON)",
    )
    n = len(rows)
    exp = meta.get("expires")
    if meta.get("retain"):
        when = "never (retained)"
    elif exp:
        iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(exp))
        when = (f"<time datetime='{iso}'>"
                f"{time.strftime('%Y-%m-%d %H:%M', time.gmtime(exp))} UTC</time>")
    else:
        when = "?"
    # 1.60.0 (workspace): write-geschuetzte Dirs zeigen, WARUM nichts geht —
    # und nehmen das Token im Formular entgegen (?write=, dokumentierter Weg).
    protected = bool(meta.get("write_token")) and not meta.get("open")
    ro = ("<p class=meta>read-only for you — this dir is write-protected. Add the write token "
          "(shown once at creation) to add, edit or delete.</p>") if protected else ""
    wt = "<input id=wt type=password placeholder='write token' autocomplete=off>" if protected else ""
    home = kit.public_base + "/"
    h = ("<!doctype html><html lang=en><head><meta charset=utf-8>"
         f"{kit.meta_mobile}"
         + og.meta(title="Dir " + title,
                   description=(f"{n} file{'s' if n != 1 else ''} "
                                "in a throway dir — add, edit and delete over time."),
                   url=durl)
         + f"<base href='{kit.prefix}/{NS}/{key}/'>"
         f"<title>throway dir {title}</title>"
         f"<style>{kit.base_css}"
         ".tag{display:inline-block;background:var(--card);border:1px solid var(--line);border-radius:999px;padding:.1rem .6rem;font-size:.75rem;color:var(--muted);margin-right:.3rem}"
         "p.meta{color:var(--muted);font-size:.85rem;margin:.2rem 0 .8rem}"
         "li{flex-wrap:wrap}"
         ".acts{display:flex;gap:.7rem;align-items:center;font-size:.8rem;flex:none}"
         ".lnk,button.lnk{color:var(--accent);background:none;border:0;font:inherit;font-size:.8rem;padding:0;min-height:44px;cursor:pointer;text-decoration:none;white-space:nowrap;overflow-wrap:normal}"
         ".lnk.danger{color:var(--danger)}"
         "button.btn.danger{background:var(--bg);color:var(--danger);border:1px solid var(--danger)}"
         "button.btn.danger:hover{background:var(--card2)}"
         ".btn.ghost{background:var(--card);color:var(--ink);border:1px solid var(--line);display:inline-flex;align-items:center;min-height:44px;padding:.6rem 1.2rem;border-radius:8px;text-decoration:none;font-size:.95rem;font-weight:600}"
         ".fico{width:44px;height:44px;flex:none;border-radius:6px;background:var(--card2) url('data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 24 24%27 fill=%27none%27 stroke=%27%236b7280%27 stroke-width=%271.5%27%3E%3Cpath d=%27M14 3H7a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V7z%27/%3E%3Cpath d=%27M14 3v4h4%27/%3E%3C/svg%3E') center/22px no-repeat}"
         ".filebtn{display:inline-flex;align-items:center;min-height:44px;padding:.4rem .9rem;border:1px solid var(--line);border-radius:8px;background:var(--bg);cursor:pointer;font-size:.9rem;position:relative;overflow:hidden}"
         ".filebtn input{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer}"
         "form.add{display:flex;gap:.6rem;flex-wrap:wrap;align-items:center;background:var(--card);border:1px dashed var(--line);border-radius:8px;padding:.7rem .9rem;margin:1rem 0}"
         "form.add input[type=file]{flex:1;min-width:180px;min-height:44px}"
         "form.add input[type=password]{min-height:44px;border:1px solid var(--line);border-radius:8px;padding:.4rem .6rem}"
         "button.btn{min-height:44px;background:var(--accent);color:#fff;border:0;border-radius:8px;font:600 .95rem system-ui,sans-serif;padding:.6rem 1.2rem;cursor:pointer}"
         ".btnrow{display:flex;gap:.6rem;flex-wrap:wrap;margin-top:1rem}"
         "@media(max-width:560px){.btnrow{flex-direction:column}.btnrow a.btn,button.btn{text-align:center}.acts{width:100%;justify-content:flex-end}}"
         "</style></head><body><main>"
         f"<h1>Dir {title}</h1><div>{tags}</div>"
         f"<p class=meta>{n} file{'s' if n != 1 else ''} · {kit.fmt_size(total)} · expires {when}</p>{ro}"
         f"<ul>{lis}</ul>"
         f"<form class=add id=addf method=post enctype=multipart/form-data action=''>"
         f"<label class=filebtn>choose files<input type=file name=f multiple required></label>{wt}"
         f"<button class=btn type=submit>add files</button></form>"
         f"{hint}"
         "<div class=btnrow>"
         "<button class='btn ghost' type=button id=newfile title='create an empty text file in this dir'>new file</button>"
         "<a class=btn href='?zip=1'>download as zip</a>"
         "<a class=btn href='history'>history</a>"
         "<button class=btn type=button id=copy>copy link</button>"
         "<button class='btn danger' type=button data-del='.'>delete dir</button>"
         "</div>"
         f"<a class=back href='{kit.prefix}/'>← throway</a>"
         + pagecsp.SCRIPT
         + "var W=" + json.dumps({"dir": durl, "home": home}) + ";"
         "function tok(){var w=document.getElementById('wt');return w?w.value.trim():''};"
         "document.querySelectorAll('time').forEach(function(t){try{t.textContent=new Date(t.dateTime).toLocaleString()}catch(e){}});"
         # 1.60.1: Token im Header, nie in der URL (Query-Strings landen in Logs)
         "function hdrs(){var h={'Accept':'application/json'};var t=tok();if(t){h['X-Throway-Write']=t}return h};"
         "var af=document.getElementById('addf');"
         "if(af){var fi=af.querySelector('input[type=file]');var fb=af.querySelector('.filebtn');"
         "fi.addEventListener('change',function(){var n=fi.files.length;fb.firstChild.textContent=n?(n+' file'+(n>1?'s':'')+' chosen'):'choose files'});"
         "af.addEventListener('submit',function(e){var t=tok();if(!t){return}"  # offener Dir: natives Formular (PRG)
         "e.preventDefault();fetch('',{method:'POST',body:new FormData(af),headers:hdrs()})"
         ".then(function(r){if(r.ok){location.href=W.dir}else{return r.json().then(function(j){alert((j.error||'failed')+(j.hint?' — '+j.hint:''))})}})"
         ".catch(function(x){alert(''+x)})})};"
         "document.querySelectorAll('[data-del]').forEach(function(b){b.onclick=function(){"
         "var dir=b.dataset.del==='.';if(!confirm('Delete '+(dir?'this dir and all its files?':b.dataset.del+'?')))return;"
         "var u=dir?'':b.dataset.del;"
         "fetch(u,{method:'DELETE',headers:hdrs()})"
         ".then(function(r){if(r.ok){location.href=dir?W.home:W.dir}else{return r.json().then(function(j){alert((j.error||'failed')+(j.hint?' — '+j.hint:''))})}})"
         ".catch(function(e){alert(''+e)})}});"
         "document.querySelectorAll('[data-ren]').forEach(function(b){b.onclick=function(){var n=prompt('New name for '+b.dataset.ren+' ?',b.dataset.ren);if(!n)return;"
         "fetch(b.dataset.ren+'?rename='+encodeURIComponent(n),{method:'POST',headers:hdrs()}).then(function(r){if(r.ok){location.reload()}else{return r.json().then(function(j){alert((j.error||'rename failed')+(j.hint?' — '+j.hint:''))})}}).catch(function(x){alert(''+x)})}});"
         "var nf=document.getElementById('newfile');if(nf){nf.onclick=function(){var n=prompt('File name (e.g. notes.md)','notes.md');if(!n)return;location.href=encodeURIComponent(n)+'?edit=1'}};"
         "var cp=document.getElementById('copy');"
         "if(cp&&navigator.clipboard){cp.onclick=function(){navigator.clipboard.writeText(W.dir).then(function(){cp.textContent='copied ✓'},function(){cp.textContent=W.dir})}}"
         "</script>"
         "</main></body></html>")
    from throway import moderation
    kit.send(200, moderation.with_admin_bar(kit, h), "text/html")


def _not_text_page(kit, fname, back_url):
    """?edit=1 auf einer Binaerdatei: erklaeren statt roh ausliefern."""
    esc = kit.html_escape
    return kit.send(200, (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        f"{kit.meta_mobile}<title>{esc(fname)} — throway</title><style>{kit.base_css}</style>"
        "</head><body><main>"
        f"<h1>{esc(fname)} is not a text file</h1>"
        "<p style='color:var(--muted)'>editable: false — only text/* and application/json can be "
        "edited here; replace it by uploading a new version.</p>"
        "<div style='display:flex;gap:.6rem;flex-wrap:wrap;margin-top:1rem'>"
        f"<a class=btn href='{esc(back_url)}'>← back to dir</a></div>"
        "</main></body></html>"), "text/html")


def form_browser(kit):
    """1.60.0: ein Browser-FORMULAR (Navigation, Accept: text/html) — kein
    fetch (Accept: */* oder application/json), kein Agent. Nur fuer den
    PRG-Redirect nach einem Multipart-Add; API-Clients kriegen JSON wie immer."""
    return (not kit.is_agent()) and ("text/html" in (kit.header("Accept") or ""))


def redirect_dir(kit, key):
    return kit.send(303, b"", "text/html", {"Location": f"{kit.prefix}/{NS}/{key}"})


def editor_page(kit, *, title, content, put_url, patch_url, back_url, raw_url,
                history_url=None, protected=False, etag=None, markdown=False,
                create=False):
    """1.65.0 — der Editor: sticky Toolbar (mobile oben, nicht unter der
    Tastatur), Zeilennummern, Statuszeile (L/C, Worte, Bytes, Zustand),
    Draft-Autosave (localStorage), Tab = 2 Leerzeichen, Markdown-Preview
    via POST /render (nur bei .md), Konflikt-Pane bei 412 (theirs/mine),
    Format-Buttons (Desktop), Fullscreen, Schriftgroesse. If-Match auf
    jedem Save; create=True: leere Datei, PUT legt an (201)."""
    esc = kit.html_escape
    text = content.decode("utf-8", errors="replace") if isinstance(content, (bytes, bytearray)) else content
    is_md = markdown or title.lower().endswith((".md", ".markdown"))
    render_url = kit.prefix + "/render"
    view_href = esc(raw_url) if is_md else f"{esc(raw_url)}?download=1"
    links = f"<a class='btn ghost' href='{view_href}'>view</a>"
    if history_url:
        links += f"<a class='btn ghost' href='{esc(history_url)}'>history</a>"
    sv_btn = ("<button class='btn ghost' id=saveview type=button title='save and open rendered markdown'>Save &amp; view</button>"
              if is_md else "")
    pv_btn = "<button class='btn ghost' id=pv type=button title='rendered markdown (same renderer as the .md page)'>preview</button>" if is_md else ""
    wt = ("<input id=wt type=password placeholder='write token' autocomplete=off>"
          if protected else "")
    nbytes = len(content) if isinstance(content, (bytes, bytearray)) else len(text.encode())
    h = ("<!doctype html><html lang=en><head><meta charset=utf-8>"
         f"{kit.meta_mobile}"
         f"<title>edit {esc(title)} — throway</title>"
         f"<style>{kit.base_css}"
         "html,body{height:100%}"
         "body.editor main{max-width:1100px;height:100dvh;display:flex;flex-direction:column;padding:1rem 1.5rem 1.2rem;box-sizing:border-box}"
         ".edhead h1{margin:0 0 .45rem;font-size:1.15rem}"
         ".edhead .fname{font-family:ui-monospace,monospace}"
         ".edsub{color:var(--muted);font-size:.8rem;font-weight:400;margin-left:.4rem}"
         ".edtools{position:sticky;top:0;z-index:5;display:flex;gap:.35rem;flex-wrap:wrap;align-items:center;background:var(--bg);padding:.35rem 0;border-bottom:1px solid var(--line)}"
         "button.btn{min-height:44px;background:var(--accent);color:#fff;border:0;border-radius:8px;font:600 .95rem system-ui,sans-serif;padding:.55rem 1.1rem;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center}"
         "a.btn{min-height:44px;display:inline-flex;align-items:center}"
         ".btn.ghost{background:var(--card);color:var(--ink);border:1px solid var(--line)}"
         ".btn.ghost:hover{border-color:var(--accent);color:var(--accent)}"
         "button.fmt{min-height:40px;min-width:40px;background:var(--card);border:1px solid var(--line);border-radius:8px;cursor:pointer;font:600 .9rem system-ui,sans-serif;color:var(--ink)}"
         ".sep{width:1px;height:26px;background:var(--line);margin:0 .25rem}"
         "#status{min-height:1.4rem;font-size:.82rem;color:var(--muted);margin:.35rem 0;display:flex;gap:.6rem;flex-wrap:wrap;align-items:center}"
         "#status.err{color:var(--danger)}#status.ok{color:#16a34a}"
         "#status a{color:var(--accent);cursor:pointer}"
         "#wt{margin:.2rem 0;min-height:44px;border:1px solid var(--line);border-radius:8px;padding:.4rem .6rem;background:var(--card);color:var(--ink)}"
         ".edbody{flex:1;min-height:0;display:flex;gap:0}"
         ".gutter{flex:none;width:2.7rem;overflow:hidden;text-align:right;padding:.7rem .4rem .7rem 0;font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted);background:var(--card);border:1px solid var(--line);border-right:0;border-radius:8px 0 0 8px;user-select:none;white-space:pre}"
         "textarea#t{flex:1;min-width:0;height:100%;resize:none;font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;padding:.7rem;border:1px solid var(--line);border-radius:0 8px 8px 0;background:var(--card);color:var(--ink);box-sizing:border-box;tab-size:2}"
         ".preview{flex:1;min-width:0;height:100%;overflow:auto;padding:.7rem 1.1rem;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink);font-size:.95rem;line-height:1.55}"
         ".preview pre{background:var(--card2);padding:.6rem;border-radius:6px;overflow:auto;font-size:.85rem}"
         ".preview code{font-family:ui-monospace,monospace;font-size:.88em}"
         ".preview table{border-collapse:collapse}.preview td,.preview th{border:1px solid var(--line);padding:.2rem .5rem}"
         ".preview img{max-width:100%}"
         "#conflict{background:var(--card2);border:1px solid var(--danger);border-radius:8px;padding:.6rem .8rem;margin-bottom:.4rem;font-size:.85rem}"
         "#conflict textarea{width:100%;min-height:120px;font:12px/1.4 ui-monospace,monospace;margin:.4rem 0;background:var(--bg);color:var(--ink);border:1px solid var(--line);border-radius:6px}"
         "@media(max-width:560px){.fmtdesk,.fsbtn{display:none}.edtools{gap:.25rem}.edtools .btn{padding:.45rem .65rem;font-size:.85rem}body.editor main{padding:.7rem .7rem .9rem}.gutter{display:none}textarea#t{border-radius:8px}}"
         "</style></head><body class=editor><main>"
         f"<div class=edhead><h1>{'new' if create else 'edit'} <span class=fname>{esc(title)}</span>"
         f"<span class=edsub>{kit.fmt_size(nbytes)}</span></h1></div>"
         "<div class=edtools>"
         "<button class=btn id=save type=button title='replaces the whole content (Ctrl/⌘+S)'>Save</button>"
         f"{sv_btn}"
         "<button class='btn ghost' id=append type=button title='adds the textarea content at the end'>Append</button>"
         "<span class=sep></span>"
         "<span class=fmtdesk>"
         "<button class=fmt type=button data-wrap='**' title='bold'><b>B</b></button>"
         "<button class=fmt type=button data-wrap='_' title='italic'><i>I</i></button>"
         "<button class=fmt type=button data-line='- ' title='list'>&#8226; list</button>"
         "<button class=fmt type=button data-wrap='`' title='code'>&lt;/&gt;</button>"
         "<button class=fmt type=button data-link title='link'>link</button>"
         "</span><span class='sep fmtdesk'></span>"
         f"{pv_btn}{links}<a class='btn ghost' id=back href='{esc(back_url)}'>&#8592; back</a>"
         "<button class='btn ghost fsbtn' id=fs type=button title='fullscreen'>&#9974;</button>"
         "<button class='btn ghost fsbtn' id=fontminus type=button title='smaller text'>A&#8722;</button>"
         "<button class='btn ghost fsbtn' id=fontplus type=button title='larger text'>A+</button>"
         "</div>"
         "<div id=status></div>"
         f"{wt}"
         "<div id=conflict hidden><b>Current version on the server (read-only)</b> — compare, then decide:"
         "<textarea id=theirs readonly spellcheck=false></textarea>"
         "<button class=btn id=overwrite type=button>Overwrite anyway</button> "
         "<button class='btn ghost' id=reload type=button>Reload (discard my edits)</button></div>"
         "<div class=edbody><div class=gutter id=gutter aria-hidden=true></div>"
         f"<textarea id=t spellcheck=false>{esc(text)}</textarea>"
         "<div class=preview id=pvpane hidden></div></div>"
         "</main>"
         + pagecsp.SCRIPT
         + "var U=" + json.dumps({"put": put_url, "patch": patch_url, "back": back_url, "etag": etag,
                                  "raw": raw_url, "render": render_url, "md": is_md, "create": create}) + ";"
         "var t=document.getElementById('t'),s=document.getElementById('status'),g=document.getElementById('gutter');"
         "var orig=t.value,DKEY='throway-draft:'+location.pathname,fs=14,lastN=0;"
         "function where(){var p=t.selectionStart,v=t.value.slice(0,p),ln=v.split('\\n').length;return 'L'+ln+' C'+(p-v.lastIndexOf('\\n'))};"
         "function words(){return (t.value.trim().match(/\\S+/g)||[]).length};"
         "function bytes(){return new Blob([t.value]).size};"
         "function state(txt,cls){s.className=cls||'';s.innerHTML='';"
         "if(txt){s.appendChild(document.createTextNode(txt))};"
         "var m=document.createElement('span');m.textContent=where()+' \\u00b7 '+words()+' words \\u00b7 '+bytes()+' B';m.style.marginLeft='auto';s.appendChild(m);"
         "if(t.value!==orig){var d=document.createElement('a');d.textContent='discard';d.title='drop my edits, reload the saved version';d.onclick=function(){try{localStorage.removeItem(DKEY)}catch(e){};orig=t.value;location.reload()};s.appendChild(d)}};"
         "var restored=false;function update(){if(t.value===orig){state('')}else{state(restored?'draft restored \\u2014 Save to keep it, or discard':'unsaved changes',restored?'err':'')}};"
         "function gutter(){var n=t.value.split('\\n').length;if(n!==lastN){var o=[];for(var i=1;i<=n;i++)o.push(i);g.textContent=o.join('\\n');lastN=n}g.scrollTop=t.scrollTop};"
         "function draft(){try{if(t.value===orig){localStorage.removeItem(DKEY)}else{localStorage.setItem(DKEY,t.value)}}catch(e){}};"
         "function insert(txt){var a=t.selectionStart,z=t.selectionEnd;t.setRangeText(txt,a,z,'end');update();draft();gutter()};"
         "t.addEventListener('input',function(){restored=false;update();draft();gutter();schedulePreview()});"
         "t.addEventListener('keyup',update);t.addEventListener('click',update);t.addEventListener('scroll',function(){g.scrollTop=t.scrollTop});"
         "t.addEventListener('keydown',function(e){"
         "if(e.key==='Tab'&&!e.shiftKey){e.preventDefault();insert('  ')}});"
         "document.addEventListener('keydown',function(e){if((e.metaKey||e.ctrlKey)&&(e.key==='s'||e.key==='S')){e.preventDefault();send('PUT',U.put)}});"
         "[].forEach.call(document.querySelectorAll('.fmt'),function(b){b.onclick=function(){"
         "var a=t.selectionStart,z=t.selectionEnd,v=t.value.slice(a,z),w=b.dataset.wrap;"
         "if(b.dataset.line){var lines=(v||'').split('\\n');t.setRangeText(lines.map(function(l){return b.dataset.line+l}).join('\\n'),a,z,'select')}"
         "else if(b.dataset.link!==undefined){t.setRangeText('['+(v||'text')+'](https://)',a,z,'select')}"
         "else if(w){t.setRangeText(w+(v||'text')+w,a,z,'select')};"
         "t.focus();update();draft();gutter()}});"
         # Preview (nur Markdown): POST /render, gedebounced — Rate-Limit schonen
         "var pane=document.getElementById('pvpane'),pvb=document.getElementById('pv'),timer=null;"
         "function render(){fetch(U.render,{method:'POST',body:t.value,headers:{'Content-Type':'text/markdown','Accept':'application/json'}})"
         ".then(function(r){return r.json()}).then(function(j){pane.innerHTML=j.html||''}).catch(function(){pane.textContent='preview unavailable'})};"
         "function schedulePreview(){if(!U.md||pane.hidden)return;clearTimeout(timer);timer=setTimeout(render,1500)};"
         "if(pvb){pvb.onclick=function(){pane.hidden=!pane.hidden;g.hidden=!pane.hidden;t.style.borderRadius=pane.hidden?'0 8px 8px 0':'8px';if(!pane.hidden)render()}};"
         # Draft wiederherstellen
         "try{var d=localStorage.getItem(DKEY);if(d!==null&&d!==orig){t.value=d;restored=true;gutter()}else{localStorage.removeItem(DKEY)}}catch(e){};"
         # Konflikt
         "var conf=document.getElementById('conflict'),theirs=document.getElementById('theirs');"
         "function showConflict(){fetch(U.raw+'?download=1',{headers:{'Accept':'text/plain'},cache:'no-store'})"
         ".then(function(r){return r.text()}).then(function(x){theirs.value=x;conf.hidden=false;conf.scrollIntoView({block:'nearest'})}).catch(function(){});"
         "state('changed on the server since you opened the editor \\u2014 compare above, then overwrite or reload','err')};"
         "document.getElementById('overwrite').onclick=function(){conf.hidden=true;send('PUT',U.put)};"
         "document.getElementById('reload').onclick=function(){try{localStorage.removeItem(DKEY)}catch(e){};orig=t.value;location.reload()};"
         # Save / Append
         "function hdrs(){var h={'Content-Type':'text/plain; charset=utf-8','Accept':'application/json'};"
         "if(U.etag){h['If-Match']=U.etag};"
         "var w=document.getElementById('wt');if(w&&w.value.trim()){h['X-Throway-Write']=w.value.trim()}return h};"
         "function send(m,u,nextUrl){s.className='';state('saving\\u2026');"
         "fetch(u,{method:m,body:t.value,headers:hdrs()})"
         ".then(function(r){return r.json().catch(function(){return {}}).then(function(j){return [r.ok,j,r]})})"
         ".then(function(x){var ok=x[0],j=x[1],r=x[2];"
         "if(r.status===412){U.etag=j.current_etag||U.etag;showConflict();return};"
         "if(ok){var e=r.headers.get('ETag');if(e){U.etag=e}orig=t.value;conf.hidden=true;draft();if(nextUrl){location.href=nextUrl;return}state('saved \\u2713 '+(r.status===201?'(created) ':'')+new Date().toLocaleTimeString(),'ok');return};"
         "state((j.error||'failed')+(j.hint?' \\u2014 '+j.hint:''),'err')})"
         ".catch(function(e){state(''+e,'err')})};"
         "document.getElementById('save').onclick=function(){send('PUT',U.put)};"
         "var sv=document.getElementById('saveview');if(sv){sv.onclick=function(){send('PUT',U.put,U.raw)}};"
         "document.getElementById('append').onclick=function(){send('PATCH',U.patch)};"
         # Fullscreen + Schriftgroesse
         "document.getElementById('fs').onclick=function(){if(document.fullscreenElement){document.exitFullscreen()}else{document.documentElement.requestFullscreen&&document.documentElement.requestFullscreen()}};"
         "function setfont(d){fs=Math.max(12,Math.min(22,fs+d));t.style.fontSize=fs+'px';g.style.fontSize=fs+'px'};"
         "document.getElementById('fontminus').onclick=function(){setfont(-1)};document.getElementById('fontplus').onclick=function(){setfont(1)};"
         # Guards
         "if(U.create){t.value='';};"
         "update();gutter();"
         "</script></body></html>")
    return kit.send(200, h, "text/html")


# --- dispatch: edit / delete -------------------------------------------------

def _new_file_type(sent, fname, data):
    """Type of a file created by PUT. What clients send when nobody chose a
    type (curl --data-binary / -T) says nothing about the content: use the
    name, then the bytes (1.87.11)."""
    sent = (sent or "").partition(";")[0].strip().lower()
    if sent not in ("", "application/octet-stream", "application/x-www-form-urlencoded"):
        return sent
    guessed = mimetypes.guess_type(fname)[0]
    if guessed:
        return guessed
    try:
        return "application/octet-stream" if "\0" in data.decode("utf-8") else "text/plain"
    except UnicodeDecodeError:
        return "application/octet-stream"


@_locked
def edit(kit, key, parts, append):
    if _write_guard(kit, key):
        return
    """PUT/PATCH /d/<key>/<file> — replace or append text in a dir."""
    if len(parts) < 2 or not parts[1]:
        return kit.err(400, "file required")
    fname = os.path.basename(unquote(parts[1]))
    dirpath = _path(key)
    m = _meta(key)
    now = time.time()
    if not m or m.get("type") != "dir":
        return kit.err(404, "not found")
    if kit.meta_expired(m, now):
        _storage.remove_tree(dirpath, ROOT)
        return kit.gone("expired")
    fpath = os.path.join(dirpath, fname)
    if fname.endswith(".meta") or fname.endswith(".history") or fname.endswith(".thumb") or fname.endswith(".thumbtmp"):
        return kit.err(404, "not found")
    # 1.64.0: unbekannte Query-Flags fail-laut (vorher still ignoriert)
    bad = set(kit.query_keys()) - {"write", "token", "mode", "_"}
    if bad:
        return kit.err(400, "unknown flag(s): " + ", ".join(sorted(bad)),
                       hint="PUT/PATCH know mode=append|prepend (PATCH) and write=/token= — see /help/edit")
    exists = os.path.isfile(fpath)
    ctype = m.get("files", {}).get(fname) or ""
    if exists and not kit.is_editable(ctype) and not kit.header("If-None-Match"):
        return kit.err(400, "only text files can be edited")
    data = kit.read_body()
    if data is None:
        return kit.err(411, "length required")
    if not kit.if_none_match_ok(fpath):          # 1.81.0: If-None-Match: * -> nur anlegen
        return
    if exists and not kit.is_editable(ctype):
        return kit.err(400, "only text files can be edited")
    mode = "append" if append else "put"
    if append:
        mode = (kit.query_param("mode") or "append")
        if mode not in ("append", "prepend"):
            return kit.err(400, f"invalid mode: {mode!r} — use append (default) or prepend",
                           hint="PATCH /d/<key>/<file>?mode=prepend puts the text at the top; default is append")
    old_size = os.path.getsize(fpath) if exists else 0
    if not exists:
        # 1.64.0 CREATE-ON-PUT: eine fehlende Dir-Datei wird angelegt (201)
        # statt 404 — Agents schreiben ein File mit EINEM Call in den Dir.
        # PATCH (append) braucht ein existierendes Ziel -> 404 (RFC 9110).
        if append:
            return kit.err(404, "not found", hint="PATCH appends to an existing file — create it with PUT first")
        if kit.header("If-Match"):
            return kit.err(412, "precondition failed: If-Match on a file that does not exist",
                           hint="create without If-Match (or with If-None-Match: *)")
        if _size(dirpath) + len(data) > kit.pool_size:
            return kit.err(413, "dir too large (pool max 100MB)")
        ctype = _new_file_type(kit.content_type, fname, data)
    if (old_size if mode == "append" else 0) + len(data) > kit.max_file:
        return kit.err(413, f"too large (max 5MB): {fname}")
    if exists and not kit.if_match_ok(fpath):     # 1.62.0: If-Match -> 412 statt stillem Ueberschreiben
        return
    eff_ctype = (mimetypes.guess_type(fname)[0]
                 or (m.get("files", {}).get(fname) if exists else ctype))
    if exists and mode in ("append", "prepend"):
        with open(fpath, "rb") as f:
            _cur = f.read()
        _new = (data + _cur) if mode == "prepend" else (_cur + data)
    else:
        _new = data
    reason = guard.check_html_abuse(_new, eff_ctype, authenticated=kit.is_authenticated())
    if reason:
        return kit.err(403, f"{fname}: {reason}",
                       hint="sign in with a free account (/help/account) or upload as plain text")
    _storage.atomic_bytes(fpath, _new)
    if mode == "prepend":
        data = _new
    if not exists:
        m.setdefault("files", {})[fname] = ctype
    guard.mark_renderable(m, kit.is_authenticated())   # 1.71.0: write implies
    _touch(m, now)
    kit.atomic_json(_meta_path(key), m)
    entry = {"ts": now, "file": fname, "action": mode}
    if mode == "append":
        entry["added_bytes"] = len(data)
    elif mode == "prepend":
        entry["added_bytes"] = len(data) - old_size
    else:
        entry["old_bytes"] = old_size
        entry["new_bytes"] = len(data)
    if not exists:
        entry["action"], entry["added_bytes"] = "add", len(data)
        entry["via"] = "put"
    _append_history(kit, key, entry)
    kit.evict_pool()
    return response(kit, key, dirpath, m, etag=kit.etag_bytes(_new),
                    status=200 if exists else 201,
                    location=f"{kit.public_base}/{NS}/{key}/{quote(fname)}" if not exists else None)


@_locked
def rename(kit, key, old, new):
    """1.64.0: POST /d/<key>/<old>?rename=<new> — Datei im Dir umbenennen
    (Meta-Key, Disk, History). Kollision -> 400, kein stilles Ueberschreiben."""
    if _write_guard(kit, key):
        return
    dirpath = _path(key)
    m = _meta(key)
    now = time.time()
    if not m or m.get("type") != "dir":
        return kit.err(404, "not found")
    if kit.meta_expired(m, now):
        _storage.remove_tree(dirpath, ROOT)
        return kit.gone("expired")
    fname = os.path.basename(unquote(old))
    src = os.path.join(dirpath, fname)
    if fname.endswith(".meta") or fname.endswith(".history") or not os.path.isfile(src):
        return kit.err(404, "not found")
    wanted = unquote(new or "").strip()[:128]
    new_name = kit.safe_name(wanted) or ""
    if not new_name or new_name != wanted:
        return kit.err(400, "invalid new name", hint="1-128 chars, no path, unchanged by the name guard; .meta/.history/.thumb are reserved suffixes")
    if new_name != fname and os.path.exists(os.path.join(dirpath, new_name)):
        return kit.err(400, f"a file named {new_name} already exists", hint="delete or rename the other file first")
    if not kit.if_match_ok(src):
        return
    os.replace(src, os.path.join(dirpath, new_name))
    files = m.setdefault("files", {})
    ct = files.pop(fname, None) or mimetypes.guess_type(new_name)[0] or "application/octet-stream"
    files[new_name] = ct
    _touch(m, now)
    kit.atomic_json(_meta_path(key), m)
    _append_history(kit, key, {"ts": now, "action": "rename", "file": new_name, "from": fname})
    return response(kit, key, dirpath, m)


@_locked
def delete(kit, key, parts):
    if _write_guard(kit, key):
        return
    """DELETE /d/<key> or /d/<key>/<file>. Whole-dir delete on a
    retained dir (incl. show-dirs) needs the retain token — file
    deletes stay open."""
    dm = _meta(key)
    if dm and dm.get("retain") and not retain.valid(kit.retain_token()) \
            and not (len(parts) >= 2 and parts[1]):
        return kit.send(401, json.dumps(
            {"code": "write_denied", "error": "whole-dir delete on a retained dir needs the retain "
                      "token (file-level deletes stay open)"}), "application/json")
    dirpath = _path(key)
    m = _meta(key)
    if not m or m.get("type") != "dir":
        return kit.err(404, "not found")
    now = time.time()
    if len(parts) >= 2 and parts[1]:
        fname = os.path.basename(unquote(parts[1]))
        fpath = os.path.join(dirpath, fname)
        if fname.endswith(".meta") or fname.endswith(".history") or fname.endswith(".thumb") or fname.endswith(".thumbtmp") or not os.path.isfile(fpath):
            return kit.err(404, "not found")
        if not kit.if_match_ok(fpath):           # 1.81.0: veraltet -> 412, Datei bleibt
            return
        os.remove(fpath)
        m["files"].pop(fname, None)
        _touch(m, now)
        kit.atomic_json(_meta_path(key), m)
        _append_history(kit, key, {"ts": now, "action": "delete", "file": fname})
        return kit.send(200, "deleted\n")
    if not kit.container_if_match_ok():
        return
    _storage.remove_tree(dirpath, ROOT)
    return kit.send(200, "deleted\n")


# --- flip routes (dispatched from store.py) ----------------------------------

@_locked
def show_flip(kit, key):
    """POST /d/<key>?show=1 (token) — flip a dir to a show-dir:
    retained (indefinite) AND publicly writable. Idempotent.
    (1.49.0: now under the mutation lock — the 1.45.2 race fix,
    nachgeruestet for this route.)"""
    m = _meta(key)
    if not m:
        return kit.err(404, "not found")
    if not (m.get("retain") and m.get("open")):
        kit.mark_retained(m)
        m["open"] = True
        kit.atomic_json(_meta_path(key), m)
    return response(kit, key, _path(key), _meta(key))


@_locked
def retain_flip(kit, key):
    """POST /d/<key>?retain=1 (token) — flip a dir to indefinite."""
    if not _retain(kit, key):
        return kit.err(404, "not found")
    return kit.send(200, json.dumps({
        "id": key, "url": f"{kit.public_base}/{NS}/{key}", "dir": True,
        "retention": "indefinite", "expires_at": None,
        "persistence": kit.persistence_block("dir", None)}), "application/json")


@_locked
def render_flip(kit, key):
    """POST /d/<key>?render=1 (token or session) — flip a dir to renderable
    (1.71.0). Idempotent; the dispatcher already checked identity (401)."""
    m = _meta(key)
    if not m or m.get("type") != "dir":
        return kit.err(404, "not found")
    if not m.get("renderable"):
        guard.mark_renderable(m, True)
        kit.atomic_json(_meta_path(key), m)
    return response(kit, key, _path(key), m)


# --- history -----------------------------------------------------------------

def _history_view(kit, key, dirpath, meta):
    """GET /d/<key>/history — JSON for agents, HTML for browsers."""
    h = _history(key)
    # newest first
    h = list(reversed(h))
    if kit.wants_agent_repr():
        return kit.send(200, json.dumps({"dir": key, "history": h, "total": len(h)}), "application/json")
    rows = "".join(
        f'<li><span class=ts>{time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(e.get("ts", 0)))}</span> '
        f'<span class=act>{kit.html_escape(e.get("action", ""))}</span> '
        f'<span class=file>{kit.html_escape(e.get("file", ""))}</span>'
        + _history_detail_html(e)
        + '</li>'
        for e in h)
    title = meta.get("name") or key
    hurl = f"{kit.public_base}/{NS}/{key}/history"
    ahint = kit.agent_hint(
        f"curl -A curl {hurl}        # this history as JSON",
    )
    htm = ("<!doctype html><html lang=en><head><meta charset=utf-8>"
           f"{kit.meta_mobile}"
           f"<title>throway dir history — {title}</title>"
           f"<style>{kit.base_css}"
           "li{flex-wrap:wrap}"
           "li .ts{color:var(--muted);font-size:.8rem;margin-right:.6rem}"
           "li .act{font-weight:600;color:var(--accent);margin-right:.6rem}"
           "li .file{font-family:ui-monospace,monospace;overflow-wrap:anywhere}"
           "li .det{color:var(--muted);font-size:.8rem;width:100%}"
           "</style></head><body><main>"
           f"<h1>History — {title}</h1>"
           f"{'<p style=color:var(--muted);font-size:.85rem>No edits yet.</p>' if not h else ''}"
           f"<ul>{rows}</ul>"
           f"{ahint}"
           f"<a class=back href='{kit.prefix}/{NS}/{key}'>← dir</a>"
           "</main></body></html>")
    kit.send(200, htm, "text/html")


def _history_detail_html(e):
    """Small detail fragment for a history entry in HTML."""
    a = e.get("action")
    if a in ("add",):
        return f'<div class=det>added {e.get("added_bytes", "?")} bytes</div>'
    if a == "append":
        return f'<div class=det>appended {e.get("added_bytes", "?")} bytes</div>'
    if a == "put":
        return f'<div class=det>{e.get("old_bytes", "?")} → {e.get("new_bytes", "?")} bytes</div>'
    if a == "delete":
        return '<div class=det>file removed</div>'
    return ""


@_locked
def admin_unlist(key):
    """Admin takedown: set listed=False on a dir manifest atomically."""
    m = _meta(key)
    if not m or m.get("type") != "dir":
        return False
    m["listed"] = False
    _storage.atomic_json(_meta_path(key), m)
    return True


@_locked
def admin_delete(key):
    """Admin takedown: permanently remove a dir from disk."""
    p = _path(key)
    if not os.path.isdir(p):
        return False
    _storage.remove_tree(p, ROOT)
    return True


# --- the /d listing (listed dirs only) ----------------------------------------

def public_entries(kit, now=None, include_hidden=False):
    """All live listed dirs as raw entry dicts (single source of truth for
    both GET /d and the unified public search in throway/browse.py)."""
    from throway import moderation
    nd = os.path.join(ROOT, NS)
    now = time.time() if now is None else now
    out = []
    if not os.path.isdir(nd):
        return out
    for key in os.listdir(nd):
        p = os.path.join(nd, key)
        if not os.path.isdir(p):
            continue
        m = _meta(key)
        if not m or not m.get("listed"):
            continue
        if kit.meta_expired(m, now):
            continue
        if not include_hidden and moderation.is_hidden(kit.root, "dir", key):
            continue
        created = m.get("created", 0)
        updated = m.get("updated", created)
        tags = list(m.get("tags") or [])
        name = m.get("name") or key
        files = sorted(f for f in _storage.names(p) if os.path.isfile(os.path.join(p, f))
                       and not f.endswith(".meta") and not f.endswith(".history")
                       and not f.endswith(".thumb") and not f.endswith(".thumbtmp"))
        out.append({
            "id": key,
            "name": name,
            "url": f"{kit.public_base}/{NS}/{key}",
            "tags": tags,
            "files": len(files),
            "file_names": files,
            "size": _size(p),
            "created": created,
            "updated": updated,
            "expires": None if m.get("retain") else m.get("expires", 0),
            "max_age": m.get("max_age"),
        })
    return out


def listing_browse(kit):
    """GET /d — list dirs created with &listed=1 (agents JSON, browsers HTML)."""
    q = kit.query
    qp = {}
    for kv in q.split("&"):
        if not kv:
            continue
        k, _, v = kv.partition("=")
        qp.setdefault(k, []).append(v)

    def _ts(k):
        try:
            return float((qp.get(k) or [""])[0])
        except Exception:
            return None

    created_after = _ts("created_after"); created_before = _ts("created_before")
    updated_after = _ts("updated_after"); updated_before = _ts("updated_before")
    want_tags = kit.parse_tags([unquote_plus(t) for t in qp.get("tag", [])])
    q_raw = (unquote_plus((qp.get("q") or [""])[0]) or "").strip()
    terms = [tok for tok in q_raw.lower().split() if tok]
    sort = (unquote_plus((qp.get("sort") or ["created"])[0]) or "created").strip().lower()
    if sort not in ("created", "updated", "name"):
        sort = "created"
    order = (unquote_plus((qp.get("order") or ["desc"])[0]) or "desc").strip().lower()
    if order not in ("asc", "desc"):
        order = "desc"

    entries = []
    for d in public_entries(kit):
        created = d["created"]; updated = d["updated"]
        tags = d["tags"]; name = d["name"]
        if created_after is not None and created <= created_after:
            continue
        if created_before is not None and created >= created_before:
            continue
        if updated_after is not None and updated <= updated_after:
            continue
        if updated_before is not None and updated >= updated_before:
            continue
        if want_tags and not all(t in tags for t in want_tags):
            continue
        if terms:
            name_l = name.lower(); id_l = d["id"].lower()
            tags_l = [t.lower() for t in tags]
            fnames_l = [fn.lower() for fn in d["file_names"]]
            ok = True
            for tok in terms:
                needle = tok[1:] if tok.startswith("#") and len(tok) > 1 else tok
                if not (needle in name_l or needle in id_l
                        or any(needle in t for t in tags_l)
                        or any(needle in fn for fn in fnames_l)):
                    ok = False
                    break
            if not ok:
                continue
        entries.append({
            "name": name,
            "url": d["url"],
            "tags": tags,
            "files": d["files"],
            "size": d["size"],
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(created)),
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(updated)),
            "expires_at": (None if d["expires"] is None
                           else time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(d["expires"]))),
            "max_age": d["max_age"],
            "_c": created, "_u": updated,
        })

    def _key(e):
        if sort == "name":
            return e["name"].lower()
        if sort == "updated":
            return e["_u"]
        return e["_c"]

    entries.sort(key=_key, reverse=(order != "asc"))
    for e in entries:
        e.pop("_c", None); e.pop("_u", None)
    if kit.wants_agent_repr():
        return kit.send(200, json.dumps({"dirs": entries, "total": len(entries)}), "application/json")

    esc = kit.html_escape

    def _durl(q_val=q_raw, tags_val=want_tags, sort_val=sort, order_val=order):
        parts = []
        if q_val:
            parts.append("q=" + quote_plus(q_val))
        for t in tags_val:
            parts.append("tag=" + quote(t, safe=""))
        if sort_val and sort_val != "created":
            parts.append("sort=" + quote(sort_val, safe=""))
        if order_val and order_val != "desc":
            parts.append("order=" + quote(order_val, safe=""))
        return f"{kit.prefix}/{NS}" + ("?" + "&amp;".join(parts) if parts else "")

    active_tags = ""
    if want_tags:
        pills = []
        for t in want_tags:
            rest = [x for x in want_tags if x != t]
            pills.append(f"<a class='tagpill on' href='{_durl(tags_val=rest)}'>#{esc(t)} ×</a>")
        active_tags = f"<div class='tagbar'><span class='lbl'>Tags:</span> {' '.join(pills)}</div>"

    hidden_tags = "".join(f"<input type='hidden' name='tag' value='{esc(t)}'>" for t in want_tags)
    sort_html = "".join(
        f"<option value='{v}'{' selected' if sort == v else ''}>{lbl}</option>"
        for v, lbl in (("created", "created"), ("updated", "updated"), ("name", "name"))
    )
    order_html = (
        f"<option value='desc'{' selected' if order == 'desc' else ''}>desc</option>"
        f"<option value='asc'{' selected' if order == 'asc' else ''}>asc</option>"
    )
    clear_link = (f"<a class='clear' href='{kit.prefix}/{NS}'>clear</a>"
                  if (q_raw or want_tags or sort != "created" or order != "desc") else "")

    card_rows = []
    for e in entries:
        tlinks = []
        for t in e["tags"]:
            nt = list(want_tags) if t in want_tags else list(want_tags) + [t]
            tlinks.append(f"<a class='taglink' href='{_durl(tags_val=nt)}'>#{esc(t)}</a>")
        tags_html = f"<span class=tags>{' '.join(tlinks)}</span>" if tlinks else ""
        card_rows.append(
            f'<li><a href="{esc(e["url"])}">{esc(e["name"])}</a> '
            f'<span class=meta>{e["files"]} files · {kit.fmt_size(e["size"])} · updated {e["updated_at"]}</span>'
            f'{tags_html}</li>'
        )
    cards = "".join(card_rows)
    ahint = kit.agent_hint(
        f"curl -A curl {kit.public_base}/d                         # JSON: all listed dirs (?q=, ?tag=, ?sort=created|updated|name)",
        f"curl -A curl {kit.public_base}/browse                    # JSON: unified search across files, bundles, dirs & galleries",
        f"curl -A curl {kit.public_base}/d/<key>                # one dir as JSON listing",
        f"curl -X POST '{kit.public_base}/?dir=1&name=<name>&listed=1'  # create a dir",
        f"curl {kit.public_base}/api                            # full machine-readable API",
    )
    empty_msg = (
        f"<p style='color:var(--muted);font-size:.85rem'>No matching public dirs. "
        f"<a href='{kit.prefix}/{NS}'>Show all</a></p>"
        if (not entries and (q_raw or want_tags))
        else ("<p style='color:var(--muted);font-size:.85rem'>No listed dirs yet.</p>" if not entries else "")
    )
    h = ("<!doctype html><html lang=en><head><meta charset=utf-8>"
         f"{kit.meta_mobile}"
         f"<title>throway — public dirs</title>"
         f"<style>{kit.base_css}"
         "li{flex-wrap:wrap}"
         "form.sbar{display:flex;flex-wrap:wrap;gap:.45rem;align-items:center;margin:.3rem 0 .75rem}"
         "form.sbar input[type=search]{flex:1 1 220px;padding:.5rem .8rem;border:1px solid var(--line);"
         "border-radius:999px;font-size:.95rem;background:var(--bg);color:var(--ink)}"
         "form.sbar select{padding:.42rem .5rem;border:1px solid var(--line);border-radius:8px;"
         "background:var(--bg);color:var(--ink);font-size:.85rem}"
         "form.sbar button{padding:.48rem .95rem;border:0;border-radius:999px;background:var(--accent);"
         "color:#fff;font-weight:600;font-size:.88rem;cursor:pointer}"
         "form.sbar a.clear{font-size:.85rem;color:var(--muted);text-decoration:none;padding:.2rem .4rem}"
         ".tagbar{display:flex;flex-wrap:wrap;gap:.35rem;align-items:center;margin:0 0 .7rem;font-size:.8rem}"
         ".tagbar .lbl{color:var(--muted)}"
         ".tagpill{text-decoration:none;border:1px solid var(--line);border-radius:999px;padding:.1rem .55rem;color:var(--ink);font-size:.78rem}"
         ".tagpill.on{background:var(--accent);border-color:var(--accent);color:#fff}"
         "li .tags{display:flex;flex-wrap:wrap;gap:.35rem;width:100%;font-size:.76rem}"
         "li .taglink{text-decoration:none;color:var(--accent)}"
         "h1 small{color:var(--muted);font-weight:normal}"
         "</style></head><body><main>"
         f"<h1>Dirs <small>{len(entries)}</small></h1>"
         f"<p class='sub' style='margin-top:-.35rem;margin-bottom:.7rem'>"
         f"<a href='{kit.prefix}/browse'>Search all public (files, dirs, bundles &amp; galleries) →</a></p>"
         f"<form class='sbar' method='get' action='{kit.prefix}/{NS}'>"
         f"{hidden_tags}"
         f"<input type='search' name='q' value='{esc(q_raw)}' placeholder='Search public dirs…' autocomplete='off'>"
         f"<select name='sort' aria-label='Sort by'>{sort_html}</select>"
         f"<select name='order' aria-label='Order'>{order_html}</select>"
         f"<button type='submit'>Search</button>{clear_link}"
         "</form>"
         f"{active_tags}{empty_msg}"
         f"<ul>{cards}</ul>"
         f"{ahint}"
         f"<a class=back href='{kit.prefix}/'>← throway</a>"
         "</main></body></html>")
    from throway import moderation
    kit.send(200, moderation.with_admin_bar(kit, h), "text/html")


# --- engine hooks (pool accounting, sweep) ------------------------------------

def sweep(now):
    """Delete expired dirs (sliding lifetime from manifest, absolute cap)."""
    nd = os.path.join(ROOT, NS)
    for e in _storage.scan_entries(nd):
        try:
            if not e.is_dir():
                continue
        except OSError:
            continue
        m = _peek_meta(e.name)
        if m and m.get("retain"):
            continue    # retained dirs never expire
        expires = (m or {}).get("expires")
        if expires is None:
            try:
                mt = e.stat().st_mtime
            except OSError:
                continue
            expires = mt + DEFAULT_AGE
        if expires < now:
            _storage.remove_tree(e.path, ROOT)


def ns_total():
    """Total bytes across all dirs (ROOT/d/<key>) — pool accounting."""
    total = 0
    nd = os.path.join(ROOT, NS)
    for e in _storage.scan_entries(nd):
        try:
            if e.is_dir():
                total += _size(e.path)
        except OSError:
            pass
    return total


def evict_units():
    """Yield (path, True, mtime) per non-retained dir — the engine's
    _units() delegates here so eviction can target dirs individually
    (retained dirs are never eviction candidates)."""
    nd = os.path.join(ROOT, NS)
    for e in _storage.scan_entries(nd):
        try:
            if not e.is_dir():
                continue
        except OSError:
            continue
        if (_peek_meta(e.name) or {}).get("retain"):
            continue
        try:
            mt = e.stat().st_mtime
        except OSError:
            continue
        yield e.path, True, mt


def evict_scan():
    """Single-pass scan of ROOT/d for store.evict(): returns
    (their total bytes, [(mtime, path, True, dir_bytes), ...]) for non-retained dirs."""
    total = 0
    cands = []
    nd = os.path.join(ROOT, NS)
    for e in _storage.scan_entries(nd):
        try:
            if not e.is_dir():
                continue
        except OSError:
            continue
        if (_peek_meta(e.name) or {}).get("retain"):
            continue
        try:
            mt = e.stat().st_mtime
        except OSError:
            continue
        sz = _size(e.path)
        total += sz
        cands.append((mt, e.path, True, sz))
    return total, cands


HELP_TOPICS = {
    "dirs": {
        "title": "Dirs",
        "summary": "One dir concept under /d/<key>: id or name, sliding lifetime, history",
        "body": """CREATE a DIR (one unified concept, addressable by id or name):
   POST {PUBLIC_BASE}/?dir=1            -> unnamed dir, opaque id: browsers get
                                        adjective-scene-animal (swift-river-otter),
                                        agents hex-16 — &slug=1 opts in (1.68.0)
   POST {PUBLIC_BASE}/?dir=1&name=<name>[&listed=1][&comments=0|1][&tag=<tag>][&ttl=<h|d>]
        -> named dir (create-or-get); flags apply only on first creation
   Naming: 5-32 chars, [a-z0-9-], must contain a letter, not a reserved word.
   - &listed=1 -> appears in the public listing GET {PUBLIC_BASE}/d
   - &comments=0|1 -> COMMENTS ARE ON BY DEFAULT on private (unlisted) dirs
     (HTML and rendered .md pages auto-load comments.js in browsers). Pass
     &comments=0 at create (also on ?create=1 or ?share=) when you deliberately
     want comments OFF. Public (&listed=1) dirs default OFF — pass &comments=1
     to allow comments under stricter public limits (/help/comments).
   - &tag=<t>  -> up to 5 discoverability tags (lowercase [a-z0-9-])
   - &ttl=<h|d> -> SLIDING lifetime; default 7 days; anonymous capped at
     7d, registered sessions up to 14d (see /help/account).
WRITE PROTECTION (optional): create with &write=1 — the response
contains write_token exactly once. Afterwards writes (POST /d/<key>,
PUT/PATCH/DELETE on its files, DELETE the dir, POST /?share=<name>)
require the token via the X-Throway-Write header or ?write=<token>
(401 without it); reads, listing, history and zip stay open.
   EDIT/CREATE (since 1.64.0): PUT /d/<key>/<file> on a MISSING file creates
   it (201 + Location; content type from the header or the name); PATCH
   ?mode=prepend puts text at the top; POST /d/<key>/<file>?rename=<new>
   renames (collision -> 400). Every change is in the history.
   404 TRAP (since 1.57.0): POST /d/<key> on a dir that does not exist
(yet) answers 404 with a hint field naming the create endpoint — the dir
is NOT silently created. Scripts that want create-or-get semantics add
?create=1 to the upload POST: a missing named dir is then created (flags
apply as on first creation) and the files added in one call.
   Raw body (no multipart) on ?create=1: ?name=<filename> names the file
(fallback: the dir name); its content type is taken from the request or
guessed from the filename (1.58.1) — text uploads come out editable.

     Each add/edit/append/delete slides expires_at forward by ttl (capped at
     30 days total from creation). An active dir keeps living; an idle one
     dies ttl after its last activity.
   Reach a dir at {PUBLIC_BASE}/d/<key> (key = id or name):
   POST {PUBLIC_BASE}/d/<key>          -> add files (multipart)
   GET  {PUBLIC_BASE}/d/<key>          -> JSON (agents) / HTML (browsers)
   GET  {PUBLIC_BASE}/d/<key>/<file>   -> fetch one file (.md renders as
                                          HTML for browsers, raw for agents)
   GET  {PUBLIC_BASE}/d/<key>?zip=1    -> whole dir as zip
   PUT  {PUBLIC_BASE}/d/<key>/<file>   -> replace text (bumps updated)
   PATCH {PUBLIC_BASE}/d/<key>/<file>  -> append text (bumps updated)
   DELETE {PUBLIC_BASE}/d/<key>/<file> -> remove one file
   DELETE {PUBLIC_BASE}/d/<key>        -> delete the whole dir
        (open dirs: anyone with the URL can do this — protect with
         &write=1; retained dirs need the retain token)
   GET  {PUBLIC_BASE}/d/<key>/history  -> edit history (JSON for agents,
        HTML for browsers): last {HISTORY_LIMIT} entries, newest first, with
        date, file, action (add|put|append|delete) and byte deltas.
   updated_at = last add/edit/delete (slides expires_at forward).
   LIST dirs: GET {PUBLIC_BASE}/d  -> only dirs created with listed=1.
   Filters: ?q=<substring over name or tag>, ?created_after/before=<ts>,
   ?updated_after/before=<ts>. Sort: ?sort=created|updated|name&order=asc|desc.

FIELDS editable vs writable (do not confuse them):
   editable  -> CONTENT question: is this object's payload PUT/PATCH-able
                text (text/* or application/json)? Per file; the dir/bundle
                container itself is always editable:false.
   writable  -> PERMISSION question: are writes accepted WITHOUT a token?
                true on open dirs (the default!), show-dirs and plain
                files. false when a write token (X-Throway-Write) or the
                retain token gates writes, or the object is immutable
                (bundles). writable:false NEVER means read-only — reads
                are always open.""",
    },
}
