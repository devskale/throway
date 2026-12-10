"""comments — element-gebundene Kommentare pro Dir (Issue comments-modul).

Ein Review-Dokument auf throway (visualize-Seite, Spec, Report) soll der
Mensch im Browser kommentieren können — an einem Block gepinnt — und der
Agent liest die Kommentare strukturell zurück und baut um. Gästebuch-
Widgets (giscus & Co.) sind Fließtext und nicht element-gebunden; das hier
ist ein Datenvertrag: jeder Kommentar trägt ein `target` (CSS-Selector
oder freier Anker), unter dem der Client ihn als Pin anzeigt.

Speicher: die Kommentare leben IM DIR-MANIFEST (meta["comments"]), nicht
als Datei — sie tauchen nicht im Listing auf, reisen mit dem Dir (Expiry,
Retention, Show-Dir, Delete) und `GET /d/<key>` kann sie zählen. Es gibt
keinen eigenen Namespace und keinen eigenen Pool.

Interface (das alles, was store.py wissen muss):

    get(kit, key, query)          GET    /d/<key>/comments
    post(kit, key)                POST   /d/<key>/comments            (JSON body)
    patch(kit, key, cid)          PATCH  /d/<key>/comments/<id>       (JSON body)
    delete(kit, key, cid)         DELETE /d/<key>/comments/<id>
    counts(meta)                  (total, open) für dirs.response()
    api_endpoints(base)           /api-Einträge
    HELP_TOPICS                   /help/comments

Wer kommentieren darf: auf einem offenen Dir jeder mit der URL — das IST
der Zweck eines geteilten Review-Dokuments. Ein Dir-Write-Token schützt
die Dateien, nicht die Kommentare: POST bleibt offen, PATCH/DELETE
(Abarbeiten/Entfernen) verlangen den Token wie jeder andere Dir-Write.
Retained-Dirs ohne `open` brauchen für alle drei Schreibwege das Retain-
Token (siehe _guard).

Grenzen (env-tunable, THROWAWAY_COMMENT_*): Text ≤ 2000 Zeichen, Autor
≤ 40, ≤ 200 pro Dir, 20 s Cooldown pro IP+Dir. ETag über der kanonischen
JSON-Liste; If-Match auf POST → 412 bei Race (Client lädt neu und merged).
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import time

from throway import dirs as _dirs
from throway import retain as _retain
from throway import storage as _storage


def _env_int(name, default):
    """Env-Int mit Fallback auf den Default (wie dirs._env_int)."""
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


MAX_TEXT = _env_int("THROWAWAY_COMMENT_MAX_TEXT", 2000)     # Zeichen pro Kommentar
MAX_AUTHOR = _env_int("THROWAWAY_COMMENT_MAX_AUTHOR", 40)   # Zeichen im Namen
MAX_PER_DIR = _env_int("THROWAWAY_COMMENT_MAX_PER_DIR", 200)
COOLDOWN = _env_int("THROWAWAY_COMMENT_COOLDOWN", 20)       # Sekunden pro IP+Dir (0 = aus)

STATUSES = ("open", "done")
_LOCK = _storage.lock_for("comments")   # Mechanik im storage-Modul (1.52.0)

# Anker-Zeichenvorrat: Buchstaben, Ziffern, - _ : . # [ ] = > ~ * , Leerzeichen.
# Das deckt CSS-Selektoren (#id, .cls > [data-x=y], td:nth-child) und freie
# Anker (kpi-uptime, Abschnitt 2) ab; verbietet Steuerzeichen, Winkelklammern
# und Quoting — ein target wird nie als HTML gerendert, aber der Client
# setzt ihn in querySelector, also bleibt er hier sauber.
_TARGET_RE = re.compile(r"^[A-Za-z0-9 #_.:\[\]=>~*(),'\"+%()-]{1,120}$")

_RECENT = {}   # (ip, key) -> letzter POST-Zeitpunkt — Cooldown, prozesslokal


# --- storage helpers -------------------------------------------------------

def _canon(comments):
    """Kanonisches JSON der Liste — die ETag-Grundlage. Sortiert nach
    creation, damit ein gleiches Set immer dasselbe ETag ergibt."""
    return json.dumps(sorted(comments, key=lambda c: c["created"]),
                      sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _etag(comments):
    return '"' + hashlib.sha256(_canon(comments).encode("utf-8")).hexdigest()[:32] + '"'


def counts(meta):
    """(total, open) für dirs.response() — meta darf None sein."""
    cs = (meta or {}).get("comments") or []
    return len(cs), sum(1 for c in cs if c.get("status") == "open")


def _load(kit, key):
    """(meta, dirpath) eines lebenden Dirs oder None — der Anrufer hat
    dann bereits geantwortet (404 / expired)."""
    m = _dirs._meta(key)
    now = time.time()
    if not m or m.get("type") != "dir":
        kit.err(404, "not found",
                hint=f"comments live on a dir: create one with POST {kit.public_base}/?dir=1&name=<name> "
                     f"— see {kit.public_base}/help/dirs")
        return None
    if kit.meta_expired(m, now):
        import shutil
        shutil.rmtree(_dirs._path(key), ignore_errors=True)
        kit.gone("expired")
        return None
    return m, _dirs._path(key)


def _guard(kit, key, meta, mutate):
    """Schreib-Guard. mutate=False (POST): jeder darf kommentieren, außer
    auf retained Dirs ohne `open` — dort verlangt das Retain-Modul sein
    Token für jeden Write. mutate=True (PATCH/DELETE): der normale Dir-
    Write-Guard (Token, falls das Dir einen hat). None = erlaubt."""
    if mutate:
        denied = _dirs._write_denied(kit, key)
    elif meta.get("retain") and not meta.get("open"):
        denied = kit.retain_write_denied(meta)
    else:
        denied = None
    if denied:
        kit.send(denied[0], json.dumps(denied[1]), "application/json")
        return denied
    return None


def _save(kit, key, meta):
    """Meta mit neuen Kommentaren schreiben: Expiry sliden, History-
    Eintrag, Pool-Eviction — derselbe Weg wie ein Datei-Edit."""
    now = time.time()
    _dirs._touch(meta, now)
    kit.atomic_json(_dirs._meta_path(key), meta)
    total, open_ = counts(meta)
    _dirs._append_history(kit, key, {"ts": now, "file": "comments", "action": "comment",
                                     "total": total, "open": open_})
    kit.evict_pool()


@_storage.locked("comments")
def _add(kit, key, meta, comment):
    meta.setdefault("comments", []).append(comment)
    _save(kit, key, meta)


def _find(meta, cid):
    for c in meta.get("comments") or []:
        if c.get("id") == cid:
            return c
    return None


def _payload(kit, key, meta, status=200, extra=None):
    """Die Antwort: Liste + Zähler + ETag. Immer 200, auch bei leer."""
    cs = meta.get("comments") or []
    body = {"id": key, "comments": cs, "total": len(cs), "open": sum(1 for c in cs if c["status"] == "open")}
    hdrs = {"ETag": _etag(cs),
            "Link": f'<{kit.public_base}/help/comments>; rel="help"'}
    if extra:
        hdrs.update(extra.get("_hdrs", {}))
        body.update({k: v for k, v in extra.items() if not k.startswith("_")})
    return kit.send(status, json.dumps(body), "application/json", hdrs)


# --- HTTP interface --------------------------------------------------------

def get(kit, key, query):
    """GET /d/<key>/comments — die Liste (JSON, mit ETag)."""
    loaded = _load(kit, key)
    if not loaded:
        return
    meta, _ = loaded
    cs = meta.get("comments") or []
    im = (kit.header("If-None-Match") or "").strip()
    if im and _etag_in(im, _etag(cs)):
        return kit.send(304, b"", "application/json", {"ETag": _etag(cs)})
    return _payload(kit, key, meta)


def post(kit, key):
    """POST /d/<key>/comments — {target, text, author?} → 201."""
    loaded = _load(kit, key)
    if not loaded:
        return
    meta, _ = loaded
    if _guard(kit, key, meta, mutate=False):
        return
    cs = meta.get("comments") or []
    if kit.header("If-Match"):
        cur = _etag(cs)
        im = kit.header("If-Match").strip()
        if im != "*" and not _etag_in(im, cur):
            return kit.err(412, "precondition failed: the comments changed since you read them",
                           hint="GET the comments again (ETag header), merge, retry with the new If-Match — see /help/comments",
                           fields={"current_etag": cur})
    if len(cs) >= MAX_PER_DIR:
        return kit.err(413, f"too many comments (max {MAX_PER_DIR} per dir)")
    ip = kit.client_ip()
    if COOLDOWN:
        last = _RECENT.get((ip, key))
        if last is not None and time.time() - last < COOLDOWN:
            wait = int(COOLDOWN - (time.time() - last)) + 1
            return kit.err(429, "rate limited: one comment per "
                                f"{COOLDOWN}s per dir", retry_after=wait,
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
    if len(text) > MAX_TEXT:
        return kit.err(413, f"comment too long (max {MAX_TEXT} chars)")
    if len(author) > MAX_AUTHOR:
        return kit.err(413, f"author too long (max {MAX_AUTHOR} chars)")
    if not target or not _TARGET_RE.match(target):
        return kit.err(400, "invalid target: a CSS selector or free anchor, 1-120 chars "
                            "([A-Za-z0-9 #_.:\\[\\]=~*>,'\"()%-])",
                       hint='e.g. "#kpi-uptime" or "section-2" — the client pins the comment there')
    comment = {"id": secrets.token_hex(4), "target": target, "text": text, "author": author,
               "status": "open", "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    _add(kit, key, meta, comment)
    _RECENT[(ip, key)] = time.time()
    return _payload(kit, key, meta, status=201,
                    extra={"created_id": comment["id"],
                           "_hdrs": {"Location": f"{kit.public_base}/d/{key}/comments/{comment['id']}"}})


def _etag_in(header_value, etag):
    """Steht das ETag in einer If-(None-)Match-Liste? Vergleicht
    constant-time pro Kandidat; W/-Präfixe (weak) werden gezogen."""
    for part in header_value.split(","):
        p = part.strip()
        if p.startswith("W/"):
            p = p[2:]
        if hmac.compare_digest(p, etag):
            return True
    return False


def patch(kit, key, cid):
    """PATCH /d/<key>/comments/<id> — {status: open|done}."""
    loaded = _load(kit, key)
    if not loaded:
        return
    meta, _ = loaded
    if _guard(kit, key, meta, mutate=True):
        return
    bad = set(kit.query_keys()) - {"write", "token", "_"}
    if bad:
        return kit.err(400, "unknown flag(s): " + ", ".join(sorted(bad)),
                       hint="PATCH knows status in the body only — see /help/comments")
    ctype = (kit.content_type or "").partition(";")[0].strip().lower()
    data = kit.read_body()
    if data is None:
        return kit.err(411, "length required")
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
                       hint=f"GET {kit.public_base}/d/{key}/comments lists the ids")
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
    _save(kit, key, meta)
    return _payload(kit, key, meta)


def delete(kit, key, cid):
    """DELETE /d/<key>/comments/<id>."""
    loaded = _load(kit, key)
    if not loaded:
        return
    meta, _ = loaded
    if _guard(kit, key, meta, mutate=True):
        return
    cs = meta.get("comments") or []
    c = _find(meta, cid)
    if not c:
        return kit.err(404,   "comment not found",
                       hint=f"GET {kit.public_base}/d/{key}/comments lists the ids")
    cs.remove(c)
    _save(kit, key, meta)
    return _payload(kit, key, meta)


# --- contract surfaces -----------------------------------------------------

def api_endpoints(store_base):
    """Entries for the /api contract. store_base = PUBLIC_BASE."""
    return {
        "comments_list": {
            "method": "GET",
            "url": store_base + "/d/<key>/comments",
            "note": "element-bound comments of a dir: every comment carries a "
                    "`target` (CSS selector or free anchor) the client pins it to. "
                    "Always 200 with comments: [] on a live dir without comments; "
                    "strong ETag over the list (If-None-Match → 304).",
            "response": {"id": "str", "comments": [{"id": "str", "target": "str", "text": "str",
                                                    "author": "str", "status": "open|done", "created": "ISO-8601"}],
                         "total": "int", "open": "int"},
        },
        "comments_add": {
            "method": "POST",
            "url": store_base + "/d/<key>/comments",
            "body": 'JSON {"target": "#sel|anchor", "text": "...", "author": "optional"}',
            "note": f"add a comment (201). Anyone with the dir URL may comment — on write-"
                    f"token dirs too (that is the point of a shared review doc). Limits: "
                    f"text <= {MAX_TEXT} chars, author <= {MAX_AUTHOR}, {MAX_PER_DIR} per dir, "
                    f"{COOLDOWN}s per IP and dir (429 + Retry-After). If-Match = the ETag you "
                    f"read → 412 on a lost race. Slides the dir lifetime like an edit.",
            "response": {"comments": "list (updated)", "total": "int", "open": "int", "created_id": "str"},
        },
        "comments_status": {
            "method": "PATCH",
            "url": store_base + "/d/<key>/comments/<id>",
            "body": 'JSON {"status": "open|done"}',
            "note": "mark a comment done (the agent acks it) or reopen it. Text is "
                    "immutable — delete and re-comment. Dir write-token rules apply "
                    "as for file edits (PATCH/DELETE need the token when the dir has one).",
        },
        "comments_delete": {
            "method": "DELETE",
            "url": store_base + "/d/<key>/comments/<id>",
            "note": "remove one comment. Dir write-token rules apply.",
        },
    }


HELP_TOPICS = {
    "comments": {
        "title": "Comments (element-bound, per dir)",
        "summary": "Pin a comment to a block of a shared page; the agent reads them back and acts",
        # Plain string: {PUBLIC_BASE} and the CMT_* limits are substituted by
        # store._render_help_body via contract.limits() — one home for the numbers.
        "body": """COMMENTS — element-bound comments per dir (since 1.66.0)

A shared page on throway (a review doc, a spec, a visualize page) can be
commented in the browser — pinned to a block — and an agent reads the
comments back as data and rebuilds the page in place. Every comment has
a `target`: a CSS selector ("#kpi-uptime") or a free anchor ("section-2")
that the client resolves to a pin.

   GET    {PUBLIC_BASE}/d/<key>/comments           list (JSON; always 200 on a live dir)
   POST   {PUBLIC_BASE}/d/<key>/comments           add — JSON body: target, text, author? (optional)
   PATCH  {PUBLIC_BASE}/d/<key>/comments/<id>      JSON body: status = open | done  (ack / reopen)
   DELETE {PUBLIC_BASE}/d/<key>/comments/<id>      remove

   GET carries a strong ETag over the list; If-None-Match -> 304. POST with
   If-Match: <etag> -> 412 when someone commented in between (current_etag in
   the body) — GET again, merge, retry.
   Comments live in the dir manifest, not as a file: they never show up in
   the listing, travel with the dir (expiry, retention, delete) and are
   counted in GET /d/<key> (comments_total / comments_open).

THE CLIENT (since 1.69.0) — one tag makes a page in a dir commentable
   <script src="{PUBLIC_BASE}/assets/comments.js" defer></script>
   Put it into any HTML file of a dir. The script finds its endpoint from the
   page's own address, loads its stylesheet ({PUBLIC_BASE}/assets/comments.css)
   and does nothing outside /d/<key>/. In the browser: the cursor is the
   marker, a click pins a comment and opens a small composer right there
   (Enter sends, Esc discards), a drag frames an area; the list sits behind
   the "Comments" button. No name field — a name is opt-in.
   Targets it writes: "<block> [<css path>] xywh=x%,y%[,w%,h%]" — <block> is
   the nearest [data-cmt] id (set stable ones; without any the client
   annotates sections/cards/figures/tables itself), the rest a W3C-style
   refinement in percent of that element's box.

WHO MAY WRITE
   POST: everyone with the URL — on write-token dirs too. Commenting is the
   point of a shared review doc; the token protects the files, not the
   comments. Retained dirs without `open` require the retain token for POST.
   PATCH/DELETE: the dir's write-token rules (like a file edit). The agent
   acks with PATCH; whoever holds the write token may also remove.

LIMITS (env THROWAWAY_COMMENT_*)
   text <= {CMT_MAX_TEXT} chars, author <= {CMT_MAX_AUTHOR} chars, {CMT_MAX_PER_DIR} per dir,
   {CMT_COOLDOWN}s cooldown per IP and dir (429 + Retry-After; 0 disables).

   GET {PUBLIC_BASE}/d/<key>  -> comments_total, comments_open (in the JSON listing)""",
    },
}
