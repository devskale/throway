"""throway/moderation.py — Public spam flagging & admin takedown (1.78.0).

Anyone (Web or Agent) can flag a PUBLIC (`listed=1`) object as spam:
  POST /browse/flag   (kind=file|bundle|dir|gallery, id=<id>, reason?)
  - Unlisted / missing objects answer 404 (no URL enumeration).
  - Deduplicated per reporter via a pseudonymous IP hash (raw IPs never hit disk).
  - At THROWAWAY_SPAM_HIDE_THRESHOLD (default 3) distinct reporters, non-retained
    objects are auto-hidden from /, /browse, /d and /pics until an admin acts.
    Retained (operator-pinned) objects are never auto-hidden.

The operator moderates via /admin (HTML dashboard for browsers, JSON for agents):
  - Auth: THROWAWAY_ADMIN_TOKEN (comma-list) OR THROWAWAY_RETAIN_TOKEN
    (constant-time compare). Header Authorization: Bearer / X-Throway-Admin,
    ?token=, or HttpOnly admin session cookie set via POST /admin/login.
  - GET  /admin        flagged queue + all live public objects
  - POST /admin/action action=delete|unlist|dismiss, kind=..., id=...
  - POST /admin/login  browser login (sets HttpOnly ta_admin_session cookie)
  - POST /admin/logout browser logout (clears cookie)

Persistence: <ROOT>/.flags.meta (suffix .meta -> ignored by sweep, _units,
_index, total_size and GET /<id>), serialized under storage.lock_for("moderation")
and written atomically via storage.atomic_json.
"""

import hashlib
import hmac
import json
import os
import re
import time
from urllib.parse import parse_qs, quote, unquote, unquote_plus

from throway import dirs, pics, retain, storage as _storage, throttle, warnpage


def _env_int(name, default):
    try:
        return max(1, int(os.environ.get(name, "") or default))
    except ValueError:
        return default


ADMIN_TOKENS = tuple(
    t.strip() for t in os.environ.get("THROWAWAY_ADMIN_TOKEN", "").split(",") if t.strip()
)
HIDE_THRESHOLD = _env_int("THROWAWAY_SPAM_HIDE_THRESHOLD", 3)
ADMIN_COOKIE = "ta_admin_session"   # 1.83.0: gilt auf allen Seiten, nicht nur /admin
_FLAGS_FILE = ".flags.meta"
_LOCK = _storage.lock_for("moderation")
_VALID_KINDS = ("file", "bundle", "dir", "gallery")
_VALID_ACTIONS = ("delete", "unlist", "dismiss", "clear_comments")


def _all_admin_tokens():
    """All configured admin tokens (explicit THROWAWAY_ADMIN_TOKEN + retain tokens)."""
    seen, out = set(), []
    for t in (*ADMIN_TOKENS, *retain.RETAIN_TOKENS):
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return tuple(out)


def enabled():
    return bool(_all_admin_tokens())


def _cookie_digest(tok):
    return hashlib.sha256(("throway-admin:" + tok).encode("utf-8")).hexdigest()


def valid_token(tok):
    if not tok:
        return False
    tokens = _all_admin_tokens()
    if not tokens:
        return False
    given = tok.encode("utf-8")
    return any(hmac.compare_digest(given, cfg.encode("utf-8")) for cfg in tokens)


def _valid_cookie(val):
    if not val:
        return False
    tokens = _all_admin_tokens()
    if not tokens:
        return False
    given = val.encode("utf-8")
    return any(hmac.compare_digest(given, _cookie_digest(cfg).encode("utf-8")) for cfg in tokens)


def _cookie_from(kit):
    raw = kit.header("Cookie") or ""
    for part in raw.split(";"):
        k, _, v = part.strip().partition("=")
        if k == ADMIN_COOKIE and v:
            return v.strip()
    return ""


def is_admin(kit):
    """True if the request carries a valid admin/retain token or admin cookie."""
    auth = (kit.header("Authorization") or "").strip()
    if auth.lower().startswith("bearer ") and valid_token(auth[7:].strip()):
        return True
    hdr_tok = (kit.header("X-Throway-Admin") or "").strip()
    if hdr_tok and valid_token(hdr_tok):
        return True
    q_tok = kit.query_param("token") or ""
    if q_tok and valid_token(q_tok.strip()):
        return True
    return _valid_cookie(_cookie_from(kit))


def _flags_path(root):
    return os.path.join(root, _FLAGS_FILE)


def _load_flags(root):
    p = _flags_path(root)
    try:
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_flags(root, data):
    _storage.atomic_json(_flags_path(root), data)


def flag_map(root):
    """Snapshot of all flag records keyed by '<kind>:<id>'."""
    return _load_flags(root)


def is_hidden(root, kind, obj_id):
    """True when a public object has been auto-hidden by spam flags."""
    rec = _load_flags(root).get(f"{kind}:{obj_id}")
    return bool(rec and rec.get("hidden"))


def flag_count(root, kind, obj_id):
    rec = _load_flags(root).get(f"{kind}:{obj_id}")
    return len(rec.get("reporters") or []) if rec else 0


def _reporter_fp(kit):
    """Pseudonymous reporter fingerprint (never stores raw IP on disk)."""
    ip = throttle.net_key((kit.client_ip() or "unknown").strip())
    return hashlib.sha256(f"throway-flag-v1|{ip}".encode("utf-8")).hexdigest()[:24]


def _safe_id(obj_id):
    if not obj_id or len(obj_id) > 128:
        return False
    if "/" in obj_id or "\\" in obj_id or obj_id in (".", ".."):
        return False
    if obj_id.endswith((".meta", ".thumb", ".thumbtmp", ".history")):
        return False
    return True


def _parse_params(kit):
    """Read parameters from query string + optional JSON or urlencoded body."""
    out = {}
    for kv in (kit.query or "").split("&"):
        if not kv:
            continue
        k, _, v = kv.partition("=")
        if k:
            out[unquote_plus(k)] = unquote_plus(v)
    body = kit.read_body()
    if body:
        ct = (kit.content_type or "").lower()
        if "json" in ct or body.lstrip().startswith(b"{"):
            try:
                j = json.loads(body.decode("utf-8", "replace"))
                if isinstance(j, dict):
                    for k, v in j.items():
                        if v is not None:
                            out[str(k)] = str(v)
            except Exception:
                pass
        else:
            parsed = parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True)
            for k, vals in parsed.items():
                if vals:
                    out[k] = vals[0]
    return out


def _lookup(kit, kind, obj_id, ttl_hours=4):
    """Verify (kind, obj_id) is a live object, listed or not (1.82.0: whoever
    knows the link can open it, so naming it tells them nothing new).
    Returns `(name, url, retained)` or `None`."""
    if kind not in _VALID_KINDS or not _safe_id(obj_id):
        return None
    root = kit.root
    base = kit.public_base
    now = time.time()
    if kind == "file":
        p = os.path.join(root, obj_id)
        if not os.path.isfile(p):
            return None
        try:
            with open(p + ".meta", "r", encoding="utf-8") as f:
                m = json.load(f)
        except Exception:
            return None
        if not isinstance(m, dict):
            return None
        if not m.get("retain"):
            exp = m.get("expires", os.path.getmtime(p) + ttl_hours * 3600)
            if exp is None or exp < now:
                return None
        return m.get("name", obj_id), f"{base}/{obj_id}", bool(m.get("retain"))

    if kind == "bundle":
        p = os.path.join(root, obj_id)
        if not os.path.isdir(p) or obj_id in (dirs.NS, pics.NS):
            return None
        try:
            with open(os.path.join(p, obj_id + ".meta"), "r", encoding="utf-8") as f:
                m = json.load(f)
        except Exception:
            return None
        if not isinstance(m, dict) or not m.get("bundle"):
            return None
        if not m.get("retain"):
            exp = m.get("expires")
            if exp is None or exp < now:
                return None
        return m.get("name", obj_id), f"{base}/{obj_id}", bool(m.get("retain"))

    if kind == "dir":
        m = dirs._meta(obj_id)
        if not m or m.get("type") != "dir":
            return None
        if kit.meta_expired(m, now):
            return None
        return m.get("name") or obj_id, f"{base}/{dirs.NS}/{obj_id}", bool(m.get("retain"))

    if kind == "gallery":
        g = pics.load_gallery(root, obj_id)
        if not g:
            return None
        return g.get("name") or obj_id, f"{base}/{pics.NS}/g/{obj_id}", False

    return None


_last_prune = 0


def _prune(kit, flags, now, ttl_hours):
    """Forget reports whose object is gone — an expired secret link must not
    live on in the flag file. At most every ten minutes; caller holds _LOCK."""
    global _last_prune
    if now - _last_prune < 600:
        return
    _last_prune = now
    for k in [k for k, r in flags.items()
              if not _lookup(kit, r.get("kind"), r.get("id"), ttl_hours=ttl_hours)]:
        flags.pop(k, None)


def post_flag(kit, ttl_hours=4):
    """POST /browse/flag — report any live object by kind + id or by url."""
    params = _parse_params(kit)
    kind = (params.get("kind") or "").strip().lower()
    obj_id = (params.get("id") or "").strip()
    reason = (params.get("reason") or "").strip()[:200]
    if params.get("url") and not obj_id:
        kind, obj_id = warnpage.resolve(kit.root, kit.prefix, params["url"]) or ("", "")

    if kind not in _VALID_KINDS or not _safe_id(obj_id):
        return kit.err(400, "url, or kind (file|bundle|dir|gallery) and valid id required",
                       hint=f"POST {kit.public_base}/browse/flag with url=<link> (or kind and id) and optional reason")

    found = _lookup(kit, kind, obj_id, ttl_hours=ttl_hours)
    if not found:
        return kit.err(404, "object not found",
                       hint="nothing live at this link — it may have expired")

    name, url, retained = found
    fp = _reporter_fp(kit)
    key = f"{kind}:{obj_id}"
    now = int(time.time())

    with _LOCK:
        flags = _load_flags(kit.root)
        _prune(kit, flags, now, ttl_hours)
        rec = flags.get(key) or {
            "kind": kind,
            "id": obj_id,
            "name": name,
            "url": url,
            "reporters": [],
            "reasons": [],
            "hidden": False,
            "created_at": now,
            "updated_at": now,
        }
        rec["name"] = name
        rec["url"] = url
        already = fp in rec["reporters"]
        if not already:
            rec["reporters"].append(fp)
            if reason:
                rec["reasons"] = (rec.get("reasons") or [])[-19:] + [{"ts": now, "reason": reason}]
            rec["updated_at"] = now
        elif reason:
            # Allow a reporter to attach a reason if they didn't provide one yet
            if len(rec.get("reasons") or []) < 20:
                rec["reasons"] = (rec.get("reasons") or []) + [{"ts": now, "reason": reason}]
                rec["updated_at"] = now
        n_flags = len(rec["reporters"])
        if not retained and n_flags >= HIDE_THRESHOLD:
            rec["hidden"] = True
        flags[key] = rec
        _save_flags(kit.root, flags)

    return kit.send(200, json.dumps({
        "flagged": True,
        "already_flagged": already,
        "kind": kind,
        "id": obj_id,
        "flags": n_flags,
        "hidden": bool(rec["hidden"]),
        "threshold": HIDE_THRESHOLD,
    }), "application/json")


def _apply_unlist(root, kind, obj_id):
    """Set listed=False on any of the 4 object types. Returns True if existed."""
    if kind == "file":
        p = os.path.join(root, obj_id)
        mp = p + ".meta"
        if not os.path.isfile(p) or not os.path.isfile(mp):
            return False
        with _storage.lock_for("files"):
            try:
                with open(mp, "r", encoding="utf-8") as f:
                    m = json.load(f)
            except Exception:
                return False
            if not isinstance(m, dict):
                return False
            m["listed"] = False
            _storage.atomic_json(mp, m)
        return True

    if kind == "bundle":
        p = os.path.join(root, obj_id)
        mp = os.path.join(p, obj_id + ".meta")
        if not os.path.isdir(p) or obj_id in (dirs.NS, pics.NS) or not os.path.isfile(mp):
            return False
        with _storage.lock_for("files"):
            try:
                with open(mp, "r", encoding="utf-8") as f:
                    m = json.load(f)
            except Exception:
                return False
            if not isinstance(m, dict) or not m.get("bundle"):
                return False
            m["listed"] = False
            _storage.atomic_json(mp, m)
        return True

    if kind == "dir":
        return dirs.admin_unlist(obj_id)

    if kind == "gallery":
        with _storage.lock_for("pics"):
            g = pics.load_gallery(root, obj_id)
            if not g:
                return False
            g["listed"] = False
            pics.save_gallery(root, g)
        return True

    return False


def _apply_delete(root, kind, obj_id):
    """Permanently delete any of the 4 object types from disk. Returns True if existed."""
    if not obj_id or obj_id.startswith(".") or os.path.basename(obj_id) != obj_id:
        return False    # zeigt auf Root, Interna oder aus dem Speicher heraus
    if kind == "file":
        p = os.path.join(root, obj_id)
        if not os.path.isfile(p):
            return False
        with _storage.lock_for("files"):
            for fp in (p, p + ".meta", p + ".thumb", p + ".thumbtmp", p + ".history"):
                try:
                    os.remove(fp)
                except OSError:
                    pass
            _storage.bump_gen("files")
        return True

    if kind == "bundle":
        p = os.path.join(root, obj_id)
        if not os.path.isdir(p) or obj_id in (dirs.NS, pics.NS):
            return False
        with _storage.lock_for("files"):
            _storage.remove_tree(p, root)
        return True

    if kind == "dir":
        return dirs.admin_delete(obj_id)

    if kind == "gallery":
        g = pics.load_gallery(root, obj_id)
        if not g:
            return False
        for pid, _ in pics.all_pics(root, obj_id):
            pics.remove_pic(root, pid)
        pics.remove_gallery(root, obj_id)
        return True

    return False


def _clear_flag(root, kind, obj_id):
    key = f"{kind}:{obj_id}"
    with _LOCK:
        flags = _load_flags(root)
        existed = key in flags
        if existed:
            flags.pop(key, None)
            _save_flags(root, flags)
        return existed


def _cookie_path(kit):
    return kit.prefix or "/"


def flagged_text(n):
    return f"Logged in as admin · currently {n} {'item' if n == 1 else 'items'} flagged for review"


def with_admin_bar(kit, page):
    """1.83.0: put a small admin status line on top of one of OUR pages — never on
    uploaded content. Without a valid admin cookie the page stays as it is."""
    if not _valid_cookie(_cookie_from(kit)):
        return page
    n = sum(1 for r in _load_flags(kit.root).values()
            if _lookup(kit, r.get("kind"), r.get("id")))
    bar = (f"<a id=adminbar href='{kit.prefix}/admin' style='display:block;margin:0 0 .6rem;"
           f"font:{'600' if n else '400'} .78rem system-ui,sans-serif;text-align:right;"
           f"text-decoration:none;color:{'#d97706' if n else 'var(--muted)'}'>{flagged_text(n)}</a>")
    return re.sub(r"<main[^>]*>", lambda m: m.group(0) + bar, page, count=1)


def post_admin_login(kit):
    """POST /admin/login — authenticate browser admin via HttpOnly cookie."""
    params = _parse_params(kit)
    tok = (params.get("token") or "").strip()
    if not enabled():
        return kit.err(401, "admin moderation is not enabled on this server (set THROWAWAY_ADMIN_TOKEN or THROWAWAY_RETAIN_TOKEN)")
    wait = throttle.attempt("admin", kit.client_ip())
    if wait:
        if kit.wants_agent_repr():
            return kit.err(429, "too many failed logins", retry_after=wait)
        return kit.send(429, _login_page(kit, error=f"Too many failed logins. Try again in {wait // 60 + 1} minutes."),
                        "text/html", {"Retry-After": str(wait)})
    if not valid_token(tok):
        if kit.wants_agent_repr():
            return kit.err(401, "invalid admin token")
        return kit.send(401, _login_page(kit, error="Invalid admin token."), "text/html")
    throttle.forgive("admin", kit.client_ip())
    digest = _cookie_digest(tok)
    sec = "; Secure" if kit.is_https() else ""
    cookie = f"{ADMIN_COOKIE}={digest}; Path={_cookie_path(kit)}; HttpOnly; SameSite=Lax{sec}; Max-Age=604800"
    if kit.wants_agent_repr():
        return kit.send(200, json.dumps({"ok": True}), "application/json", {"Set-Cookie": cookie})
    return kit.send(303, b"", "text/plain", {
        "Set-Cookie": cookie,
        "Location": f"{kit.prefix}/admin",
    })


def post_admin_logout(kit):
    """POST /admin/logout — clear admin cookie."""
    sec = "; Secure" if kit.is_https() else ""
    cookie = f"{ADMIN_COOKIE}=; Path={_cookie_path(kit)}; HttpOnly; SameSite=Lax{sec}; Max-Age=0"
    if kit.wants_agent_repr():
        return kit.send(200, json.dumps({"ok": True}), "application/json", {"Set-Cookie": cookie})
    return kit.send(303, b"", "text/plain", {
        "Set-Cookie": cookie,
        "Location": f"{kit.prefix}/admin",
    })


def post_admin_action(kit):
    """POST /admin/action — admin takedown (delete | unlist | dismiss)."""
    if not is_admin(kit):
        return kit.err(401, "admin token required",
                       hint=f"send Authorization: Bearer <token> or log in at {kit.public_base}/admin")
    params = _parse_params(kit)
    action = (params.get("action") or "").strip().lower()
    kind = (params.get("kind") or "").strip().lower()
    obj_id = (params.get("id") or "").strip()

    if action not in _VALID_ACTIONS or kind not in _VALID_KINDS or not _safe_id(obj_id):
        return kit.err(400, "invalid action (delete|unlist|dismiss|clear_comments), kind (file|bundle|dir|gallery), or id")

    root = kit.root
    if action == "delete":
        found = _apply_delete(root, kind, obj_id)
        cleared = _clear_flag(root, kind, obj_id)
        if not found and not cleared:
            return kit.err(404, "object not found")
    elif action == "unlist":
        found = _apply_unlist(root, kind, obj_id)
        cleared = _clear_flag(root, kind, obj_id)
        if not found and not cleared:
            return kit.err(404, "object not found")
    elif action == "clear_comments":
        from throway import comments as _comments
        removed = _comments.clear_all(root, kind, obj_id)
        if removed is None:
            return kit.err(404, "object not found")
    else:  # dismiss
        _clear_flag(root, kind, obj_id)

    want_json = kit.wants_agent_repr() or "json" in (kit.content_type or "").lower()
    if want_json:
        return kit.send(200, json.dumps({
            "ok": True, "action": action, "kind": kind, "id": obj_id,
        }), "application/json")
    msg = quote(f"{action}d {kind} {obj_id}")
    return kit.send(303, b"", "text/plain", {"Location": f"{kit.prefix}/admin?msg={msg}"})


def _login_page(kit, error=""):
    esc = kit.html_escape
    prefix = kit.prefix
    err_html = f"<p class='err'>{esc(error)}</p>" if error else ""
    disabled = ("" if enabled() else
                "<p class='err'>No admin/retain token is configured on this server.</p>")
    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        f"{kit.meta_mobile}"
        f"<title>throway — admin login</title><style>{kit.base_css}"
        ".card{max-width:420px;margin:2rem auto;padding:1.4rem;border:1px solid var(--line);border-radius:14px;background:var(--card)}"
        ".card h1{margin-top:0;font-size:1.35rem}"
        ".card input{width:100%;padding:.55rem .75rem;border:1px solid var(--line);border-radius:8px;margin:.5rem 0 .8rem;background:var(--bg);color:var(--ink);font-size:.95rem;box-sizing:border-box}"
        ".card button{width:100%;padding:.55rem 1rem;border:0;border-radius:999px;background:var(--accent);color:#fff;font-weight:600;font-size:.95rem;cursor:pointer}"
        ".err{color:#dc2626;font-size:.88rem;margin:.4rem 0}"
        "</style></head><body><main><div class='card'>"
        "<h1>Admin moderation</h1>"
        "<p class='sub'>Sign in with your server admin / retain token to review spam flags and take down public items.</p>"
        f"{disabled}{err_html}"
        f"<form method='post' action='{prefix}/admin/login'>"
        "<input type='password' id='adminToken' name='token' placeholder='Admin / retain token' required autofocus>"
        "<button type='submit'>Log in</button>"
        "</form>"
        f"<p style='margin-top:1rem'><a class=back href='{prefix}/browse'>← public search</a></p>"
        "</div></main></body></html>"
    )


def _admin_page(kit, flagged, public_items, msg=""):
    esc = kit.html_escape
    prefix = kit.prefix
    base = kit.public_base

    def _btn(action, kind, obj_id, label, cls=""):
        return (
            f"<form method='post' action='{prefix}/admin/action' class='actf'>"
            f"<input type='hidden' name='action' value='{esc(action)}'>"
            f"<input type='hidden' name='kind' value='{esc(kind)}'>"
            f"<input type='hidden' name='id' value='{esc(obj_id)}'>"
            f"<button type='submit' class='abtn {cls}'>{esc(label)}</button></form>"
        )

    flag_rows = []
    for f in flagged:
        reasons_html = ""
        if f["reasons"]:
            rs = " · ".join(esc(r.get("reason") or "") for r in f["reasons"] if r.get("reason"))
            if rs:
                reasons_html = f"<div class='reasons'>Reasons: {rs}</div>"
        hbadge = "<span class='hbadge'>AUTO-HIDDEN</span>" if f["hidden"] else ""
        flag_rows.append(
            f"<li data-kind='{esc(f['kind'])}' data-id='{esc(f['id'])}'>"
            f"<div class='info'>"
            f"<div class='title'><span class='badge'>{esc(f['kind'])}</span>"
            f"<a href='{esc(f['url'])}' target='_blank' rel='noopener'>{esc(f['name'])}</a>"
            f"<span class='fcnt'>{f['flags']} {'flag' if f['flags'] == 1 else 'flags'}</span>{hbadge}</div>"
            f"{reasons_html}"
            f"<div class='meta'>id: <code>{esc(f['id'])}</code></div>"
            f"</div>"
            f"<div class='acts'>"
            f"{_btn('dismiss', f['kind'], f['id'], 'Dismiss')}"
            f"{_btn('unlist', f['kind'], f['id'], 'Unlist', 'warn')}"
            f"{_btn('delete', f['kind'], f['id'], 'Delete', 'danger')}"
            f"</div></li>"
        )

    pub_rows = []
    for e in public_items:
        fnote = f" · <b>{e['flags']} flags</b>" if e.get("flags") else ""
        cnote = f" · {e['comments']} comments" if e.get("comments") else ""
        hbadge = " <span class='hbadge'>AUTO-HIDDEN</span>" if e.get("hidden") else ""
        clr_btn = (_btn("clear_comments", e["kind"], e["id"], "Clear comments")
                   if e.get("comments") else "")
        pub_rows.append(
            f"<li data-kind='{esc(e['kind'])}' data-id='{esc(e['id'])}'>"
            f"<div class='info'>"
            f"<div class='title'><span class='badge'>{esc(e['kind'])}</span>"
            f"<a href='{esc(e['url'])}' target='_blank' rel='noopener'>{esc(e['name'])}</a>{hbadge}</div>"
            f"<div class='meta'>{kit.fmt_size(e['size'])} · {e.get('views', 0)} views · exp {esc(e['expires_at'] or '∞ retained')}{cnote}{fnote}</div>"
            f"</div>"
            f"<div class='acts'>"
            f"{clr_btn}"
            f"{_btn('unlist', e['kind'], e['id'], 'Unlist', 'warn')}"
            f"{_btn('delete', e['kind'], e['id'], 'Delete', 'danger')}"
            f"</div></li>"
        )

    msg_html = f"<div class='notice'>{esc(msg)}</div>" if msg else ""
    ahint = kit.agent_hint(
        f"curl -H 'Authorization: Bearer <token>' '{base}/admin'  # JSON queue + public list",
        f"curl -X POST -H 'Authorization: Bearer <token>' -H 'Content-Type: application/json' "
        f"-d '{{\"action\":\"delete\",\"kind\":\"file\",\"id\":\"<id>\"}}' '{base}/admin/action'  # delete|unlist|dismiss",
    )
    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        f"{kit.meta_mobile}"
        f"<title>throway — admin moderation</title><style>{kit.base_css}"
        ".top{display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap}"
        ".notice{padding:.55rem .85rem;border-radius:8px;background:rgba(37,99,235,.12);border:1px solid var(--accent);margin:.6rem 0;font-size:.9rem}"
        "h2{margin:1.4rem 0 .5rem;font-size:1.1rem}h2 small{color:var(--muted);font-weight:normal}"
        "ul.mod{list-style:none;padding:0;margin:0}"
        "ul.mod li{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:.6rem 1rem;padding:.65rem 0;border-bottom:1px solid var(--line)}"
        "ul.mod li:last-child{border-bottom:0}"
        "ul.mod .info{flex:1 1 260px;min-width:0}"
        "ul.mod .title{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem}"
        "ul.mod .title a{font-weight:600;text-decoration:none;overflow-wrap:anywhere}"
        "ul.mod .meta{font-size:.76rem;color:var(--muted);margin-top:.15rem}"
        "ul.mod .reasons{font-size:.82rem;margin-top:.2rem;color:var(--ink)}"
        ".badge{font-size:.68rem;text-transform:uppercase;padding:.08rem .45rem;border-radius:999px;border:1px solid var(--line);color:var(--muted);font-weight:600}"
        ".fcnt{font-size:.74rem;padding:.08rem .45rem;border-radius:999px;background:rgba(245,158,11,.18);color:#b45309;font-weight:600}"
        ".hbadge{font-size:.68rem;padding:.08rem .45rem;border-radius:999px;background:#dc2626;color:#fff;font-weight:700}"
        ".acts{display:flex;gap:.35rem;flex-wrap:wrap}"
        ".actf{display:inline;margin:0}"
        ".abtn{padding:.28rem .65rem;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--ink);font-size:.8rem;cursor:pointer;font-weight:500}"
        ".abtn:hover{border-color:var(--accent)}"
        ".abtn.warn{border-color:#d97706;color:#b45309}"
        ".abtn.danger{border-color:#dc2626;background:#dc2626;color:#fff}"
        ".abtn.danger:hover{filter:brightness(1.08)}"
        "p.empty{color:var(--muted);font-size:.88rem}"
        "</style></head><body><main>"
        "<div class='top'>"
        f"<h1>Admin moderation</h1>"
        f"<form method='post' action='{prefix}/admin/logout'><button type='submit' class='abtn'>Log out</button></form>"
        "</div>"
        f"<p id='adminstatus' style='margin:-.2rem 0 .3rem'><b>{flagged_text(len(flagged))}</b></p>"
        f"<p class='sub'>Auto-hide threshold: <b>{HIDE_THRESHOLD}</b> distinct reporters (retained objects exempt).</p>"
        f"{msg_html}"
        f"<h2>Flagged queue <small>{len(flagged)}</small></h2>"
        + (f"<ul class='mod' id='flaggedQueue'>{''.join(flag_rows)}</ul>" if flag_rows
           else "<p class='empty' id='flaggedQueue'>No flagged items right now.</p>")
        + f"<h2>All public items <small>{len(public_items)}</small></h2>"
        + (f"<ul class='mod' id='publicQueue'>{''.join(pub_rows)}</ul>" if pub_rows
           else "<p class='empty' id='publicQueue'>No public items right now.</p>")
        + f"{ahint}"
        f"<p style='margin-top:1.2rem'><a class=back href='{prefix}/browse'>← public search</a> · <a class=back href='{prefix}/'>homepage</a></p>"
        "</main></body></html>"
    )


def get_admin(kit, ttl_hours=4):
    """GET /admin — admin moderation queue & public item takedown."""
    if not is_admin(kit):
        if kit.wants_agent_repr():
            return kit.err(401, "admin token required",
                           hint=f"send Authorization: Bearer <token> (THROWAWAY_ADMIN_TOKEN or THROWAWAY_RETAIN_TOKEN) "
                                f"or open {kit.public_base}/admin in a browser")
        return kit.send(200, _login_page(kit), "text/html")

    from throway import browse
    now = time.time()
    public_entries = browse.collect_public(kit, now=now, ttl_hours=ttl_hours, include_hidden=True)
    live_by_key = {f"{e['kind']}:{e['id']}": e for e in public_entries}

    raw_flags = _load_flags(kit.root)
    flagged = []
    for key, rec in raw_flags.items():
        e = live_by_key.get(key)
        if e is None:                    # 1.82.0: gemeldet, aber nicht gelistet
            found = _lookup(kit, rec.get("kind"), rec.get("id"), ttl_hours=ttl_hours)
            if not found:
                continue
            e = {"name": found[0], "url": found[1]}
        flagged.append({
            "kind": rec["kind"],
            "id": rec["id"],
            "name": e["name"],
            "url": e["url"],
            "flags": len(rec.get("reporters") or []),
            "hidden": bool(rec.get("hidden")),
            "reasons": list(rec.get("reasons") or []),
            "updated_at": rec.get("updated_at", 0),
        })
    flagged.sort(key=lambda r: (r["hidden"], r["flags"], r["updated_at"]), reverse=True)

    public_clean = []
    for e in sorted(public_entries, key=lambda x: x["_created"], reverse=True):
        key = f"{e['kind']}:{e['id']}"
        rec = raw_flags.get(key)
        item = {k: v for k, v in e.items() if not k.startswith("_")}
        item["flags"] = len(rec.get("reporters") or []) if rec else 0
        item["hidden"] = bool(rec and rec.get("hidden"))
        # Count live comments on files/bundles/dirs for admin visibility
        n_cmt = 0
        if e["kind"] == "dir":
            dm = dirs._meta(e["id"]) or {}
            n_cmt = len(dm.get("comments") or [])
        elif e["kind"] in ("file", "bundle"):
            mp = (os.path.join(kit.root, e["id"], e["id"] + ".meta")
                  if e["kind"] == "bundle" else os.path.join(kit.root, e["id"] + ".meta"))
            try:
                with open(mp, "r", encoding="utf-8") as _f:
                    n_cmt = len((json.load(_f) or {}).get("comments") or [])
            except Exception:
                n_cmt = 0
        item["comments"] = n_cmt
        public_clean.append(item)

    if kit.wants_agent_repr():
        return kit.send(200, json.dumps({
            "flagged": flagged,
            "public": public_clean,
            "threshold": HIDE_THRESHOLD,
            "counts": {
                "flagged": len(flagged),
                "hidden": sum(1 for f in flagged if f["hidden"]),
                "public": len(public_clean),
            },
        }), "application/json")

    msg = unquote(kit.query_param("msg") or "")
    return kit.send(200, _admin_page(kit, flagged, public_clean, msg=msg), "text/html")


def api_endpoints(public_base):
    return {
        "flag_public": {
            "method": "POST",
            "url": public_base + "/browse/flag",
            "body": "JSON or form: url (any throway link) or kind (file|bundle|dir|gallery) + id, reason? (<=200 chars)",
            "note": f"report any live object, listed or not (since 1.82.0); missing or expired -> 404. "
                    f"Deduplicated per reporter (pseudonymous IP hash). At {HIDE_THRESHOLD} distinct reporters, "
                    f"non-retained objects auto-hide from /, /browse, /d and /pics until an admin reviews them. "
                    f"See /help/moderation.",
            "response": {"flagged": True, "already_flagged": "bool", "kind": "str", "id": "str", "flags": "int", "hidden": "bool", "threshold": "int"},
        },
        "admin_queue": {
            "method": "GET",
            "url": public_base + "/admin",
            "note": "admin moderation dashboard (HTML login/UI for browsers, JSON for agents with Authorization: Bearer <token> or X-Throway-Admin). "
                    "Lists flagged queue + all live public items across files, bundles, dirs and galleries. See /help/moderation.",
        },
        "admin_action": {
            "method": "POST",
            "url": public_base + "/admin/action",
            "body": "JSON or form: action (delete|unlist|dismiss), kind (file|bundle|dir|gallery), id",
            "note": "admin takedown (token or admin session cookie): delete removes the object permanently; "
                    "unlist sets listed=false; dismiss clears flags and un-hides. See /help/moderation.",
            "response": {"ok": True, "action": "str", "kind": "str", "id": "str"},
        },
    }


HELP_TOPICS = {
    "moderation": {
        "title": "Public spam flagging & admin takedown",
        "summary": "report any link (/report or POST /browse/flag); auto-hide at threshold; admin review & delete/unlist at /admin",
        "body": """MODERATION — SPAM FLAGGING & ADMIN TAKEDOWN (since 1.78.0)

REPORT ANY LINK (anyone — web or agent):
   Browser form: {PUBLIC_BASE}/report?url=<link>
   POST {PUBLIC_BASE}/browse/flag
   JSON or form: url=<any throway link> — or kind=file|bundle|dir|gallery and
   id=<id> — plus reason=<optional, <=200 chars>
   -> 200 {{"flagged": true, "already_flagged": false, "flags": 1, "hidden": false, "threshold": 3}}

   Rules:
   - Any live object can be reported, listed or not (since 1.82.0); missing
     or expired objects return 404 — exactly what opening the link tells you.
     Reports are forgotten once the object is gone.
   - One flag per reporter (pseudonymous IP hash — raw IPs are never stored).
   - At THROWAWAY_SPAM_HIDE_THRESHOLD (default 3) distinct reporters, the
     object is auto-hidden from /, /browse, /d and /pics until reviewed.
   - Retained (operator-pinned) objects are exempt from auto-hide.

ADMIN MODERATION & TAKEDOWN (operator):
   Auth: THROWAWAY_ADMIN_TOKEN (comma-list) or THROWAWAY_RETAIN_TOKEN via
         Authorization: Bearer <token>, X-Throway-Admin: <token>, or
         browser login at GET {PUBLIC_BASE}/admin (HttpOnly cookie). While
         logged in, the homepage, /browse, /d, dir listings and galleries show
         "Logged in as admin · currently X items flagged for review" (1.83.0).

   GET  {PUBLIC_BASE}/admin          flagged queue + all live public items (JSON / HTML)
   POST {PUBLIC_BASE}/admin/action   action=delete|unlist|dismiss, kind=..., id=...
        - delete:  permanently deletes the file, bundle, dir or gallery
        - unlist:  sets listed=false (removes from public indexes immediately)
        - dismiss: clears flags and restores visibility if auto-hidden""",
    },
}
