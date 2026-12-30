"""throway/pagecsp.py — security headers for throway's OWN pages (1.86.0).

Uploaded documents get theirs from guard.security_headers(); this is for the
pages we generate: homepage, listings, editor, /admin, galleries.

Inline scripts open with SCRIPT instead of `<script>`. It carries a random
per-process slot which seal() swaps for a fresh nonce on the way out. Only code
that emits SCRIPT gets the nonce — a `<script>` or onclick= that slips in
through user content stays dead. So: no inline event handlers in our pages.

Interface: SCRIPT, seal(body, embeddable, origin) -> (body, headers).
"""
import secrets

_SLOT = secrets.token_hex(16)
SCRIPT = f"<script nonce='{_SLOT}'>"


def seal(body, embeddable=False, origin=""):
    """Swap in the nonce; return the page and its headers. embeddable: gallery
    embeds are made for foreign iframes, everything else must not be framed.
    origin: the public origin, if the page is served under another host."""
    nonce = secrets.token_urlsafe(16)
    if isinstance(body, str):
        body = body.encode()
    own = f"'self' {origin}".strip()
    csp = ["default-src 'none'", f"script-src 'self' 'nonce-{nonce}'",
           "style-src 'self' 'unsafe-inline'", f"img-src {own} data: blob:",
           f"media-src {own}", f"connect-src {own}", "font-src 'self'",
           f"form-action {own}", "base-uri 'self'"]
    if not embeddable:
        csp.append("frame-ancestors 'none'")
    return body.replace(_SLOT.encode(), nonce.encode()), {
        "Content-Security-Policy": "; ".join(csp),
        "Referrer-Policy": "same-origin"}
