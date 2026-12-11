"""guard — Abuse & XSS hardening for user-uploaded throway content (1.70.0).

Pure stdlib module with a narrow interface owned here:
  - security_headers(ctype, scope="single") -> dict of response headers
    (Referrer-Policy + Content-Security-Policy for inline HTML and SVG)
  - check_html_abuse(data, ctype, authenticated=False) -> reason str or None
    (blocks anonymous phishing/Quishing HTML uploads: password fields,
    external form actions, external meta-refresh, obfuscated redirects)
  - link_doc(target) -> bytes
    (click-through interstitial for ?link=1 instead of silent meta-refresh)

Env override: THROWAWAY_HTML_GUARD=0 disables the anonymous HTML content
guard (headers and interstitial stay active).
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


def security_headers(ctype, scope="single"):
    """Response headers for user-served files (inline or attachment).

    - Single files & bundles (`text/html`): sandboxed into an opaque origin
      (no access to skale.dev cookies/localStorage/APIs), forms blocked,
      framing blocked, scripts + popups kept for visualize/interactive pages.
    - Dir HTML (`/d/<key>/<file>`): keeps same-origin for comments.js while
      blocking external form actions and cross-origin framing.
    - SVG: strict sandbox, zero script execution.
    """
    ct = _base_ctype(ctype)
    hdrs = {"Referrer-Policy": "no-referrer"}
    if ct in _SVG_TYPES:
        hdrs["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'unsafe-inline'; sandbox"
        )
    elif ct in _HTML_TYPES:
        if scope == "dir":
            hdrs["Content-Security-Policy"] = (
                "form-action 'self'; frame-ancestors 'self'"
            )
        else:
            hdrs["Content-Security-Policy"] = (
                "sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox; "
                "form-action 'none'; frame-ancestors 'none'"
            )
    return hdrs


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
