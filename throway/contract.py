"""Contract als Daten — eine Quelle für Limits und Error-Codes (1.53.0).

Review candidate 5, pragmatic slice (Q1b): the FULL vision (one structure
rendering HELP prose AND /api AND API.md) is a wrong seam — HELP is a
tutorial register, /api a machine register, ~80% different content. What
IS one truth, today split across hand-kept surfaces, is thinner:

- the LIVE VALUES (4h, 14d, 5 MB, pools, rate limits...) — already
  substituted into HELP bodies and live in /api metadata, but HARDCODED
  in /api note strings and in API.md (which no validator reads)
- the ERROR TABLE — ASCII copy in HELP, absent from /api

This module is that thin truth as data, with one renderer per surface.
Agent COPY stays in HELP (recorded rule: HELP is the single source for
agent copy) — this extends, not contradicts: the numbers have one home.

Interface:
    limits()                every live value (store/pics config stays the
                            source of truth; this is the one mapping)
    errors()                the stable error codes as data (copies)
    errors_payload(lim)     /api block: {code: {http, meaning, retry}}
    render_errors_help(lim) the HELP "errors" topic body (byte-stable)
    substitute(text, lim)   placeholder substitution that leaves unknown
                            placeholders (and literal braces) untouched —
                            safe to run over any note string
    dump_lines(spec)        /api as JSON, one endpoint per line
"""

import json

from throway import config


def limits():
    """Alle Live-Werte als Substitutionsmap. Late-import: store.py holds
    the config this reads (and imports this module first) — calling this
    at store-import time works because config precedes HELP there."""
    import store
    from throway import comments, dirs, pics, media
    return {
        "PUBLIC_BASE": store.PUBLIC_BASE,
        "TTL_HOURS": store.TTL_HOURS,
        "TTL_MAX_D": config.FILE_ACCOUNT_MAX_TTL // 86400,
        "DIR_DEFAULT_D": dirs.DEFAULT_AGE // 86400,
        # 1.99.9: with their unit, for texts
        "FILE_MIN": config.short(config.FILE_MIN_TTL), "FILE_ANON": config.short(config.FILE_MAX_TTL),
        "FILE_MAX": config.short(config.FILE_ACCOUNT_MAX_TTL), "DIR_MIN": config.short(dirs.MIN_AGE),
        "DIR_DEFAULT": config.short(dirs.DEFAULT_AGE), "DIR_MAX": config.short(dirs.MAX_AGE), "DIR_TOTAL": config.span(dirs.ABS_MAX),
        "PUBLIC_POOL_H": media.human(config.PUBLIC_POOL), "LINKS_MAX": config.LINKS_MAX, "VIEWS_MAX": config.VIEWS_MAX, "MAIL_LINK": config.span(config.MAIL_LINK_TTL),
        "MAX_FILE_MB": store.MAX_FILE // (1024 * 1024),
        "POOL_MB": store.THROW_POOL_SIZE // (1024 * 1024),
        "RATE_LIMIT": store.RATE_LIMIT,
        "HISTORY_LIMIT": store.HISTORY_LIMIT,
        "PICS_DAYS": pics.PICS_TTL // 86400,
        "PICS_GB": pics.PICS_POOL // 1024**3,
        "PICS_MAX_FILE_MB": pics.PICS_MAX_FILE // 1024**2,
        "PICS_RETRY_AFTER": pics.PICS_RETRY_AFTER,
        "PICS_EDGE": pics.PICS_EDGE,
        "PICS_QUALITY": pics.PICS_QUALITY,
        # 1.73.0/1.75.0: Medien-Ringe (throway/media.py) — Budgets + Kappen, Bytes + menschenlesbar
        "VIDEO_POOL_BYTES": media.VIDEO_POOL,
        "VIDEO_POOL_H": media.human(media.VIDEO_POOL),
        "AUDIO_POOL_BYTES": media.AUDIO_POOL,
        "AUDIO_POOL_H": media.human(media.AUDIO_POOL),
        "AUDIO_MAX_FILE_BYTES": media.AUDIO_MAX_FILE,
        "AUDIO_MAX_FILE_MB": media.AUDIO_MAX_FILE // (1024 * 1024),
        # 1.66.0 / 1.79.0: Kommentare (throway.comments — privat + public Limits)
        "CMT_MAX_TEXT": comments.MAX_TEXT,
        "CMT_MAX_AUTHOR": comments.MAX_AUTHOR,
        "CMT_MAX_PER_DIR": comments.MAX_PER_DIR,
        "CMT_COOLDOWN": comments.COOLDOWN,
        "CMT_PUB_MAX_TEXT": comments.PUBLIC_MAX_TEXT,
        "CMT_PUB_MAX_PER_OBJ": comments.PUBLIC_MAX_PER_OBJ,
        "CMT_PUB_COOLDOWN": comments.PUBLIC_COOLDOWN,
    }


# Die stabilen Error-Codes als Daten (Bedeutung + Retry-Strategie sind
# Contract, kein Prosa-Register). Placeholder in `meaning` werden von den
# Renderern mit limits() substituiert.
_ERRORS = (
    {"code": "bad_request", "http": 400, "meaning": "invalid input (name, flags, combinations)", "retry": "fix the request, do not retry"},
    {"code": "write_denied", "http": 401, "meaning": "write/retain token missing or wrong", "retry": "folder with write=1: X-Throway-Write header or ?write=; retained object: Authorization: Bearer; then retry"},
    {"code": "forbidden", "http": 403, "meaning": "action not allowed on this object", "retry": "do not retry"},
    {"code": "not_found", "http": 404, "meaning": "id/name unknown, expired or deleted", "retry": "do not retry with the same id"},
    {"code": "length_required", "http": 411, "meaning": "no Content-Length on a bodied request", "retry": "send Content-Length, then retry"},
    {"code": "precondition_failed", "http": 412, "meaning": "If-Match did not match — the file changed since you read it (ETag)", "retry": "GET again (ETag header), merge, retry with the new If-Match"},
    {"code": "too_large", "http": 413, "meaning": "file > {MAX_FILE_MB}MB (pics: {PICS_MAX_FILE_MB}MB)", "retry": "do not retry unchanged"},
    {"code": "rate_limited", "http": 429, "meaning": "too many requests ({RATE_LIMIT}/min/IP)", "retry": "WAIT: `Retry-After` header (seconds) + `retry_after` field; then retry unchanged"},
    {"code": "pool_full", "http": 507, "meaning": "pics pool exhausted", "retry": "WAIT: `Retry-After` ({PICS_RETRY_AFTER}s); admin must delete or wait for expiry"},
    {"code": "unsupported", "http": 501, "meaning": "method/encoding not supported", "retry": "do not retry"},
)


def errors():
    """The stable error codes as data (list of copies, in table order)."""
    return [dict(e) for e in _ERRORS]


def errors_payload(lim):
    """/api-Block (additiv): {code: {http, meaning, retry}} — meanings
    und retry-Texte live-substituiert. Old agents reading only what they
    know stay unaffected."""
    return {e["code"]: {"http": e["http"],
                        "meaning": substitute(e["meaning"], lim),
                        "retry": substitute(e["retry"], lim)}
            for e in _ERRORS}


def render_errors_help(lim):
    """HELP-'errors'-Topic-Body aus den Daten. Spalten jetzt einheitlich
    generiert — die Handfassung hatte zwei schiefe Zeilen (413/429),
    Inhalt und Worte sind unveraendert."""
    lines = [
        "ERRORS + RETRY STRATEGY",
        "Every error response is JSON with an `error` message and a stable `code`:",
        "",
    ]
    for e in _ERRORS:
        lines.append("  {http} {code:<19}{meaning:<42} -> {retry}".format(
            http=e["http"], code=e["code"],
            meaning=substitute(e["meaning"], lim),
            retry=substitute(e["retry"], lim)))
    lines += [
        "",
        'Retry rule of thumb: only 429/507 are "later again" — every other code',
        "means the request itself is wrong; a retry loop must not resend it.",
    ]
    return "\n".join(lines)


class _Keep(dict):
    """format_map-Mapping: bekannte Platzhalter einsetzen, unbekannte
    (und damit auch Literal-Braces wie {ts,file,action}) unverändert
    lassen — substituieren ohne zu zerstören."""
    def __missing__(self, key):
        return "{" + key + "}"


def substitute(text, lim):
    """Placeholders ersetzen, alles Unbekannte bleibt stehen."""
    return text.format_map(_Keep(lim))


def dump_lines(spec):
    """1.99.21: the /api JSON with one line per limit, error and endpoint —
    a third smaller than indent=2, and `curl …/api | grep '"upload"'` works."""
    def one(v):
        return json.dumps(v, ensure_ascii=False)
    out = []
    for k, v in spec.items():
        if k in ("endpoints", "errors"):
            rows = ",\n".join(f"{one(name)}: {one(entry)}" for name, entry in v.items())
            out.append(f"{one(k)}: {{\n{rows}\n}}")
        else:
            out.append(f"{one(k)}: {one(v)}")
    return "{\n" + ",\n".join(out) + "\n}\n"
