#!/usr/bin/env python3
"""1.74.0 — Video spielt online: inline + Range/206 (Touchpoints in store.py
und throway/video.py).

Jeder Anker muss exakt 1x vorkommen; das Ergebnis wird im Speicher
kompiliert, bevor geschrieben wird (CODING_RULES Edit-Disziplin).
Ausfuehren:  python3 scripts/patch_1_74_0.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch import apply  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

apply(os.path.join(HERE, "store.py"), [
    # 1. Video rendert inline — der Browser oeffnet seinen nativen Player
    ('''INLINE_TYPES = (
    "image/",
    "text/",
''',
     '''INLINE_TYPES = (
    "image/",
    "video/",       # 1.74.0: nativer Player im Browser (Play/Seek braucht Range -> _serve_file)
    "text/",
''',
     "INLINE_TYPES video"),
    # 2. Range-Parser (rein, eigenes testbar) hinter _etag_match
    ('''    for part in c.split(","):
        if part.strip().strip('"') == etag.strip('"'):
            return True
    return False


def _default_hint(code):
''',
     '''    for part in c.split(","):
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
''',
     "_parse_range"),
    # 3. _serve_file: Range -> 206 fuer jeden File-Serve; Video inline mit Namen
    ('''        if force_dl or not is_inline:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(size))
            fname = _safe_name(orig) or fid
            self.send_header("Content-Disposition",
                             f'attachment; filename="{fname}"')
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("ETag", etag)
            for k, v in (hint or {}).items():
                self.send_header(k, v)
            if cache:
                self.send_header("Cache-Control", cache)
            self.end_headers()
        else:
            ct = ctype
            if ctype.startswith("text/") and "charset" not in ctype:
                ct = ctype + "; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ct)
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Disposition", "inline")
            for k, v in guard.security_headers(ctype, scope=self._file_scope()).items():
                self.send_header(k, v)
            self.send_header("ETag", etag)
            for k, v in (hint or {}).items():
                self.send_header(k, v)
            if cache:
                self.send_header("Cache-Control", cache)
            self.end_headers()
        with open(fp, "rb") as f:
            if self.command != "HEAD":
                while c := f.read(65536):
                    self.wfile.write(c)
''',
     '''        # 1.74.0: Range -> 206. Ein Video im Browser seekt (und Safari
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
            self.send_header("Content-Disposition",
                             f'attachment; filename="{fname}"')
            self.send_header("Referrer-Policy", "no-referrer")
        else:
            ct = ctype
            if ctype.startswith("text/") and "charset" not in ctype:
                ct = ctype + "; charset=utf-8"
            self.send_response(status)
            self.send_header("Content-Type", ct)
            self.send_header("Content-Length", str(length))
            if ctype.startswith("video/"):
                # 1.74.0: im nativen Player oeffnen, Name fuer "sichern" behalten
                fname = _safe_name(orig) or fid
                self.send_header("Content-Disposition", f'inline; filename="{fname}"')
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
        with open(fp, "rb") as f:
            if self.command != "HEAD":
                if rng:
                    f.seek(rng[0])
                remaining = length
                while remaining > 0 and (c := f.read(min(65536, remaining))):
                    self.wfile.write(c)
                    remaining -= len(c)
''',
     "_serve_file Range + video inline"),
    # 4. HELP view: Videos spielen im nativen Player
    ('''   Images and text-like types (text, html, json, pdf, svg) render inline
   in a browser; other files download. .md / .markdown files render as a
   self-contained HTML page for browsers; agents and ?raw=1 get the raw
   markdown (see /help/markdown).
''',
     '''   Images and text-like types (text, html, json, pdf, svg) render inline
   in a browser; videos open in the browser's native player (since 1.74.0 —
   Range/206 is honoured, so seeking works); other files download.
   .md / .markdown files render as a
   self-contained HTML page for browsers; agents and ?raw=1 get the raw
   markdown (see /help/markdown).
''',
     "HELP view"),
    # 5. /api-Notes: download + die beiden Datei-Endpunkte nennen Range
    ('''"note": "images and text-like types render inline; bundle root serves index.html inline (browser) or zip (agent); append ?download=1 to force download; append ?thumb=1 for a small cached WebP preview (raster images only)"''',
     '''"note": "images and text-like types render inline; videos play inline in the browser's native player (Range/206 honoured, seeking works — since 1.74.0); bundle root serves index.html inline (browser) or zip (agent); append ?download=1 to force download; append ?thumb=1 for a small cached WebP preview (raster images only)"''',
     "/api download note"),
    ('''"note": "serve a single file from a bundle; append &thumb=1''',
     '''"note": "serve a single file from a bundle (Range/206 supported); append &thumb=1''',
     "/api download_bundle_file note"),
    ('''"note": "fetch one file from a dir; append &thumb=1''',
     '''"note": "fetch one file from a dir (Range/206 supported); append &thumb=1''',
     "/api get_dir_file note"),
    # 6. Version
    ('VERSION = "1.73.0"\n', 'VERSION = "1.74.0"\n', "VERSION"),
])

apply(os.path.join(HERE, "throway", "video.py"), [
    ('''        "summary": "video/* single files have their own GB budget; when it is full the oldest upload is evicted first",
''',
     '''        "summary": "video/* single files play in the browser (Range/206) and have their own GB budget — round robin: the oldest upload is evicted first when full",
''',
     "summary"),
    ('''- Downloads are attachments (Content-Disposition: attachment): no inline
  playback, no streaming (Range), no transcoding. ?download=1 as usual.
''',
     '''- PLAYBACK (since 1.74.0): a browser opens the URL in its native video
  player (play, pause, seek, fullscreen) — like an image or a PDF, with no
  wrapper page. Byte ranges are honoured (Range -> 206 + Content-Range,
  Accept-Ranges: bytes), so seeking works and Safari plays at all. The
  same link plays inline in messengers that preview mp4 links.
- Download only when you want it: ?download=1 (or the player's own
  download menu) — Content-Disposition: attachment, the original name.
  No transcoding, no thumbnails: the bytes exactly as uploaded.
''',
     "playback bullets"),
])

apply(os.path.join(HERE, "tests", "test_video_ring.py"), [
    ('''    assert hd["Content-Disposition"].startswith("attachment")
''',
     '''    assert hd["Content-Disposition"].startswith('inline; filename="clip.mp4"')   # 1.74.0: spielt online
''',
     "ring test disposition"),
])
print("1.74.0: gepatcht")
