#!/usr/bin/env python3
"""1.73.0 — Video-Ring Touchpoints in store.py (throway/video.py ist neu).

Jeder Anker muss exakt 1x vorkommen; das Ergebnis wird im Speicher
kompiliert, bevor geschrieben wird (CODING_RULES Edit-Disziplin).
Ausfuehren:  python3 scripts/patch_1_73_0.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch import apply  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

apply(os.path.join(HERE, "store.py"), [
    # 1. Modul-Docstring: der zweite Pool steht neben dem ersten
    ("- Rolling THROW_POOL_SIZE pool (oldest evicted first)\n",
     "- Rolling THROW_POOL_SIZE pool (oldest evicted first)\n"
     "- video/* single files have their own ring buffer (throway/video.py,\n"
     "  1.73.0): round robin — the oldest upload is evicted first when the\n"
     "  VIDEO_POOL budget is exceeded; never a throwaway-pool candidate\n",
     "docstring"),
    # 2. Import
    ("from throway import authreg, comments, contract, dirs, guard, index, og, pics, retain, safebrowse, slugid, storage as _storage\n",
     "from throway import authreg, comments, contract, dirs, guard, index, og, pics, retain, safebrowse, slugid, storage as _storage, video\n",
     "import video"),
    # 3. Manifest-Lader neben _meta_retained (ein Read statt zwei)
    ('''def _meta_retained(mp):
    """True when the meta file at mp marks its unit as retained."""
    if os.path.isfile(mp):
        try:
            with open(mp, "r", encoding="utf-8") as _f:
                return bool(json.load(_f).get("retain"))
        except Exception:
            pass
    return False
''',
     '''def _load_meta(mp):
    """The manifest at mp as a dict; None when missing, unreadable or not
    an object (a corrupt manifest is no manifest)."""
    if os.path.isfile(mp):
        try:
            with open(mp, "r", encoding="utf-8") as _f:
                m = json.load(_f)
            return m if isinstance(m, dict) else None
        except Exception:
            pass
    return None


def _meta_retained(mp):
    """True when the meta file at mp marks its unit as retained."""
    return bool((_load_meta(mp) or {}).get("retain"))
''',
     "_load_meta"),
    # 4. Throwaway-Eviction-Kandidaten: Videos sind keine
    ('''        if os.path.isfile(p):
            if _meta_retained(p + ".meta"):
                continue    # retained units are never eviction candidates
            yield p, False, os.path.getmtime(p)
''',
     '''        if os.path.isfile(p):
            m = _load_meta(p + ".meta")
            if (m or {}).get("retain"):
                continue    # retained units are never eviction candidates
            if video.is_video((m or {}).get("ctype")):
                continue    # video singles sit in their own ring (1.73.0)
            yield p, False, os.path.getmtime(p)
''',
     "_units skips videos"),
    # 5. evict(): Videos zaehlen in total_size(), aber nicht in dieses Budget
    ('''def evict(target):
    """Delete oldest units (by mtime) until total data size <= target."""
    while total_size() > target:
        units = list(_units())
        if not units:
            return
        oldest = min(units, key=lambda u: u[2])
        _remove_unit(oldest[0], oldest[1])
''',
     '''def evict(target):
    """Delete oldest units (by mtime) until total data size <= target.
    Video singles are never candidates (own ring, throway/video.py 1.73.0),
    but total_size() counts their bytes — so the loop measures the pool
    WITHOUT them. Fast path first: under budget with the videos included
    is under budget without them, and costs no manifest reads."""
    total = total_size()
    if total <= target:
        return
    total -= video.total_bytes(ROOT)
    while total > target:
        units = list(_units())
        if not units:
            return
        oldest = min(units, key=lambda u: u[2])
        _remove_unit(oldest[0], oldest[1])
        total = total_size() - video.total_bytes(ROOT)
''',
     "evict excludes video bytes"),
    # 6. _store: ein Clip groesser als der ganze Ring wird nie aufgenommen
    ('''        if len(data) > MAX_FILE:
            return self._err(413, f"too large (max {MAX_FILE // (1024 * 1024)}MB)")
        if not skip_guard:
''',
     '''        if len(data) > MAX_FILE:
            return self._err(413, f"too large (max {MAX_FILE // (1024 * 1024)}MB)")
        if video.is_video(ctype) and not video.fits(len(data)):
            # 1.73.0: nie aufnehmen und im selben Atemzug wieder evicten
            return self._err(
                413, f"too large for the video ring (max {video.human(video.VIDEO_POOL)})",
                hint="a clip larger than the whole video budget is not stored; "
                     f"see {PUBLIC_BASE}/help/videos")
        if not skip_guard:
''',
     "_store ring pre-check"),
    # 7. _store: nach dem Schreiben den Ring rotieren
    ('''        _atomic_json(fp + ".meta", meta)
        evict(THROW_POOL_SIZE)
        _bump_stats(1, len(data))
''',
     '''        _atomic_json(fp + ".meta", meta)
        evict(THROW_POOL_SIZE)
        if video.is_video(meta["ctype"]):
            video.evict(ROOT)        # 1.73.0: eigener Ring, round robin
        _bump_stats(1, len(data))
''',
     "_store ring evict"),
    # 8. /api: das Budget als Live-Wert
    ('''            "pool_bytes": THROW_POOL_SIZE,
            "rate_limit_per_min": RATE_LIMIT,
''',
     '''            "pool_bytes": THROW_POOL_SIZE,
            "video_pool_bytes": video.VIDEO_POOL,
            "rate_limit_per_min": RATE_LIMIT,
''',
     "/api video_pool_bytes"),
    # 9. HELP limits: die Zeile zwischen Pool und Rate limit
    ('''- Pool size:     {POOL_MB} MB (oldest files evicted first)
- Rate limit:    {RATE_LIMIT} requests/min per IP
''',
     '''- Pool size:     {POOL_MB} MB (oldest files evicted first)
- Video pool:    {VIDEO_POOL_H} ring buffer for video/* single files — round
  robin: the oldest upload is evicted first when full (/help/videos)
- Rate limit:    {RATE_LIMIT} requests/min per IP
''',
     "HELP limits line"),
    # 10. HELP-Index: Topic "videos" direkt nach pics
    ('''HELP.update(pics.HELP_TOPICS)
HELP_ORDER.append("pics")
''',
     '''HELP.update(pics.HELP_TOPICS)
HELP_ORDER.append("pics")
# 1.73.0: Video-Ring — eigener GB-Puffer, Round-Robin-Eviction (throway/video.py)
HELP.update(video.HELP_TOPICS)
HELP_ORDER.append("videos")
''',
     "HELP_ORDER videos"),
    # 11. Homepage: Videos zaehlen in ihren eigenen Meter, nicht in den Pool-Meter
    ('''        for f in os.listdir(ROOT):
            if f.endswith(".meta") or not os.path.isfile(os.path.join(ROOT, f)):
                continue
            files_now += 1
            bytes_now += os.path.getsize(os.path.join(ROOT, f))
''',
     '''        video_files = 0
        video_bytes = 0
        for f in os.listdir(ROOT):
            if f.endswith(".meta") or not os.path.isfile(os.path.join(ROOT, f)):
                continue
            if video.is_video_file(ROOT, f):      # 1.73.0: eigener Ring, eigener Meter
                video_files += 1
                video_bytes += os.path.getsize(os.path.join(ROOT, f))
                continue
            files_now += 1
            bytes_now += os.path.getsize(os.path.join(ROOT, f))
''',
     "_index video split"),
    ('''            "pool_size": THROW_POOL_SIZE,
            "since_files": _since_start["files"],
''',
     '''            "pool_size": THROW_POOL_SIZE,
            "video_files_now": video_files,
            "video_bytes_now": video_bytes,
            "video_pool_size": video.VIDEO_POOL,
            "since_files": _since_start["files"],
''',
     "_index video stats"),
    # 12. Version
    ('VERSION = "1.72.1"\n', 'VERSION = "1.73.0"\n', "VERSION"),
])

apply(os.path.join(HERE, "throway", "contract.py"), [
    ("    from throway import comments, dirs, pics\n    return {\n",
     "    from throway import comments, dirs, pics, video\n    return {\n",
     "limits import video"),
    ('        "PICS_QUALITY": pics.PICS_QUALITY,\n',
     '        "PICS_QUALITY": pics.PICS_QUALITY,\n'
     '        # 1.73.0: Video-Ring (throway/video.py) — Budget als Bytes + menschenlesbar\n'
     '        "VIDEO_POOL_BYTES": video.VIDEO_POOL,\n'
     '        "VIDEO_POOL_H": video.human(video.VIDEO_POOL),\n',
     "limits video keys"),
])

apply(os.path.join(HERE, "scripts", "gen-api-md.py"), [
    ('        f"| Pool size | {lim[\'POOL_MB\']} MB (oldest files evicted first) |",\n',
     '        f"| Pool size | {lim[\'POOL_MB\']} MB (oldest files evicted first) |",\n'
     '        f"| Video pool | {lim[\'VIDEO_POOL_H\']} ring buffer for `video/*` single files — round robin: the oldest upload is evicted first when full, retained videos never; bundle parts and dir files stay in the throwaway pool (see [Videos](#videos--ring-buffer-since-1730)) |",\n',
     "gen:limits video row"),
])

apply(os.path.join(HERE, "throway", "index.py"), [
    ('    pool_size                THROW_POOL_SIZE (bytes) — pool meter denominator\n',
     '    pool_size                THROW_POOL_SIZE (bytes) — pool meter denominator\n'
     '    video_files_now, video_bytes_now, video_pool_size\n'
     '                             the video ring (1.73.0) — its own meter line;\n'
     '                             optional: missing/0 = no line (tests)\n',
     "docstring stats"),
    ('def page(stats):\n',
     'def _video_ring_line(stats):\n'
     '    """1.73.0: the video ring\'s own line under the pool meter — videos never\n'
     '    count against the throwaway pool. Empty when the stats carry no ring."""\n'
     '    vpool = stats.get("video_pool_size") or 0\n'
     '    if not vpool:\n'
     '        return ""\n'
     '    vbytes = stats.get("video_bytes_now") or 0\n'
     '    vfiles = stats.get("video_files_now") or 0\n'
     '    n = "video" if vfiles == 1 else "videos"\n'
     '    return (f"<div class=\'sub\' title=\'video ring: {_fmt_size(vbytes)} of {_fmt_size(vpool)} — "\n'
     '            f"oldest upload evicted first\'>{vfiles} {n} · ring {_fmt_size(vbytes)} / {_fmt_size(vpool)}</div>")\n'
     '\n\n'
     'def page(stats):\n',
     "_video_ring_line"),
    ('''         f"<div class='meter' title='pool: {_fmt_size(bytes_now)} of {_fmt_size(pool_size)}'><i style='width:{min(100, pct) if pct >= 2 else (2 if bytes_now > 0 else 0):.0f}%'></i></div>"
         f"<div class='when'>now</div></div>"
''',
     '''         f"<div class='meter' title='pool: {_fmt_size(bytes_now)} of {_fmt_size(pool_size)}'><i style='width:{min(100, pct) if pct >= 2 else (2 if bytes_now > 0 else 0):.0f}%'></i></div>"
         f"{_video_ring_line(stats)}"
         f"<div class='when'>now</div></div>"
''',
     "page video line"),
])
print("1.73.0: store.py gepatcht")
