"""Media ring for throway — dedicated byte budgets for media single files,
evicted round robin (1.73.0 videos; 1.75.0 audio/audiobooks).

The throwaway pool is 100 MB with ONE budget for everything. A media
single file eats that pool in a handful of uploads and pushes out every
text file — and 5 MB is "small" only relative to media. This cross-
cutting module (no route of its own, like retain and guard) gives media
their own budgets with a ring-buffer policy, one ring per KIND:

- Kinds: "video" (video/*) and "audio" (audio/*). Each kind has its own
  ring budget (THROWAWAY_VIDEO_POOL_BYTES, THROWAWAY_AUDIO_POOL_BYTES,
  2 GiB each by default) — an evening of audiobooks never evicts a clip
  and the other way round.
- Round robin = ring: when a kind's bytes exceed its budget, the OLDEST
  UPLOAD of that kind goes first (manifest "created", ties by id). Reads
  and downloads never refresh a slot — a popular file is evicted exactly
  like an ignored one. The throwaway pool's mtime order is untouched.
- Retained media (retain token) are never evicted — the retention
  invariant. They count against their ring's budget; a ring that is over
  budget only through retained files stays over (owner-controlled, the
  same as the throwaway pool today).
- Lifetimes are unchanged: media expire by TTL like any single file
  (sweep). A ring bounds the bytes in between, not the time.
- Scope: SINGLE files (raw upload, multipart, ?url= import). Bundle parts
  and dir files stay in the throwaway pool at the ordinary per-file cap —
  a bundle is one unit, a dir one namespace.
- A file larger than its whole ring is rejected before it is stored
  (413 too_large) — never admitted and evicted in the same breath.

Per-file caps (1.75.0): an audiobook chapter is 15–60 minutes, 10–60 MB —
far beyond the 5 MB a disposable text or clip gets. Audio has its own cap
(THROWAWAY_AUDIO_MAX_FILE_BYTES, 64 MiB); everything else keeps MAX_FILE.
Bodies are read whole into memory, so a body above the ordinary cap also
needs a concurrency slot (THROWAWAY_BIG_UPLOAD_SLOTS, 2): without one the
server answers 429 + Retry-After instead of risking its ~1.2 GB.

Interface (store.py touchpoints are deliberately few):
    kind(ctype)              "video" | "audio" | None
    cap_for(ctype)           per-file cap of ONE single file of this type
    max_body_bytes()         early Content-Length gate for multipart bodies
    effective_ctype(c, name) octet-stream + media name -> the media type
    acquire_big()/release_big()  concurrency slot for bodies > MAX_FILE
    is_media_file(root, fid) manifest test for a top-level single file
    total_bytes(root, kind)  bytes of a kind's (or all) media, retained incl.
    fits(kind, size)         size <= that kind's ring
    evict(root, kind)        ring eviction of one kind; returns evicted ids
    human(n)                 "2 GB" / "64 MB" — help, /api, error texts
    HELP_TOPICS              the "videos" and "audio" help topics
"""
import mimetypes
import os
import threading

from throway import storage


def _env_int(name, default):
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


VIDEO_POOL = _env_int("THROWAWAY_VIDEO_POOL_BYTES", 2 * 1024 ** 3)
AUDIO_POOL = _env_int("THROWAWAY_AUDIO_POOL_BYTES", 2 * 1024 ** 3)
AUDIO_MAX_FILE = _env_int("THROWAWAY_AUDIO_MAX_FILE_BYTES", 64 * 1024 ** 2)
BIG_SLOTS = max(1, _env_int("THROWAWAY_BIG_UPLOAD_SLOTS", 2))
BIG_RETRY_AFTER = 10                      # seconds in the 429 when every slot is taken
_ENVELOPE = 1024 * 1024                   # multipart overhead the early gate tolerates

_POOLS = {"video": VIDEO_POOL, "audio": AUDIO_POOL}

# Audiobook and audio extensions the stdlib map does not know (.m4b on
# Python 3.14) or knows only loosely (the ogg family). Registered once at
# import, so every guess_type() in the server agrees with the ring.
for _ext, _ct in ((".m4b", "audio/mp4"), (".m4a", "audio/mp4"), (".ogg", "audio/ogg"),
                  (".oga", "audio/ogg"), (".opus", "audio/ogg"), (".flac", "audio/flac"),
                  (".wav", "audio/x-wav"), (".aac", "audio/aac")):
    mimetypes.add_type(_ct, _ext)

# The rings share the "files" namespace lock: retain flips run under it,
# so an eviction can never race a flip into deleting a just-retained file.
_LOCK_NS = "files"


def kind(ctype):
    ct = (ctype or "").split(";", 1)[0].strip().lower()
    if ct.startswith("video/"):
        return "video"
    if ct.startswith("audio/"):
        return "audio"
    return None


def is_media(ctype):
    return kind(ctype) is not None


def pool(kind_):
    return _POOLS[kind_]


def _base_cap():
    """The ordinary per-file cap (store.MAX_FILE). Late import: store.py
    imports this module at its top, config in place before HELP."""
    import store
    return store.MAX_FILE


def cap_for(ctype):
    """Per-file cap of ONE single file of this type: audio gets
    AUDIO_MAX_FILE, everything else the ordinary MAX_FILE."""
    return AUDIO_MAX_FILE if kind(ctype) == "audio" else _base_cap()


def max_body_bytes():
    """Early Content-Length gate for multipart bodies (all parts plus the
    multipart envelope): the largest single-file cap plus slack."""
    return max(AUDIO_MAX_FILE, _base_cap()) + _ENVELOPE


def effective_ctype(ctype, name):
    """Browsers may label an .m4b as application/octet-stream — a media
    file's NAME knows better. Every other type passes through untouched,
    so nothing outside the media rings changes behaviour."""
    ct = (ctype or "").split(";", 1)[0].strip().lower()
    if ct in ("", "application/octet-stream") and name:
        guess = mimetypes.guess_type(name)[0]
        if guess and is_media(guess):
            return guess
    return ctype


_BIG = threading.BoundedSemaphore(BIG_SLOTS)


def acquire_big():
    """Non-blocking slot for a request body above the ordinary cap (the
    body will be held whole in memory). False -> the caller answers 429."""
    return _BIG.acquire(blocking=False)


def release_big():
    try:
        _BIG.release()
    except ValueError:        # never acquired on this request — nothing to give back
        pass


def _meta_of(path):
    """The manifest next to a stored file (path + ".meta"); None when
    missing or unreadable — such units are not ring members (legacy
    files without a manifest keep the throwaway-pool behaviour).
    Read-only callers only: backed by storage.peek_json()."""
    return storage.peek_json(path + ".meta")


def kind_of_file(root, fid):
    m = _meta_of(os.path.join(root, fid))
    return kind((m or {}).get("ctype")) if m else None


def is_media_file(root, fid):
    return kind_of_file(root, fid) is not None


def _units(root, kind_):
    """(created, fid, path, size, retained) for every single file of one
    kind under root, oldest upload first. Sidecars (.meta/.thumb/
    .history/.part) have no manifest of their own and drop out."""
    out = []
    for e in storage.scan_entries(root):
        if e.name.endswith(".meta"):
            continue
        try:
            if not e.is_file():
                continue
        except OSError:
            continue
        m = _meta_of(e.path)
        if not m or kind(m.get("ctype")) != kind_:
            continue
        try:
            size = e.stat().st_size
        except OSError:
            continue
        created = m.get("created")
        if not isinstance(created, (int, float)):
            try:
                created = os.path.getmtime(e.path + ".meta")
            except OSError:
                created = 0.0
        out.append((created, e.name, e.path, size, bool(m.get("retain"))))
    out.sort(key=lambda u: (u[0], u[1]))
    return out


def total_bytes(root, kind_=None):
    """Bytes of one kind's media — or of all media when kind is None —
    retained ones included: they never count against the throwaway pool
    either. Scans root once even when kind is None."""
    total = 0
    for e in storage.scan_entries(root):
        if e.name.endswith(".meta"):
            continue
        try:
            if not e.is_file():
                continue
        except OSError:
            continue
        m = _meta_of(e.path)
        k = kind(m.get("ctype")) if m else None
        if k is None or (kind_ is not None and k != kind_):
            continue
        try:
            total += e.stat().st_size
        except OSError:
            pass
    return total


def fits(kind_, size):
    return size <= _POOLS[kind_]


def _remove(path):
    for suffix in ("", ".meta", ".thumb", ".history"):
        try:
            os.remove(path + suffix)
        except OSError:
            pass
    storage.invalidate_json(path + ".meta")
    storage.bump_gen("files")


@storage.locked(_LOCK_NS)
def evict(root, kind_):
    """Round robin: drop the oldest non-retained file of one kind, oldest
    upload first, until that ring is within budget. Returns the evicted
    ids. The other kind's ring is never touched."""
    units = _units(root, kind_)
    total = sum(u[3] for u in units)
    evicted = []
    for _created, fid, path, size, retained in units:
        if total <= _POOLS[kind_]:
            break
        if retained:
            continue
        # Belt and braces: a retain flip that landed between the scan and
        # now must win over the eviction.
        if (_meta_of(path) or {}).get("retain"):
            continue
        _remove(path)
        total -= size
        evicted.append(fid)
    return evicted


def human(n):
    """Bytes as a short human string: 3000 B, 2 MB, 2 GB, 1.5 GB."""
    for unit, div in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("kB", 1024)):
        if n >= div:
            s = f"{n / div:.1f}".rstrip("0").rstrip(".")
            return f"{s} {unit}"
    return f"{n} B"


def human_compact(n):
    """human() without the space — the legacy shape of the 413 message
    ("too large (max 5MB)"), byte-stable since 1.0."""
    return human(n).replace(" ", "")


HELP_TOPICS = {
    "videos": {
        "title": "Videos — ring buffer (round robin)",
        "summary": "video/* single files play in the browser (Range/206) and have their own GB budget — round robin: the oldest upload is evicted first when full",
        "body": """VIDEOS — RING BUFFER (since 1.73.0; plays inline since 1.74.0)

A small video clip is an ordinary single file: upload, download, ttl=,
?once=1, retention and DELETE work exactly as for any file. What is
special is the BUDGET — videos do not share the {POOL_MB} MB throwaway
pool (where a single clip would push out every text file). They live in
their own ring buffer of {VIDEO_POOL_H} (throway/media.py, kind "video";
audio has a ring of its own — see /help/audio):

  curl -X POST --data-binary @clip.mp4 "{PUBLIC_BASE}/?name=clip.mp4"
  -> 200, "content_type": "video/mp4", "editable": false

RULES
- Scope: single files with a video/* content type — raw upload, multipart
  or ?url= import (the type comes from ?name= / the multipart part).
  Bundle parts and dir files stay in the throwaway pool.
- Per-file cap: {MAX_FILE_MB} MB as for every non-audio file (413 too_large).
- ROUND ROBIN: when the video bytes exceed the ring, the OLDEST UPLOAD is
  evicted first — by upload time, regardless of reads or downloads.
  The ring rotates; nothing is protected by popularity.
- Retained videos (retain token) are never evicted. A ring that is over
  budget only through retained videos stays over.
- Lifetimes unchanged: {TTL_HOURS}h by default, ttl= up to {TTL_MAX_D} days
  with a free account (/help/account). The ring bounds bytes, not time.
- A clip larger than the whole ring is rejected (413) before it is stored
  — never stored and evicted in the same breath.
- PLAYBACK (since 1.74.0): a browser opens the URL in its native video
  player (play, pause, seek, fullscreen) — like an image or a PDF, with no
  wrapper page. Byte ranges are honoured (Range -> 206 + Content-Range,
  Accept-Ranges: bytes), so seeking works and Safari plays at all. The
  same link plays inline in messengers that preview mp4 links.
- Download only when you want it: ?download=1 (or the player's own
  download menu) — Content-Disposition: attachment, the original name.
  No transcoding, no thumbnails: the bytes exactly as uploaded.
- /api carries the budget as "video_pool_bytes".
- Deleting a clip (DELETE /<id>) frees its slot at once.""",
    },
    "audio": {
        "title": "Audio — audiobooks (own ring, 64 MB per file)",
        "summary": "audio/* single files up to 64 MB — an audiobook chapter plays in the browser; own ring buffer, round robin like videos",
        "body": """AUDIO — AUDIOBOOKS (since 1.75.0)

An audiobook chapter works like a video clip, with ONE difference that
matters for Vorlesebücher: audio files may be up to
{AUDIO_MAX_FILE_MB} MB — about an hour at 128 kbps — while every other
file keeps {MAX_FILE_MB} MB. Audio has its own ring of {AUDIO_POOL_H}
(throway/media.py, kind "audio"; videos never evict it and it never
evicts videos):

  curl -X POST --data-binary @kapitel1.mp3 "{PUBLIC_BASE}/?name=kapitel1.mp3"
  -> 200, "content_type": "audio/mpeg", "editable": false
  curl -X POST --data-binary @buch.m4b "{PUBLIC_BASE}/?name=buch.m4b"
  -> 200, "content_type": "audio/mp4"   (.m4b is known here)

RULES
- Formats: everything a browser plays — mp3 (audio/mpeg), m4a/m4b
  (audio/mp4), aac, ogg/oga/opus (audio/ogg), flac, wav. The type comes
  from ?name= or the multipart part; a browser label of
  application/octet-stream is corrected from the file name for media.
- PLAYBACK: a browser opens the URL in its native audio player (play,
  pause, seek, speed, AirPlay/Chromecast); Range/206 is honoured, so
  seeking in an hour-long file is instant. A folder of chapters: upload
  them ONE FILE AT A TIME (each gets its own link) — 2+ files in one
  upload become a bundle, and bundle parts keep the {MAX_FILE_MB} MB cap.
- Download only when you want it: ?download=1 (or the player's own menu).
- ROUND ROBIN: over budget, the OLDEST UPLOAD is evicted first — by
  upload time, reads never refresh a slot. Retained audio (retain token)
  is never evicted.
- Lifetimes unchanged: {TTL_HOURS}h by default; a free account lifts that
  to {TTL_MAX_D} days (/help/account), the retain token keeps a book
  forever (/help/retention). The ring bounds bytes, not time.
- Uploads above {MAX_FILE_MB} MB are read whole into memory on the
  server, so only a few fit at once: a 429 rate_limited with Retry-After
  means "slots busy, retry", never "too large".
- /api carries the budget as "audio_pool_bytes" and the cap as
  "audio_max_file_bytes".
- Deleting a file (DELETE /<id>) frees its slot at once.""",
    },
}
