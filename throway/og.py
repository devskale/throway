"""throway/og.py — social preview cards (og:/twitter: meta), 1.54.0.

Shared throway links (HTML pages, rendered markdown docs, dirs, bundle
index pages) used to carry no card metadata: X/Twitter, Slack, Discord
& Co. showed a bare link. This module builds the og:*/twitter:* snippet
and the small amount of crawler machinery around it.

Representation rule (mirrors the Agent-vs-Browser split): social-card
crawlers (Twitterbot, facebookexternalhit, …) send Mozilla-prefixed UAs,
so the existing UA heuristic treats them as browsers — they get HTML.
On raw *user* HTML they additionally get our meta injected into <head>;
uploaders whose pages carry their own og:/twitter: tags win untouched.
Real browsers and agents always get byte-identical responses.

Interface: meta(), is_crawler(), has_card(), inject(), page_title(),
page_description(), md_brief(), canonical(). OG_IMAGE is env-tunable
(THROWAWAY_OG_IMAGE) — 1200×630 brand card, summary_large_image-safe.
"""

import html as _html
import os
import re

from throway import htmlscan

OG_IMAGE = (os.environ.get("THROWAWAY_OG_IMAGE")
            or os.environ.get("THROWAWAY_PUBLIC_BASE", "https://skale.dev/throway").rstrip("/") + "/assets/og.png")

# UA substrings of social/link-preview crawlers. Kept to the well-known
# set — a false positive here swaps real bytes for injected ones.
CRAWLER_UAS = ("twitterbot", "facebookexternalhit", "slackbot", "discordbot",
               "whatsapp", "telegrambot", "linkedinbot", "embedly", "vkshare")

# These show nothing for a bare file, only for a page with a card (1.99.0).
# The others preview images on their own and keep getting the file.
FILE_CARD_UAS = ("twitterbot", "facebookexternalhit", "linkedinbot")
_IMAGE_OK = ("image/jpeg", "image/png", "image/webp", "image/gif")
_IMAGE_MAX = 4_900_000                  # X takes images up to 5 MB

_TITLE_END_RE = re.compile(rb"</title\s*>", re.I)
_CARD_RE = re.compile(rb"(?:og:title|og:image|twitter:card)", re.I)


def icon_links():
    """1.85.0: favicon tags for the <head> of every page of ours."""
    base = os.environ.get("THROWAWAY_PREFIX", "/throway").rstrip("/") + "/assets/"
    return (f"<link rel=icon type='image/svg+xml' href='{base}icon.svg'>"
            f"<link rel='alternate icon' type='image/png' sizes='32x32' href='{base}icon-32.png'>"
            f"<link rel=apple-touch-icon href='{base}apple-touch-icon.png'>")


def is_crawler(ua):
    """True for social-card crawlers (Twitterbot, facebookexternalhit, …)."""
    ua = (ua or "").lower()
    return any(c in ua for c in CRAWLER_UAS)


def wants_file_card(ua):
    """True for crawlers that need a page to show a preview of a file."""
    ua = (ua or "").lower()
    return any(c in ua for c in FILE_CARD_UAS)


def image_for(url, ctype, size):
    """The preview image for an image file: itself (?raw=1 = the bytes, also
    for crawlers). None = the brand card."""
    return url + "?raw=1" if ctype in _IMAGE_OK and (size or 0) <= _IMAGE_MAX else None


def page(title, description, url, image=None):
    """A page that is only a card. People and scripts never get it."""
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            f"<title>{_esc(title)}</title>{meta(title, description, url, image)}</head>"
            f"<body><a href=\"{_esc(url)}\">{_esc(title)}</a></body></html>")


def _esc(s):
    return _html.escape(str(s or ""), quote=True)


def meta(title, description="", url="", image=None, card="summary_large_image"):
    """One og:*/twitter:* head snippet, all values attribute-escaped.
    image defaults to the brand card (OG_IMAGE)."""
    parts = [
        '<meta property="og:site_name" content="throway">',
        '<meta property="og:type" content="article">',
        '<meta property="og:title" content="%s">' % _esc(title),
    ]
    if description:
        parts.append('<meta property="og:description" content="%s">'
                     % _esc(description))
    if url:
        parts.append('<meta property="og:url" content="%s">' % _esc(url))
    parts.append('<meta property="og:image" content="%s">' % _esc(image or OG_IMAGE))
    parts.append('<meta name="twitter:card" content="%s">' % _esc(card))
    return "".join(parts)


def has_card(html):
    """True when the HTML already carries its own card tags (og:title,
    og:image or twitter:card) — the uploader's card beats ours."""
    return any(_CARD_RE.match(htmlscan.attr(a, t) or b"")
               for t in htmlscan.tags("meta", html) for a in ("property", "name"))


def inject(html, snippet):
    """Insert the meta snippet right after <head> (case-insensitive), or
    build one after <html …> when the page has no head, or prepend when
    it has neither. Bytes in, bytes out."""
    s = snippet.encode("utf-8") if isinstance(snippet, str) else snippet
    end = htmlscan.first_tag_end("head", html)
    if end:
        return html[:end] + s + html[end:]
    end = htmlscan.first_tag_end("html", html)
    if end:
        return html[:end] + b"<head>" + s + b"</head>" + html[end:]
    return b"<head>" + s + b"</head>" + html


def page_title(html, fallback=""):
    """The page's own <title> text (whitespace-collapsed, ≤200 chars) or
    the fallback. Raw text — meta() escapes at render time."""
    start = htmlscan.first_tag_end("title", html)
    m = _TITLE_END_RE.search(html, start) if start else None
    if not m:
        return fallback
    t = re.sub(r"\s+", " ", html[start:m.start()].decode("utf-8", "replace")).strip()
    return t[:200] or fallback


def page_description(html):
    """The page's own <meta name=description> content, or ''. Same deal:
    raw text, escaped later."""
    for t in htmlscan.tags("meta", html):
        if (htmlscan.attr("name", t) or b"").lower() == b"description":
            c = htmlscan.attr("content", t) or b""
            return re.sub(r"\s+", " ", c.decode("utf-8", "replace")).strip()[:300]
    return ""


def md_brief(text, n=200):
    """Short plain-text description for a markdown doc: first line that
    carries prose (headings/fences/quotes/tables/rules skipped), inline
    markers stripped, whitespace-collapsed, truncated with …."""
    for raw in (text or "").splitlines():
        line = raw.strip()[:2000]
        if not line or line.startswith(("#", "```", "~~~", ">", "|")):
            continue
        if re.match(r"^(---|\*\*\*|___)\s*$", line):
            continue
        line = re.sub(r"^([-*+]|\d+[.)])\s+", "", line)   # list markers
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)  # images
        line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)  # links → text
        line = re.sub(r"[*_`]+", "", line).strip()
        if line:
            return _truncate(line, n)
    return ""


def _truncate(s, n):
    s = re.sub(r"\s+", " ", (s or "")).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def canonical(public_base, prefix, path):
    """Absolute URL for a request path: strip the mount prefix (self.path
    carries it, PUBLIC_BASE already ends with it) and re-attach the base."""
    if prefix and path.startswith(prefix):
        path = path[len(prefix):] or "/"
    return public_base.rstrip("/") + path
