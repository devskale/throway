"""Video ring buffer for throway (1.73.0) — a dedicated byte budget for
small video single files, evicted round robin.

The throwaway pool is 100 MB with ONE budget for everything. A video
single file (content type video/*) eats that pool in a handful of uploads
and pushes out every text file — and 5 MB is "small" only relative to
video. This cross-cutting module (no route of its own, like retain and
guard) gives videos their own budget with a ring-buffer policy:

- Scope: SINGLE files whose stored content type is video/* (raw upload,
  multipart, ?url= import). Bundle parts and dir files stay in the
  throwaway pool — a bundle is one unit, a dir one namespace.
- Round robin = ring: when the video bytes exceed the budget, the OLDEST
  UPLOAD goes first (manifest "created", ties by id). Reads and downloads
  never refresh a slot — a popular clip is evicted exactly like an
  ignored one. The throwaway pool's mtime order is untouched.
- Retained videos (retain token) are never evicted — the retention
  invariant. They count against the budget, so a ring that is over
  budget only through retained videos stays over (owner-controlled, the
  same as the throwaway pool today).
- Lifetimes are unchanged: videos expire by TTL like any single file
  (sweep). The ring bounds the bytes in between, not the time.
- A clip larger than the whole ring is rejected before it is stored
  (413 too_large) — never admitted and evicted in the same breath.

Interface (store.py touchpoints are deliberately few):
    VIDEO_POOL                budget in bytes (THROWAWAY_VIDEO_POOL_BYTES)
    is_video(ctype)           content-type test
    is_video_file(root, fid)  manifest test for a top-level single file
    total_bytes(root)         bytes of ALL video singles (retained incl.)
    fits(size)                size <= VIDEO_POOL
    evict(root)               ring eviction; returns the evicted ids
    human(n)                  "2 GB" — for help, /api and error texts
    HELP_TOPICS               the "videos" help topic
"""
import json
import os

from throway import storage


def _env_int(name, default):
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


VIDEO_POOL = _env_int("THROWAWAY_VIDEO_POOL_BYTES", 2 * 1024 ** 3)

# The ring shares the "files" namespace lock: retain flips run under it,
# so an eviction can never race a flip into deleting a just-retained clip.
_LOCK_NS = "files"


def is_video(ctype):
    return bool(ctype) and ctype.startswith("video/")


def _meta_of(path):
    """The manifest next to a stored file (path + ".meta"); None when
    missing or unreadable — such units are not ring members (legacy
    files without a manifest keep the throwaway-pool behaviour)."""
    mp = path + ".meta"
    if not os.path.isfile(mp):
        return None
    try:
        with open(mp, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def is_video_file(root, fid):
    m = _meta_of(os.path.join(root, fid))
    return bool(m) and is_video(m.get("ctype"))


def _units(root):
    """(created, fid, path, size, retained) for every video single under
    root, oldest upload first. Sidecars (.meta/.thumb/.history/.part)
    have no manifest of their own and drop out by themselves."""
    out = []
    try:
        names = os.listdir(root)
    except OSError:
        return out
    for f in names:
        p = os.path.join(root, f)
        if f.endswith(".meta") or not os.path.isfile(p):
            continue
        m = _meta_of(p)
        if not m or not is_video(m.get("ctype")):
            continue
        try:
            size = os.path.getsize(p)
        except OSError:
            continue
        created = m.get("created")
        if not isinstance(created, (int, float)):
            try:
                created = os.path.getmtime(p + ".meta")
            except OSError:
                created = 0.0
        out.append((created, f, p, size, bool(m.get("retain"))))
    out.sort(key=lambda u: (u[0], u[1]))
    return out


def total_bytes(root):
    """Bytes of all video singles — retained ones included: they never
    count against the throwaway pool either."""
    return sum(u[3] for u in _units(root))


def fits(size):
    return size <= VIDEO_POOL


def _remove(path):
    for suffix in ("", ".meta", ".thumb", ".history"):
        try:
            os.remove(path + suffix)
        except OSError:
            pass


@storage.locked(_LOCK_NS)
def evict(root):
    """Round robin: drop the oldest non-retained video, oldest upload
    first, until the ring is within budget. Returns the evicted ids."""
    units = _units(root)
    total = sum(u[3] for u in units)
    evicted = []
    for _created, fid, path, size, retained in units:
        if total <= VIDEO_POOL:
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


HELP_TOPICS = {
    "videos": {
        "title": "Videos — ring buffer (round robin)",
        "summary": "video/* single files play in the browser (Range/206) and have their own GB budget — round robin: the oldest upload is evicted first when full",
        "body": """VIDEOS — RING BUFFER (since 1.73.0)

A small video clip is an ordinary single file: upload, download, ttl=,
?once=1, retention and DELETE work exactly as for any file. What is
special is the BUDGET — videos do not share the {POOL_MB} MB throwaway
pool (where a single clip would push out every text file). They live in
their own ring buffer of {VIDEO_POOL_H}:

  curl -X POST --data-binary @clip.mp4 "{PUBLIC_BASE}/?name=clip.mp4"
  -> 200, "content_type": "video/mp4", "editable": false

RULES
- Scope: single files with a video/* content type — raw upload, multipart
  or ?url= import (the type comes from ?name= / the multipart part).
  Bundle parts and dir files stay in the throwaway pool.
- Per-file cap: {MAX_FILE_MB} MB as for every file (413 too_large).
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
}
