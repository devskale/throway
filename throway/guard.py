"""guard — Abuse & XSS hardening for user-uploaded throway content (1.70.0).

Pure stdlib module with a narrow interface owned here:
  - security_headers(ctype, scope="single") -> dict of response headers
    (Referrer-Policy + Content-Security-Policy for inline HTML and SVG)
  - check_html_abuse(data, ctype, authenticated=False) -> reason str or None
    (blocks anonymous phishing/Quishing HTML uploads: password fields,
    external form actions, external meta-refresh, obfuscated redirects)
  - link_doc(target) -> bytes
    (click-through interstitial for ?link=1 instead of silent meta-refresh)
  - mark_renderable(meta, authenticated, force=False) / renderable(meta)
    (1.71.0: HTML opens as a page only with identity — "identity implies
    renderable"; anonymous HTML is delivered as a download)

Env override: THROWAWAY_HTML_GUARD=0 disables the anonymous HTML content
guard (headers and interstitial stay active).
THROWAWAY_HTML_RENDER_AUTH=0 disables the render gate the same way.
"""
import html as _html
import os
import re
from urllib.parse import urlparse

_HTML_TYPES = frozenset(("text/html", "application/xhtml+xml"))
_SVG_TYPES = frozenset(("image/svg+xml", "application/svg+xml"))

# High-precision phishing / Quishing patterns (zero false positives on
# visualize reports, charts, diagrams, or normal demos).
_RE_PASSWORD_INPUT = re.compile(
    r"<input\b[^>]*\btype\s*=\s*['\"]?password\b", re.I)
_RE_EXT_FORM = re.compile(
    r"<form\b[^>]*\baction\s*=\s*['\"]?https?://", re.I)
_RE_EXT_META_REFRESH = re.compile(
    r"<meta\b[^>]*http-equiv\s*=\s*['\"]?refresh\b[^>]*url\s*=\s*['\"]?https?://",
    re.I)
_RE_EXT_META_REFRESH_REV = re.compile(
    r"<meta\b[^>]*content\s*=\s*['\"][^'\"]*url\s*=\s*https?://[^'\"]*['\"][^>]*http-equiv\s*=\s*['\"]?refresh\b",
    re.I)
_RE_OBFUSCATED_CALL = re.compile(r"\b(?:atob|unescape)\s*\(", re.I)
_RE_OBFUSCATED_SINK = re.compile(
    r"\b(?:location|document\.write|innerHTML|eval\s*\()", re.I)
_RE_TINY_JS_REDIRECT = re.compile(
    r"(?:window\.)?location(?:\.(?:href|replace|assign))?\s*(?:=|\()\s*['\"]https?://",
    re.I)


def _base_ctype(ctype):
    return (ctype or "").split(";", 1)[0].strip().lower()


def _is_xml(ct):
    """XML a browser opens as a document: XHTML-namespaced <script> would run."""
    return ct in ("text/xml", "application/xml", "text/xsl") or ct.endswith("+xml")


def security_headers(ctype, scope="single", identity=True):
    """Response headers for user-served files (inline or attachment).

    - Single files & bundles (`text/html`): sandboxed into an opaque origin
      (no access to skale.dev cookies/localStorage/APIs), forms blocked,
      framing blocked, scripts + popups kept for visualize/interactive pages.
    - Dir HTML (`/d/<key>/<file>`): keeps same-origin for comments.js while
      blocking external form actions and cross-origin framing.
      Only with identity (1.82.0): anonymous dir HTML gets the opaque origin
      too; comments.js then reaches its API through CORS.
    - SVG and any other XML: strict sandbox, zero script execution.
    """
    ct = _base_ctype(ctype)
    hdrs = {"Referrer-Policy": "no-referrer"}
    if ct in _SVG_TYPES or (_is_xml(ct) and ct not in _HTML_TYPES):
        hdrs["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'unsafe-inline'; sandbox"
        )
    elif ct in _HTML_TYPES:
        if scope == "dir" and identity:
            hdrs["Content-Security-Policy"] = (
                "form-action 'self'; frame-ancestors 'self'"
            )
        elif scope == "dir":
            # allow-modals: comments.js asks before it deletes
            hdrs["Content-Security-Policy"] = (
                "sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox allow-modals; "
                "form-action 'none'; frame-ancestors 'none'"
            )
        else:
            hdrs["Content-Security-Policy"] = (
                "sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox; "
                "form-action 'none'; frame-ancestors 'none'"
            )
    return hdrs


# --- 1.71.0: HTML rendert nur mit Identitaet --------------------------------
# Ein anonymer HTML-Upload ist eine Datei, keine Seite: ohne "renderable" im
# Manifest liefern alle Serve-Pfade attachment statt inline. "Identity implies
# renderable" (Retain-Token oder Account-Session) ist das Gegenstueck zu
# "write implies retention"; servergenerierte Dokumente (Link-Interstitial)
# setzen das Flag selbst. THROWAWAY_HTML_RENDER_AUTH=0 schaltet das Gate ab
# (Header, Guard und Interstitial bleiben aktiv).

RENDER_HINT = ("HTML opens as a page only with identity: retain token "
               "(Authorization: Bearer) or account session — anonymous HTML "
               "is delivered as a download; see /help/rendering")


def render_gate():
    """True when HTML without identity is delivered as a download."""
    return os.environ.get("THROWAWAY_HTML_RENDER_AUTH", "1").strip() != "0"


def is_document_html(ctype):
    """text/html or application/xhtml+xml — the types a browser opens as a page."""
    return _base_ctype(ctype) in _HTML_TYPES


def mark_renderable(meta, authenticated, force=False):
    """Record identity on a manifest: a create or write WITH identity makes
    its HTML renderable; force=True for server-generated documents."""
    if meta is not None and (authenticated or force):
        meta["renderable"] = True
        if authenticated:
            meta.pop("generated", None)
        else:
            meta["generated"] = True     # trusted only while the server's bytes stand
    return meta


def has_identity(meta):
    """Was this object created or written with identity (or by the server)?"""
    return bool((meta or {}).get("renderable"))


def needs_warning(meta):
    """1.82.0: the gate is off, so anonymous HTML opens as a page — browsers
    get the warning page (throway/warnpage.py) in front of it."""
    return not render_gate() and not has_identity(meta)


WARN_HINT = ("anonymous HTML opens behind a warning page in browsers; upload with a "
             "retain token or account session to skip it — see /help/rendering")


def response_fields(meta, has_html):
    """The rendering facts every upload/listing response carries."""
    out = {"renderable": renderable(meta)}
    if has_html and not out["renderable"]:
        out["render_hint"] = RENDER_HINT
    elif has_html and needs_warning(meta):
        out["warning_page"] = True
        out["render_hint"] = WARN_HINT
    return out


def renderable(meta):
    """Serving decision: may this object's HTML open as a page?"""
    return (not render_gate()) or bool((meta or {}).get("renderable"))


def check_html_abuse(data, ctype, authenticated=False):
    """Return a short reason string if an unauthenticated HTML upload looks
    like a phishing page or Quishing redirector; None when clean."""
    if authenticated:
        return None
    if os.environ.get("THROWAWAY_HTML_GUARD", "1").strip() == "0":
        return None
    if _base_ctype(ctype) not in _HTML_TYPES:
        return None
    if not data:
        return None
    text = data.decode("utf-8", errors="ignore")
    if _RE_PASSWORD_INPUT.search(text):
        return "anonymous HTML uploads may not contain password inputs"
    if _RE_EXT_FORM.search(text):
        return "anonymous HTML uploads may not submit forms to external URLs"
    if _RE_EXT_META_REFRESH.search(text) or _RE_EXT_META_REFRESH_REV.search(text):
        return "anonymous HTML uploads may not auto-redirect via meta refresh"
    if _RE_OBFUSCATED_CALL.search(text) and _RE_OBFUSCATED_SINK.search(text):
        return "anonymous HTML uploads may not use obfuscated script redirects/eval"
    if len(data) <= 4096 and _RE_TINY_JS_REDIRECT.search(text):
        return "anonymous HTML uploads may not auto-redirect to external URLs"
    return None


def link_doc(target):
    """Click-through interstitial HTML document for ?link=1 uploads.

    Deliberately does NOT auto-redirect (no meta-refresh / JS redirect) so
    throway cannot be abused as an open redirector for phishing campaigns.
    """
    esc = _html.escape(target, quote=True)
    host = _html.escape(urlparse(target).netloc or target, quote=True)
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>External link — {host}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;max-width:34rem;"
        "margin:4rem auto;padding:0 1.25rem;color:#111827;line-height:1.5}"
        "h1{font-size:1.15rem;margin:0 0 .5rem}"
        ".url{background:#f3f4f6;border:1px solid #e5e7eb;border-radius:8px;"
        "padding:.75rem 1rem;word-break:break-all;font-family:ui-monospace,monospace;"
        "font-size:.88rem;margin:1rem 0}"
        "a.btn{display:inline-block;background:#2563eb;color:#fff;text-decoration:none;"
        "padding:.6rem 1.1rem;border-radius:8px;font-weight:600}"
        "p.note{color:#6b7280;font-size:.85rem;margin-top:1rem}"
        "</style></head><body>"
        f"<h1>Shared external link ({host})</h1>"
        "<p>This link was shared via throway. Verify the destination before continuing:</p>"
        f"<div class=\"url\">{esc}</div>"
        f"<p><a class=\"btn\" href=\"{esc}\" rel=\"noopener noreferrer\">Continue to {host} &rarr;</a></p>"
        "<p class=\"note\">Automatic redirects are disabled to protect against phishing.</p>"
        "</body></html>"
    ).encode("utf-8")


HELP_TOPICS = {
    "rendering": {
        "title": "HTML pages vs. downloads (identity-gated)",
        "summary": "HTML opens as a page only for objects created or written with identity (retain token or account session); anonymous HTML is delivered as a download",
        "body": """HTML RENDERING — IDENTITY-GATED (since 1.71.0)

throway serves user-uploaded HTML as a PAGE only when the object is
renderable. Everything else is a download (Content-Disposition:
attachment): useful as a file, useless as a phishing page.

  curl -X POST --data-binary @page.html "{PUBLIC_BASE}/?name=page.html" \\
       -H "Authorization: Bearer <token>"

How an object becomes renderable:
- created or written with a retain token (Authorization: Bearer / ?token=)
  or with an account session (X-Throway-Session / Bearer session token,
  see /help/account) — identity implies renderable, like write implies
  retention;
- POST {PUBLIC_BASE}/<id>?render=1 (token or session) flips an EXISTING
  file or bundle; POST {PUBLIC_BASE}/d/<key>?render=1 flips a dir.
  Idempotent. Anonymous callers get 401 write_denied;
- server-generated documents (?link=1 interstitial) are always renderable.

Responses carry "renderable": true or false — the effective fact: what
the URL does now. Dirs: the flag lives on the dir and covers its files; an
authenticated write anywhere in the dir (add, PUT, PATCH) makes it
renderable. Anonymous writes never remove the flag.

Non-HTML content is unaffected (images, text, PDF, CSS/JS stay inline as
before). The anonymous phishing guard (403) applies independently BEFORE
storing.

WARNING PAGE (since 1.82.0) — when the operator has switched the gate off
("html_render_auth": false in /api), anonymous HTML opens as a page, but a
browser sees a warning page first: anonymous upload, not checked, no
passwords. "Continue" is remembered per link for 7 days. Agents, fetch(),
?download=1 and HTML uploaded with identity never see it; upload responses
say "warning_page": true. Anonymous HTML in dirs also runs in its own
sandboxed origin: comments work and it can read files of its dir with fetch(),
but it cannot use localStorage or cookies, submit forms or write back to the
dir. Upload with identity if a page needs that.
Report any link: {PUBLIC_BASE}/report (see /help/moderation).

Operators: THROWAWAY_HTML_RENDER_AUTH=0 disables the gate; GET /api shows
\"html_render_auth\".""",
    },
}
