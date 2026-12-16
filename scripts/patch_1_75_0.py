#!/usr/bin/env python3
"""1.75.0 — Audio (Hörbücher): Touchpoints in store.py (throway/media.py
ist aus throway/video.py hervorgegangen).

Jeder Anker muss exakt 1x vorkommen; das Ergebnis wird im Speicher
kompiliert, bevor geschrieben wird (CODING_RULES Edit-Disziplin).
Ausfuehren:  python3 scripts/patch_1_75_0.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch import apply  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

apply(os.path.join(HERE, "store.py"), [
    # 1. Modul-Docstring
    ('''- video/* single files have their own ring buffer (throway/video.py,
  1.73.0): round robin — the oldest upload is evicted first when the
  VIDEO_POOL budget is exceeded; never a throwaway-pool candidate
''',
     '''- video/* and audio/* single files have their own ring buffers, one per
  kind (throway/media.py; 1.73.0 videos, 1.75.0 audio/audiobooks): round
  robin — the oldest upload is evicted first when a ring's budget is
  exceeded; never a throwaway-pool candidate. Audio files may be up to
  AUDIO_MAX_FILE (64 MB) instead of MAX_FILE
''',
     "docstring"),
    # 2. Import
    ("slugid, storage as _storage, video\n",
     "slugid, storage as _storage, media\n",
     "import media"),
    # 3. ETag-Cache (0,6 s sha256 pro Request bei 64 MB auf lubu)
    ('''def _etag_of(fp):
    """1.62.0: starker ETag (sha256 der Bytes, 20 hex) — If-Match auf
    PUT/PATCH (412 statt stillem Ueberschreiben), If-None-Match -> 304."""
    h = hashlib.sha256()
    with open(fp, "rb") as f:
        while chunk := f.read(1 << 16):
            h.update(chunk)
    return '"' + h.hexdigest()[:20] + '"'
''',
     '''_ETAG_CACHE = {}   # path -> (st_mtime_ns, st_size, etag)


def _etag_of(fp):
    """1.62.0: starker ETag (sha256 der Bytes, 20 hex) — If-Match auf
    PUT/PATCH (412 statt stillem Ueberschreiben), If-None-Match -> 304.
    1.75.0: cached by (mtime_ns, size). Ein 64-MB-Hoerbuch kostete auf
    lubu 621 ms sha256 pro GET/HEAD/Range-Request — jedes Seeken einer;
    Medien sind nach dem Upload unveraenderlich, jeder Rewrite (PUT,
    PATCH) aendert mtime_ns. Stat VOR dem Lesen: aendert sich die Datei
    waehrend des Hashens, passt der Cache-Eintrag beim naechsten Mal
    nicht mehr und wird neu gerechnet."""
    try:
        st = os.stat(fp)
    except OSError:
        st = None
    if st is not None:
        hit = _ETAG_CACHE.get(fp)
        if hit and hit[0] == st.st_mtime_ns and hit[1] == st.st_size:
            return hit[2]
    h = hashlib.sha256()
    with open(fp, "rb") as f:
        while chunk := f.read(1 << 16):
            h.update(chunk)
    etag = '"' + h.hexdigest()[:20] + '"'
    if st is not None:
        if len(_ETAG_CACHE) > 1024:
            _ETAG_CACHE.clear()
        _ETAG_CACHE[fp] = (st.st_mtime_ns, st.st_size, etag)
    return etag
''',
     "_etag_of cache"),
    # 4. Throwaway-Eviction: Medien beider Kinds sind keine Kandidaten
    ('''            if video.is_video((m or {}).get("ctype")):
                continue    # video singles sit in their own ring (1.73.0)
''',
     '''            if media.kind((m or {}).get("ctype")):
                continue    # media singles sit in their own rings (1.73.0 / 1.75.0)
''',
     "_units skips media"),
    ('''    Video singles are never candidates (own ring, throway/video.py 1.73.0),
    but total_size() counts their bytes — so the loop measures the pool
    WITHOUT them. Fast path first: under budget with the videos included
    is under budget without them, and costs no manifest reads."""
    total = total_size()
    if total <= target:
        return
    total -= video.total_bytes(ROOT)
''',
     '''    Media singles are never candidates (own rings per kind,
    throway/media.py 1.73.0/1.75.0), but total_size() counts their bytes —
    so the loop measures the pool WITHOUT them. Fast path first: under
    budget with the media included is under budget without them, and
    costs no manifest reads."""
    total = total_size()
    if total <= target:
        return
    total -= media.total_bytes(ROOT)
''',
     "evict head"),
    ("        total = total_size() - video.total_bytes(ROOT)\n",
     "        total = total_size() - media.total_bytes(ROOT)\n",
     "evict loop"),
    # 5. _read_body: Gate VOR dem Lesen (vorher: unbegrenzt in den RAM)
    ('''    def _read_body(self):
        length = self.headers.get("Content-Length")
        if length is None:
            return None
        return self.rfile.read(int(length))
''',
     '''    def _read_body(self):
        """The whole request body (multipart paths). None when there is no
        Content-Length — or when the request was already answered: since
        1.75.0 the body is gated BEFORE it is read (it used to be read
        whole at any size). Over the largest single-file cap plus
        envelope -> 413. Above the ordinary cap without a free big-upload
        slot -> 429 + Retry-After (the body would sit whole in memory).
        Callers return on None."""
        length = self.headers.get("Content-Length")
        if length is None:
            return None
        length = int(length)
        if length > media.max_body_bytes():
            return self._err(413, "too large: multipart bodies above "
                                  f"{media.human(media.max_body_bytes())} are rejected "
                                  f"(audio files up to {media.human(media.AUDIO_MAX_FILE)}, "
                                  f"everything else {media.human(MAX_FILE)})")
        if length > MAX_FILE and not media.acquire_big():
            return self._err(429, "large upload slots busy",
                             retry_after=media.BIG_RETRY_AFTER,
                             hint="bodies above the ordinary file size are read whole into memory; "
                                  "only a few fit at once — retry unchanged after Retry-After "
                                  f"({PUBLIC_BASE}/help/audio)")
        if length > MAX_FILE:
            self._big_slot = True
        return self.rfile.read(length)
''',
     "_read_body gate"),
    # 6. Raw-Body-Upload: Kappe nach Typ, Slot fuer grosse Koerper
    ('''        length = int(length)
        if length > MAX_FILE:
            return self._err(413, f"too large (max {MAX_FILE // (1024 * 1024)}MB)")
        data = self.rfile.read(length)
        if name_hint:
            ctype = mimetypes.guess_type(name_hint)[0] or "application/octet-stream"
''',
     '''        length = int(length)
        cap = media.cap_for(mimetypes.guess_type(name_hint)[0] if name_hint else None)
        if length > cap:
            return self._err(413, f"too large (max {media.human(cap)})")
        if length > MAX_FILE and not media.acquire_big():     # 1.75.0: Hoerbuch-Koerper sitzen ganz im RAM
            return self._err(429, "large upload slots busy",
                             retry_after=media.BIG_RETRY_AFTER,
                             hint="bodies above the ordinary file size are read whole into memory; "
                                  "only a few fit at once — retry unchanged after Retry-After "
                                  f"({PUBLIC_BASE}/help/audio)")
        if length > MAX_FILE:
            self._big_slot = True
        data = self.rfile.read(length)
        if name_hint:
            ctype = mimetypes.guess_type(name_hint)[0] or "application/octet-stream"
''',
     "raw upload cap + slot"),
    # 7. _store: Typ aus dem Namen, Kappe nach Typ, Ring nach Kind
    ('''        if len(data) > MAX_FILE:
            return self._err(413, f"too large (max {MAX_FILE // (1024 * 1024)}MB)")
        if video.is_video(ctype) and not video.fits(len(data)):
            # 1.73.0: nie aufnehmen und im selben Atemzug wieder evicten
            return self._err(
                413, f"too large for the video ring (max {video.human(video.VIDEO_POOL)})",
                hint="a clip larger than the whole video budget is not stored; "
                     f"see {PUBLIC_BASE}/help/videos")
        if not skip_guard:
''',
     '''        # 1.75.0: ein Browser labelt .m4b gern als application/octet-stream —
        # der Name eines Medienfiles weiss es besser. Alles andere bleibt.
        ctype = media.effective_ctype(ctype, name_hint) or "application/octet-stream"
        _kind = media.kind(ctype)
        _cap = media.cap_for(ctype)
        if len(data) > _cap:
            return self._err(413, f"too large (max {media.human(_cap)})")
        if _kind and not media.fits(_kind, len(data)):
            # 1.73.0: nie aufnehmen und im selben Atemzug wieder evicten
            return self._err(
                413, f"too large for the {_kind} ring (max {media.human(media.pool(_kind))})",
                hint=f"a file larger than the whole {_kind} budget is not stored; "
                     f"see {PUBLIC_BASE}/help/{'videos' if _kind == 'video' else 'audio'}")
        if not skip_guard:
''',
     "_store caps"),
    ('''        if video.is_video(meta["ctype"]):
            video.evict(ROOT)        # 1.73.0: eigener Ring, round robin
''',
     '''        if _kind:
            media.evict(ROOT, _kind)     # 1.73.0/1.75.0: eigener Ring je Kind, round robin
''',
     "_store ring evict"),
    # 8. Bundle-Part: die 5-MB-Kappe gilt pro Part — Audio einzeln hochladen
    ('''            if len(d) > MAX_FILE:
                return self._err(413, f"too large (max {MAX_FILE // (1024 * 1024)}MB): {safe}")
''',
     '''            if len(d) > MAX_FILE:
                _hint = None
                if media.is_media(media.effective_ctype(c, safe)):
                    # 1.75.0: die Audio-Kappe gilt fuer EINZELNE Dateien, nicht fuer Bundle-Parts
                    _hint = (f"the {MAX_FILE // (1024 * 1024)}MB cap is per bundle part — upload audiobook "
                             f"chapters one file at a time (single audio files may be up to "
                             f"{media.human(media.AUDIO_MAX_FILE)}); see {PUBLIC_BASE}/help/audio")
                return self._err(413, f"too large (max {MAX_FILE // (1024 * 1024)}MB): {safe}",
                                 hint=_hint)
''',
     "bundle part hint"),
    # 9. /api: Audio-Ring + Audio-Kappe als Live-Werte
    ('''            "video_pool_bytes": video.VIDEO_POOL,
''',
     '''            "video_pool_bytes": media.VIDEO_POOL,
            "audio_pool_bytes": media.AUDIO_POOL,
            "audio_max_file_bytes": media.AUDIO_MAX_FILE,
''',
     "/api audio keys"),
    # 10. HELP limits: Audio-Zeile
    ('''  robin: the oldest upload is evicted first when full (/help/videos)
''',
     '''  robin: the oldest upload is evicted first when full (/help/videos)
- Audio:         {AUDIO_MAX_FILE_MB} MB per file (audiobooks — everything
  else {MAX_FILE_MB} MB), own {AUDIO_POOL_H} ring buffer, same round robin
  (/help/audio)
''',
     "HELP limits audio"),
    # 11. HELP-Index: Topic "audio" nach "videos"
    ('''# 1.73.0: Video-Ring — eigener GB-Puffer, Round-Robin-Eviction (throway/video.py)
HELP.update(video.HELP_TOPICS)
HELP_ORDER.append("videos")
''',
     '''# 1.73.0: Video-Ring — eigener GB-Puffer, Round-Robin-Eviction (throway/media.py)
# 1.75.0: Audio (Hörbücher) — eigener Ring je Kind, 64 MB pro Datei
HELP.update(media.HELP_TOPICS)
HELP_ORDER.append("videos")
HELP_ORDER.append("audio")
''',
     "HELP_ORDER audio"),
    # 12. Homepage: Medien je Kind zaehlen, Audio-Kappe in den Stats
    ('''        video_files = 0
        video_bytes = 0
        for f in os.listdir(ROOT):
            if f.endswith(".meta") or not os.path.isfile(os.path.join(ROOT, f)):
                continue
            if video.is_video_file(ROOT, f):      # 1.73.0: eigener Ring, eigener Meter
                video_files += 1
                video_bytes += os.path.getsize(os.path.join(ROOT, f))
                continue
''',
     '''        media_n = {"video": 0, "audio": 0}
        media_b = {"video": 0, "audio": 0}
        for f in os.listdir(ROOT):
            if f.endswith(".meta") or not os.path.isfile(os.path.join(ROOT, f)):
                continue
            _k = media.kind_of_file(ROOT, f)      # 1.73.0/1.75.0: eigener Ring je Kind, eigener Meter
            if _k:
                media_n[_k] += 1
                media_b[_k] += os.path.getsize(os.path.join(ROOT, f))
                continue
''',
     "_index media split"),
    ('''            "video_files_now": video_files,
            "video_bytes_now": video_bytes,
            "video_pool_size": video.VIDEO_POOL,
''',
     '''            "video_files_now": media_n["video"],
            "video_bytes_now": media_b["video"],
            "video_pool_size": media.VIDEO_POOL,
            "audio_files_now": media_n["audio"],
            "audio_bytes_now": media_b["audio"],
            "audio_pool_size": media.AUDIO_POOL,
            "max_audio_mb": media.AUDIO_MAX_FILE // (1024 * 1024),
''',
     "_index media stats"),
    # 13. Inline: Audio spielt im nativen Audioplayer
    ('''    "video/",       # 1.74.0: nativer Player im Browser (Play/Seek braucht Range -> _serve_file)
''',
     '''    "video/",       # 1.74.0: nativer Player im Browser (Play/Seek braucht Range -> _serve_file)
    "audio/",       # 1.75.0: nativer Audioplayer (Hörbücher) — Range/206 wie Video
''',
     "INLINE_TYPES audio"),
    ('''            if ctype.startswith("video/"):
                # 1.74.0: im nativen Player oeffnen, Name fuer "sichern" behalten
''',
     '''            if ctype.startswith(("video/", "audio/")):
                # 1.74.0/1.75.0: im nativen Player oeffnen, Name fuer "sichern" behalten
''',
     "_serve_file inline media"),
    # 14. Slot wird am Ende des Requests frei — auch im Fehlerfall
    ('''    def send_response(self, code, message=None):
        self._last_status = code
        super().send_response(code, message)
''',
     '''    def handle_one_request(self):
        """1.75.0: ein Request-Koerper ueber der ordinary Kappe hat einen
        Big-Upload-Slot (RAM) belegt — er wird frei, sobald der Request
        abgearbeitet ist und seine Bytes aus dem Frame sind, im
        Fehlerfall genauso."""
        try:
            super().handle_one_request()
        finally:
            if getattr(self, "_big_slot", False):
                self._big_slot = False
                media.release_big()

    def send_response(self, code, message=None):
        self._last_status = code
        super().send_response(code, message)
''',
     "handle_one_request slot release"),
    # 15. ?url= Import: die groesste Kappe erlaubt, _store entscheidet nach Typ
    ("            data, fname, ctype = _fetch_remote(raw)\n",
     "            data, fname, ctype = _fetch_remote(raw, max_bytes=media.max_body_bytes())   # 1.75.0\n",
     "url import cap"),
    # 16. Version
    ('VERSION = "1.74.1"\n', 'VERSION = "1.75.0"\n', "VERSION"),
])

apply(os.path.join(HERE, "throway", "contract.py"), [
    ("    from throway import comments, dirs, pics, video\n    return {\n",
     "    from throway import comments, dirs, pics, media\n    return {\n",
     "limits import media"),
    ('''        # 1.73.0: Video-Ring (throway/video.py) — Budget als Bytes + menschenlesbar
        "VIDEO_POOL_BYTES": video.VIDEO_POOL,
        "VIDEO_POOL_H": video.human(video.VIDEO_POOL),
''',
     '''        # 1.73.0/1.75.0: Medien-Ringe (throway/media.py) — Budgets + Kappen, Bytes + menschenlesbar
        "VIDEO_POOL_BYTES": media.VIDEO_POOL,
        "VIDEO_POOL_H": media.human(media.VIDEO_POOL),
        "AUDIO_POOL_BYTES": media.AUDIO_POOL,
        "AUDIO_POOL_H": media.human(media.AUDIO_POOL),
        "AUDIO_MAX_FILE_BYTES": media.AUDIO_MAX_FILE,
        "AUDIO_MAX_FILE_MB": media.AUDIO_MAX_FILE // (1024 * 1024),
''',
     "limits audio keys"),
])

apply(os.path.join(HERE, "scripts", "gen-api-md.py"), [
    ('''        f"| Max file size | {lim['MAX_FILE_MB']} MB |",
''',
     '''        f"| Max file size | {lim['MAX_FILE_MB']} MB — audio files (audiobooks) up to {lim['AUDIO_MAX_FILE_MB']} MB |",
''',
     "gen row max file"),
    ('''links play inline in the browser (Range/206, since 1.74.0) (see [Videos](#videos--ring-buffer-since-1730)) |",
''',
     '''links play inline in the browser (Range/206, since 1.74.0) (see [Videos](#videos--ring-buffer-since-1730)) |",
        f"| Audio pool | own {lim['AUDIO_POOL_H']} ring buffer for `audio/*` single files (mp3, m4a/m4b, ogg, flac, wav …) — {lim['AUDIO_MAX_FILE_MB']} MB per file, same round robin; links play inline in the native audio player (since 1.75.0; see [Audio](#audio--audiobooks-since-1750)) |",
''',
     "gen row audio"),
])

print("1.75.0: store.py / contract.py / gen-api-md.py gepatcht")
