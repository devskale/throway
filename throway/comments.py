"""comments — element-gebundene Kommentare für Dirs & Einzeldateien (1.66.0, 1.79.0).

Ein Review-Dokument auf throway (visualize-Seite, Spec, Report, Markdown) soll
der Mensch im Browser kommentieren können — an einem Block gepinnt — und der
Agent liest die Kommentare strukturell zurück und baut um. Jeder Kommentar
trägt ein `target` (CSS-Selector oder freier Anker), unter dem der Client ihn
als Pin anzeigt.

Policy (seit 1.79.0, vollständig per THROWAWAY_*-Env parametrisierbar):
- **Private Links (`listed: false`, Default):** Kommentieren ist DEFAULT ON
  (`THROWAWAY_PRIVATE_COMMENTS_DEFAULT=1`), inkl. automatischer Einbindung von
  `assets/comments.js` in gerenderte HTML- und Markdown-Seiten. Opt-out via
  `?comments=0` (Create/Flip/URL) oder `<meta name="throway:comments" content="off">`.
- **Öffentliche Links (`listed: true`):** Kommentieren ist DEFAULT OFF
  (`THROWAWAY_PUBLIC_COMMENTS_DEFAULT=0`) — nur auf explizite Erlaubnis
  (`?comments=1` bei Erzeugung oder Flip `POST /d/<key>?comments=1` /
  `POST /<id>?comments=1`) UND mit strengeren, env-parametrisierbaren Limits
  (`THROWAWAY_PUBLIC_COMMENT_MAX_TEXT`, `_MAX_PER_OBJ`, `_COOLDOWN`).

Speicher: die Kommentare leben im Objekt-Manifest (`meta["comments"]` im Dir
bzw. in `<id>.meta` bei Einzeldateien/Bundles) — sie tauchen nicht als Datei
auf und reisen mit Expiry, Retention, Show-Dir und Delete mit.

Interface:
    get(kit, key, query, scope="dir")           GET    /d/<key>/comments | /<id>/comments
    post(kit, key, scope="dir")                 POST   /d/<key>/comments | /<id>/comments
    patch(kit, key, cid, scope="dir")           PATCH  /d/<key>/comments/<id> | /<id>/comments/<cid>
    delete(kit, key, cid, scope="dir")          DELETE /d/<key>/comments/<id> | /<id>/comments/<cid>
    flip(kit, key, val, scope="dir")            POST   /d/<key>?comments=1|0 | /<id>?comments=1|0
    clear_all(root, kind, obj_id)               Admin moderation: clear all comments
    enabled_for(meta)                           bool: comments active on this object?
    limits_for(meta)                            (max_text, max_count, cooldown)
    inject_client(html_bytes, prefix, api_path) idempotent browser <script> injection
    client_snippet(prefix, api_path)            HTML tag snippet for mdrender.py
    counts(meta)                                (total, open)
    config_dict()                               live env-configured limits/defaults for /api
    api_endpoints(base) / HELP_TOPICS           contract surfaces
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time

from throway import dirs as _dirs
from throway import htmlscan
from throway import storage as _storage


def _env_int(name, default):
    try:
        raw = os.environ.get(name)
        return int(raw) if raw not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _env_bool(name, default):
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


# Private / default limits (all env-tunable)
MAX_TEXT = _env_int("THROWAWAY_COMMENT_MAX_TEXT", 2000)
MAX_AUTHOR = _env_int("THROWAWAY_COMMENT_MAX_AUTHOR", 40)
MAX_PER_DIR = _env_int("THROWAWAY_COMMENT_MAX_PER_DIR", 200)
COOLDOWN = _env_int("THROWAWAY_COMMENT_COOLDOWN", 20)
PRIVATE_DEFAULT = _env_bool("THROWAWAY_PRIVATE_COMMENTS_DEFAULT", True)

# Public (listed=1) policy & stricter limits (all env-tunable)
PUBLIC_DEFAULT = _env_bool("THROWAWAY_PUBLIC_COMMENTS_DEFAULT", False)
PUBLIC_MAX_TEXT = _env_int("THROWAWAY_PUBLIC_COMMENT_MAX_TEXT", 500)
PUBLIC_MAX_PER_OBJ = _env_int("THROWAWAY_PUBLIC_COMMENT_MAX_PER_OBJ", 30)
PUBLIC_COOLDOWN = _env_int("THROWAWAY_PUBLIC_COMMENT_COOLDOWN", 60)

STATUSES = ("open", "done")
_RECENT_LOCK = threading.Lock()


def _owner_lock(scope):
    """Comments live inside the dir or file manifest — always acquire the
    manifest owner's namespace lock so concurrent dir/file writes and comment
    mutations serialize cleanly without lost updates."""
    return _storage.lock_for("dirs" if scope == "dir" else "files")


def _sweep_recent_unlocked(now):
    horizon = max(COOLDOWN, PUBLIC_COOLDOWN, 60)
    stale = [k for k, ts in _RECENT.items() if now - ts >= horizon]
    for k in stale:
        _RECENT.pop(k, None)

# Anker-Zeichenvorrat: Buchstaben, Ziffern, - _ : . # [ ] = > ~ * , Leerzeichen.
_TARGET_RE = re.compile(r"^[A-Za-z0-9 #_.:\[\]=>~*(),'\"+%()-]{1,120}$")
_BODY_CLOSE_RE = re.compile(rb"</body\s*>", re.I)

_RECENT = {}   # (ip, scope, key) -> letzter POST-Zeitpunkt — Cooldown, prozesslokal


def _opted_out(html):
    """<meta name="throway:comments" content="off"> in the page."""
    return any((htmlscan.attr("name", t) or b"").lower() == b"throway:comments"
               and (htmlscan.attr("content", t) or b"").lower() == b"off"
               for t in htmlscan.tags("meta", html))


# --- policy & config helpers -----------------------------------------------

def parse_flag(qp):
    """Parse optional `?comments=1|0` from a parsed query dict.
    Returns `(ok, val_or_err)` where `val` is `True`, `False`, or `None` (omitted)."""
    vals = qp.get("comments")
    if not vals:
        return True, None
    v = str(vals[-1]).strip().lower()
    if v in ("1", "true", "on", "yes"):
        return True, True
    if v in ("0", "false", "off", "no"):
        return True, False
    return False, f"invalid comments flag: {v!r} (use comments=1 or comments=0)"


def enabled_for(meta):
    """Whether commenting is enabled on this object.
    Explicit `comments_enabled` in manifest always wins; otherwise private
    objects follow PRIVATE_DEFAULT (True) and listed objects follow PUBLIC_DEFAULT (False)."""
    if not isinstance(meta, dict):
        return False
    explicit = meta.get("comments_enabled")
    if isinstance(explicit, bool):
        return explicit
    return PUBLIC_DEFAULT if meta.get("listed") else PRIVATE_DEFAULT


def limits_for(meta):
    """Return `(max_text, max_count, cooldown)` for this object (stricter on public)."""
    if isinstance(meta, dict) and meta.get("listed"):
        return PUBLIC_MAX_TEXT, PUBLIC_MAX_PER_OBJ, PUBLIC_COOLDOWN
    return MAX_TEXT, MAX_PER_DIR, COOLDOWN


def config_dict():
    """Live env-tunable comment policy & limits for GET /api."""
    return {
        "private_default": PRIVATE_DEFAULT,
        "public_default": PUBLIC_DEFAULT,
        "private_limits": {
            "max_text": MAX_TEXT,
            "max_author": MAX_AUTHOR,
            "max_per_object": MAX_PER_DIR,
            "cooldown_seconds": COOLDOWN,
        },
        "public_limits": {
            "max_text": PUBLIC_MAX_TEXT,
            "max_author": MAX_AUTHOR,
            "max_per_object": PUBLIC_MAX_PER_OBJ,
            "cooldown_seconds": PUBLIC_COOLDOWN,
        },
    }


def client_snippet(prefix, api_path=None):
    """HTML snippet that activates assets/comments.js on a rendered browser page."""
    parts = []
    if api_path:
        safe_api = api_path.replace('"', "&quot;")
        parts.append(f'<meta name="throway:comments-api" content="{safe_api}">')
    parts.append(f'<script src="{prefix}/assets/comments.js" defer></script>')
    return "".join(parts)


def inject_client(html_bytes, prefix, api_path=None):
    """Inject assets/comments.js before </body> if not already present and not opted out."""
    if not html_bytes:
        return html_bytes
    if b"assets/comments.js" in html_bytes or _opted_out(html_bytes):
        return html_bytes
    tag = client_snippet(prefix, api_path=api_path).encode("utf-8")
    m = _BODY_CLOSE_RE.search(html_bytes)
    if m:
        return html_bytes[:m.start()] + tag + html_bytes[m.start():]
    return html_bytes + tag


# --- storage helpers -------------------------------------------------------

def _canon(comments):
    """Kanonisches JSON der Liste — die ETag-Grundlage."""
    return json.dumps(sorted(comments, key=lambda c: c["created"]),
                      sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _etag(comments):
    return '"' + hashlib.sha256(_canon(comments).encode("utf-8")).hexdigest()[:32] + '"'


def counts(meta):
    """(total, open) — meta darf None sein."""
    cs = (meta or {}).get("comments") or []
    return len(cs), sum(1 for c in cs if c.get("status") == "open")


def _file_meta_path(root, fid):
    """Locate (obj_path, meta_path, is_bundle) for a single file or bundle, or None."""
    if not fid or "/" in fid or "\\" in fid or fid in (".", "..", _dirs.NS, "pics"):
        return None
    if fid.endswith((".meta", ".thumb", ".thumbtmp", ".history")):
        return None
    p = os.path.join(root, fid)
    if os.path.isfile(p):
        return p, p + ".meta", False
    if os.path.isdir(p):
        mp = os.path.join(p, fid + ".meta")
        if os.path.isfile(mp):
            return p, mp, True
    return None


def _load(kit, key, scope="dir", ttl_hours=4):
    """Load `(meta, meta_path, obj_path, is_bundle)` for a live dir or file/bundle,
    or None (having already answered 404/410)."""
    now = time.time()
    if scope == "dir":
        m = _dirs._meta(key)
        if not m or m.get("type") != "dir":
            kit.err(404, "not found",
                    hint=f"comments live on a dir or file: create a dir with POST {kit.public_base}/?dir=1&name=<name> "
                         f"— see {kit.public_base}/help/comments")
            return None
        if kit.meta_expired(m, now):
            _storage.remove_tree(_dirs._path(key), kit.root)
            kit.gone("expired")
            return None
        return m, _dirs._meta_path(key), _dirs._path(key), False

    found = _file_meta_path(kit.root, key)
    if not found:
        kit.err(404, "not found", hint=f"object not found — see {kit.public_base}/help/comments")
        return None
    obj_path, mp, is_bundle = found
    try:
        with open(mp, "r", encoding="utf-8") as f:
            m = json.load(f)
    except Exception:
        m = {}
    if not isinstance(m, dict):
        m = {}
    if not m.get("retain"):
        exp = m.get("expires")
        if exp is None and not is_bundle:
            try:
                exp = os.path.getmtime(obj_path) + ttl_hours * 3600
            except OSError:
                exp = 0
        if exp is not None and exp < now:
            if is_bundle:
                _storage.remove_tree(obj_path, kit.root)
            else:
                for fp in (obj_path, mp, obj_path + ".thumb", obj_path + ".history"):
                    try:
                        os.remove(fp)
                    except OSError:
                        pass
                _storage.bump_gen("files")
            kit.gone("expired")
            return None
    return m, mp, obj_path, is_bundle


def _is_admin(kit):
    try:
        from throway import moderation
        return moderation.is_admin(kit)
    except Exception:
        return False


def _guard(kit, key, meta, mutate, scope="dir"):
    """Write guard for POST (mutate=False) and PATCH/DELETE (mutate=True)."""
    if mutate:
        if _is_admin(kit):
            return None
        if scope == "dir":
            denied = _dirs._write_denied(kit, key)
        else:
            denied = kit.retain_write_denied(meta)
    else:
        if not enabled_for(meta):
            if meta.get("listed"):
                msg = "comments are disabled on this public object (enable with ?comments=1)"
                hint = (f"POST {kit.public_base}/{'d/' if scope == 'dir' else ''}{key}?comments=1 "
                        f"to allow comments — see {kit.public_base}/help/comments")
            else:
                msg = "comments are disabled on this object"
                hint = f"enable with ?comments=1 — see {kit.public_base}/help/comments"
            kit.err(403, msg, hint=hint)
            return (403, {"error": msg})
        if meta.get("retain") and not meta.get("open") and meta.get("comments_enabled") is not True:
            denied = kit.retain_write_denied(meta)
        else:
            denied = None
    if denied:
        kit.send(denied[0], json.dumps(denied[1]), "application/json")
        return denied
    return None


def _save(kit, key, meta, mp, scope="dir"):
    """Persist manifest with updated comments."""
    now = time.time()
    if scope == "dir":
        _dirs._touch(meta, now)
        kit.atomic_json(mp, meta)
        total, open_ = counts(meta)
        _dirs._append_history(kit, key, {"ts": now, "file": "comments", "action": "comment",
                                         "total": total, "open": open_})
        kit.evict_pool()
    else:
        kit.atomic_json(mp, meta)


def _add_locked(kit, key, scope, ttl_hours, comment, if_match, max_count_fn, ip):
    """Re-load manifest under owner lock, verify If-Match/max_count/cooldown,
    append comment and save atomically. Returns (status_or_err, meta_or_None)."""
    with _owner_lock(scope):
        loaded = _load(kit, key, scope=scope, ttl_hours=ttl_hours)
        if not loaded:
            return "responded", None
        meta, mp, _, _ = loaded
        if _guard(kit, key, meta, mutate=False, scope=scope):
            return "responded", None
        cs = meta.get("comments") or []
        if if_match:
            cur = _etag(cs)
            im = if_match.strip()
            if im != "*" and not _etag_in(im, cur):
                kit.err(412, "precondition failed: the comments changed since you read them",
                        hint="GET the comments again (ETag header), merge, retry with the new If-Match — see /help/comments",
                        fields={"current_etag": cur})
                return "responded", None
        _, max_count, cooldown = max_count_fn(meta)
        if len(cs) >= max_count:
            kind_lbl = "public object" if meta.get("listed") else ("dir" if scope == "dir" else "file")
            kit.err(413, f"too many comments (max {max_count} per {kind_lbl})")
            return "responded", None
        if cooldown:
            now = time.time()
            rkey = (ip, scope, key)
            with _RECENT_LOCK:
                if len(_RECENT) > 256:
                    _sweep_recent_unlocked(now)
                last = _RECENT.get(rkey)
                if last is not None and now - last < cooldown:
                    wait = int(cooldown - (now - last)) + 1
                    kit.err(429, f"rate limited: one comment per {cooldown}s",
                            retry_after=wait,
                            hint="WAIT: Retry-After header (seconds); then retry unchanged")
                    return "responded", None
                _RECENT[rkey] = now
        meta.setdefault("comments", []).append(comment)
        _save(kit, key, meta, mp, scope=scope)
        return "ok", meta


def _find(meta, cid):
    for c in meta.get("comments") or []:
        if c.get("id") == cid:
            return c
    return None


def _base_url(kit, key, scope="dir"):
    return f"{kit.public_base}/{_dirs.NS}/{key}/comments" if scope == "dir" else f"{kit.public_base}/{key}/comments"


def _payload(kit, key, meta, status=200, extra=None):
    """Die Antwort: Liste + Zähler + ETag + aktive Policy/Limits."""
    cs = meta.get("comments") or []
    max_text, max_count, cooldown = limits_for(meta)
    body = {
        "id": key,
        "comments": cs,
        "total": len(cs),
        "open": sum(1 for c in cs if c["status"] == "open"),
        "comments_enabled": enabled_for(meta),
        "limits": {"max_text": max_text, "max_per_object": max_count, "cooldown_seconds": cooldown},
    }
    hdrs = {"ETag": _etag(cs),
            "Link": f'<{kit.public_base}/help/comments>; rel="help"'}
    if extra:
        hdrs.update(extra.get("_hdrs", {}))
        body.update({k: v for k, v in extra.items() if not k.startswith("_")})
    return kit.send(status, json.dumps(body), "application/json", hdrs)


def _etag_in(header_value, etag):
    for part in header_value.split(","):
        p = part.strip()
        if p.startswith("W/"):
            p = p[2:]
        if hmac.compare_digest(p, etag):
            return True
    return False


# --- HTTP interface --------------------------------------------------------

def get(kit, key, query, scope="dir", ttl_hours=4):
    """GET /d/<key>/comments or GET /<id>/comments — list (JSON, ETag)."""
    loaded = _load(kit, key, scope=scope, ttl_hours=ttl_hours)
    if not loaded:
        return
    meta, _, _, _ = loaded
    cs = meta.get("comments") or []
    im = (kit.header("If-None-Match") or "").strip()
    if im and _etag_in(im, _etag(cs)):
        return kit.send(304, b"", "application/json", {"ETag": _etag(cs)})
    return _payload(kit, key, meta)


def post(kit, key, scope="dir", ttl_hours=4):
    """POST /d/<key>/comments or POST /<id>/comments — {target, text, author?} -> 201."""
    loaded = _load(kit, key, scope=scope, ttl_hours=ttl_hours)
    if not loaded:
        return
    meta, mp, _, _ = loaded
    if _guard(kit, key, meta, mutate=False, scope=scope):
        return
    cs = meta.get("comments") or []
    if kit.header("If-Match"):
        cur = _etag(cs)
        im = kit.header("If-Match").strip()
        if im != "*" and not _etag_in(im, cur):
            return kit.err(412, "precondition failed: the comments changed since you read them",
                           hint="GET the comments again (ETag header), merge, retry with the new If-Match — see /help/comments",
                           fields={"current_etag": cur})
    max_text, max_count, cooldown = limits_for(meta)
    if len(cs) >= max_count:
        kind_lbl = "public object" if meta.get("listed") else ("dir" if scope == "dir" else "file")
        return kit.err(413, f"too many comments (max {max_count} per {kind_lbl})")
    ip = kit.client_ip()
    if cooldown:
        rkey = (ip, scope, key)
        with _RECENT_LOCK:
            last = _RECENT.get(rkey)
        if last is not None and time.time() - last < cooldown:
            wait = int(cooldown - (time.time() - last)) + 1
            return kit.err(429, f"rate limited: one comment per {cooldown}s",
                           retry_after=wait,
                           hint="WAIT: Retry-After header (seconds); then retry unchanged")
    ctype = (kit.content_type or "").partition(";")[0].strip().lower()
    data = kit.read_body()
    if data is None:
        return kit.err(411, "length required")
    if ctype != "application/json":
        return kit.err(400, f"unsupported content type: {ctype or 'empty'} — send application/json",
                       hint='body: {"target": "#kpi-uptime", "text": "...", "author": "optional"}')
    try:
        body = json.loads(data.decode("utf-8"))
        assert isinstance(body, dict)
    except Exception:
        return kit.err(400, "invalid JSON body",
                       hint='body: {"target": "#kpi-uptime", "text": "...", "author": "optional"}')
    target = str(body.get("target") or "").strip()
    text = str(body.get("text") or "").strip()
    author = str(body.get("author") or "").strip()
    if not text:
        return kit.err(400, "text required")
    if len(text) > max_text:
        return kit.err(413, f"comment too long (max {max_text} chars)")
    if len(author) > MAX_AUTHOR:
        return kit.err(413, f"author too long (max {MAX_AUTHOR} chars)")
    if not target or not _TARGET_RE.match(target):
        return kit.err(400, "invalid target: a CSS selector or free anchor, 1-120 chars "
                            "([A-Za-z0-9 #_.:\\[\\]=~*>,'\"()%-])",
                       hint='e.g. "#kpi-uptime" or "section-2" — the client pins the comment there')
    comment = {"id": secrets.token_hex(4), "target": target, "text": text, "author": author,
               "status": "open", "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    res, meta = _add_locked(kit, key, scope, ttl_hours, comment,
                            kit.header("If-Match"), limits_for, ip)
    if res != "ok":
        return
    return _payload(kit, key, meta, status=201,
                    extra={"created_id": comment["id"],
                           "_hdrs": {"Location": f"{_base_url(kit, key, scope=scope)}/{comment['id']}"}})


def patch(kit, key, cid, scope="dir", ttl_hours=4):
    """PATCH /d/<key>/comments/<id> or /<id>/comments/<cid> — {status: open|done}."""
    bad = set(kit.query_keys()) - {"write", "token", "_"}
    if bad:
        return kit.err(400, "unknown flag(s): " + ", ".join(sorted(bad)),
                       hint="PATCH knows status in the body only — see /help/comments")
    ctype = (kit.content_type or "").partition(";")[0].strip().lower()
    data = kit.read_body()
    if data is None:
        return kit.err(411, "length required")
    with _owner_lock(scope):
        loaded = _load(kit, key, scope=scope, ttl_hours=ttl_hours)
        if not loaded:
            return
        meta, mp, _, _ = loaded
        if _guard(kit, key, meta, mutate=True, scope=scope):
            return
        if ctype != "application/json":
            return kit.err(400, f"unsupported content type: {ctype or 'empty'} — send application/json")
        try:
            body = json.loads(data.decode("utf-8"))
            assert isinstance(body, dict)
        except Exception:
            return kit.err(400, "invalid JSON body")
        c = _find(meta, cid)
        if not c:
            return kit.err(404, "comment not found",
                           hint=f"GET {_base_url(kit, key, scope=scope)} lists the ids")
        status = str(body.get("status") or "").strip()
        unknown = set(body) - {"status"}
        if unknown:
            return kit.err(400, "unknown field(s): " + ", ".join(sorted(unknown)),
                           hint="PATCH changes status only (open|done); text is immutable — delete and re-comment")
        if status not in STATUSES:
            return kit.err(400, f"invalid status: {status!r} — use open or done")
        if c["status"] == status:
            return _payload(kit, key, meta)
        c["status"] = status
        _save(kit, key, meta, mp, scope=scope)
        return _payload(kit, key, meta)


def delete(kit, key, cid, scope="dir", ttl_hours=4):
    """DELETE /d/<key>/comments/<id> or /<id>/comments/<cid>."""
    with _owner_lock(scope):
        loaded = _load(kit, key, scope=scope, ttl_hours=ttl_hours)
        if not loaded:
            return
        meta, mp, _, _ = loaded
        if _guard(kit, key, meta, mutate=True, scope=scope):
            return
        cs = meta.get("comments") or []
        c = _find(meta, cid)
        if not c:
            return kit.err(404, "comment not found",
                           hint=f"GET {_base_url(kit, key, scope=scope)} lists the ids")
        cs.remove(c)
        _save(kit, key, meta, mp, scope=scope)
        return _payload(kit, key, meta)


def flip(kit, key, qp, scope="dir", ttl_hours=4):
    """POST /d/<key>?comments=1|0 or POST /<id>?comments=1|0 — enable/disable comments."""
    ok, val = parse_flag(qp)
    if not ok or val is None:
        return kit.err(400, val if not ok else "use comments=1 or comments=0")
    with _owner_lock(scope):
        loaded = _load(kit, key, scope=scope, ttl_hours=ttl_hours)
        if not loaded:
            return
        meta, mp, _, is_bundle = loaded
        if _guard(kit, key, meta, mutate=True, scope=scope):
            return
        meta["comments_enabled"] = bool(val)
        kit.atomic_json(mp, meta)
    max_text, max_count, cooldown = limits_for(meta)
    resp = {
        "id": key,
        "url": f"{kit.public_base}/{_dirs.NS}/{key}" if scope == "dir" else f"{kit.public_base}/{key}",
        "comments_enabled": bool(val),
        "listed": bool(meta.get("listed")),
        "limits": {"max_text": max_text, "max_per_object": max_count, "cooldown_seconds": cooldown},
    }
    if scope == "dir":
        resp["dir"] = True
    elif is_bundle:
        resp["bundle"] = True
    return kit.send(200, json.dumps(resp), "application/json",
                    {"Link": f'<{kit.public_base}/help/comments>; rel="help"'})


def clear_all(root, kind, obj_id):
    """Admin helper: clear all comments on a dir, file, or bundle. Returns count removed."""
    if kind == "dir":
        with _owner_lock("dir"):
            m = _dirs._meta(obj_id)
            if not m or m.get("type") != "dir":
                return None
            n = len(m.get("comments") or [])
            m["comments"] = []
            _storage.atomic_json(_dirs._meta_path(obj_id), m)
            return n
    if kind in ("file", "bundle"):
        with _owner_lock("file"):
            found = _file_meta_path(root, obj_id)
            if not found:
                return None
            _, mp, _ = found
            try:
                with open(mp, "r", encoding="utf-8") as f:
                    m = json.load(f)
            except Exception:
                return None
            if not isinstance(m, dict):
                return None
            n = len(m.get("comments") or [])
            m["comments"] = []
            _storage.atomic_json(mp, m)
            return n
    return None


# --- contract surfaces -----------------------------------------------------

def api_endpoints(store_base):
    """Entries for the /api contract. store_base = PUBLIC_BASE."""
    return {
        "comments_list": {
            "method": "GET",
            "url": store_base + "/d/<key>/comments (or /<id>/comments)",
            "note": "element-bound comments of a dir or single file/bundle: every comment carries a "
                    "`target` (CSS selector or free anchor) the client pins it to. "
                    "Always 200 with comments: [] on a live object; "
                    "strong ETag over the list (If-None-Match -> 304). Carries comments_enabled and active limits.",
            "response": {"id": "str", "comments": [{"id": "str", "target": "str", "text": "str",
                                                    "author": "str", "status": "open|done", "created": "ISO-8601"}],
                         "total": "int", "open": "int", "comments_enabled": "bool",
                         "limits": {"max_text": "int", "max_per_object": "int", "cooldown_seconds": "int"}},
        },
        "comments_add": {
            "method": "POST",
            "url": store_base + "/d/<key>/comments (or /<id>/comments)",
            "body": 'JSON {"target": "#sel|anchor", "text": "...", "author": "optional"}',
            "note": f"add a comment (201). Private (unlisted) links have comments ON by default "
                    f"(text <= {MAX_TEXT}, {MAX_PER_DIR} per object, {COOLDOWN}s cooldown). "
                    f"Public (listed=1) links have comments OFF by default (403) unless enabled "
                    f"with ?comments=1, with stricter limits (text <= {PUBLIC_MAX_TEXT}, "
                    f"{PUBLIC_MAX_PER_OBJ} per object, {PUBLIC_COOLDOWN}s cooldown). "
                    f"If-Match = ETag -> 412 on a lost race.",
            "response": {"comments": "list (updated)", "total": "int", "open": "int", "created_id": "str"},
        },
        "comments_status": {
            "method": "PATCH",
            "url": store_base + "/d/<key>/comments/<id> (or /<fid>/comments/<id>)",
            "body": 'JSON {"status": "open|done"}',
            "note": "mark a comment done (the agent acks it) or reopen it. Text is "
                    "immutable — delete and re-comment. Write-/retain-/admin-token rules apply.",
        },
        "comments_delete": {
            "method": "DELETE",
            "url": store_base + "/d/<key>/comments/<id> (or /<fid>/comments/<id>)",
            "note": "remove one comment. Write-/retain-/admin-token rules apply.",
        },
        "comments_toggle": {
            "method": "POST",
            "url": store_base + "/d/<key>?comments=1|0 (or /<id>?comments=1|0)",
            "note": "explicitly allow (comments=1) or disable (comments=0) comments on an existing "
                    "dir, file or bundle. Required to enable comments on public (listed=1) objects. "
                    "Write-/retain-/admin-token rules apply.",
            "response": {"id": "str", "url": "str", "comments_enabled": "bool", "listed": "bool", "limits": "dict"},
        },
    }


HELP_TOPICS = {
    "comments": {
        "title": "Comments (element-bound, private default ON, public opt-in)",
        "summary": "Pin comments to any shared HTML or Markdown page; private ON by default, public opt-in & limited",
        "body": """COMMENTS — element-bound comments for dirs & single files (1.66.0; default ON for private since 1.79.0)

A shared page on throway (HTML report, visualize page, Markdown doc) can be
commented in the browser — pinned to any block — and an agent reads the
comments back as data. Every comment carries a `target` (CSS selector or free
anchor) that the client resolves to a pin.

   GET    {PUBLIC_BASE}/d/<key>/comments           (or /<id>/comments) — list (JSON + ETag)
   POST   {PUBLIC_BASE}/d/<key>/comments           (or /<id>/comments) — add (target, text, author?)
   PATCH  {PUBLIC_BASE}/d/<key>/comments/<id>      (or /<fid>/comments/<id>) — status = open | done
   DELETE {PUBLIC_BASE}/d/<key>/comments/<id>      (or /<fid>/comments/<id>) — remove
   POST   {PUBLIC_BASE}/d/<key>?comments=1|0       (or /<id>?comments=1|0) — enable / disable

PRIVATE vs. PUBLIC POLICY (all env-tunable via THROWAWAY_*):
   - Private (unlisted) links: comments are ON by default. Browsers automatically
     get the pin-comment layer on HTML (dirs, and single files since 1.99.6),
     rendered Markdown pages and the pages of images, video and audio
     (opt out via ?comments=0 or <meta name="throway:comments" content="off">).
     Agents, ?raw=1 and ?download=1 always get exact original bytes.
   - Public (listed=1) links: comments are OFF by default (POST -> 403, no JS
     injected). Pass ?comments=1 at create or flip with POST ...?comments=1 to
     allow comments under stricter public limits.

THE CLIENT (auto-injected by default; also usable manually):
   <script src="{PUBLIC_BASE}/assets/comments.js" defer></script>
   Loads {PUBLIC_BASE}/assets/comments.css itself; click pins a comment, drag
   marks an area, list sits behind the "Comments" button.

LIMITS (all build-/env-configurable via THROWAWAY_*)
   Private: text <= {CMT_MAX_TEXT} chars, author <= {CMT_MAX_AUTHOR}, {CMT_MAX_PER_DIR} per object, {CMT_COOLDOWN}s cooldown/IP.
   Public:  text <= {CMT_PUB_MAX_TEXT} chars, author <= {CMT_MAX_AUTHOR}, {CMT_PUB_MAX_PER_OBJ} per object, {CMT_PUB_COOLDOWN}s cooldown/IP.

WHO MAY WRITE
   POST: anyone with the URL when comments are enabled (including write-token dirs).
         Retained objects without `open` require the retain token unless ?comments=1 was explicitly enabled.
   PATCH/DELETE/TOGGLE: write-/retain-/admin-token rules apply.

   GET {PUBLIC_BASE}/d/<key>  -> comments_total, comments_open, comments_enabled""",
    },
}
