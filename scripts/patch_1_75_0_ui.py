#!/usr/bin/env python3
"""1.75.0 — Homepage: Audio-Kappe in der Dropzone, Player-Vorschau im
Ergebnis, Ring-Zeilen je Kind (throway/index.py + static/index.js).

Jeder Anker muss exakt 1x vorkommen. Ausfuehren:
    python3 scripts/patch_1_75_0_ui.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch import apply  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

OLD_FN = (
    "def _video_ring_line(stats):\n"
    "    \"\"\"1.73.0: the video ring's own line under the pool meter — videos never\n"
    "    count against the throwaway pool. Empty when the stats carry no ring.\"\"\"\n"
    "    vpool = stats.get(\"video_pool_size\") or 0\n"
    "    if not vpool:\n"
    '        return ""\n'
    "    vbytes = stats.get(\"video_bytes_now\") or 0\n"
    "    vfiles = stats.get(\"video_files_now\") or 0\n"
    '    n = "video" if vfiles == 1 else "videos"\n'
    "    return (f\"<div class='sub' title='video ring: {_fmt_size(vbytes)} of {_fmt_size(vpool)} — \"\n"
    "            f\"oldest upload evicted first'>{vfiles} {n} · ring {_fmt_size(vbytes)} / {_fmt_size(vpool)}</div>\")\n"
)
NEW_FN = (
    "def _media_ring_lines(stats):\n"
    "    \"\"\"1.73.0/1.75.0: one line per media ring (video, audio) under the pool\n"
    "    meter — media never counts against the throwaway pool. A ring without\n"
    "    a budget in the stats renders no line (tests, older callers).\"\"\"\n"
    "    out = []\n"
    '    for key, singular, plural in (("video", "video", "videos"), ("audio", "audio", "audio")):\n'
    '        pool = stats.get(key + "_pool_size") or 0\n'
    "        if not pool:\n"
    "            continue\n"
    '        n = stats.get(key + "_files_now") or 0\n'
    '        b = stats.get(key + "_bytes_now") or 0\n'
    "        out.append(f\"<div class='sub' title='{key} ring: {_fmt_size(b)} of {_fmt_size(pool)} — \"\n"
    "                   f\"oldest upload evicted first'>{n} {singular if n == 1 else plural} · ring \"\n"
    "                   f\"{_fmt_size(b)} / {_fmt_size(pool)}</div>\")\n"
    '    return "".join(out)\n'
)

OLD_JS_MAX = "  var MAX_MB = +(document.querySelector('main') && document.querySelector('main').dataset.maxMb) || 5;\n"
NEW_JS_MAX = OLD_JS_MAX + (
    "  /* 1.75.0: audiobooks (audio/*) may exceed the ordinary cap — the server's\n"
    "     audio cap comes from the page (data-max-audio-mb); every other file keeps MAX_MB. */\n"
    "  var MAX_AUDIO_MB = +(document.querySelector('main') && document.querySelector('main').dataset.maxAudioMb) || MAX_MB;\n"
    "  var AUDIO_NAME = /\\.(mp3|m4a|m4b|aac|ogg|oga|opus|flac|wav)$/i;\n"
    "  function isAudioFile(file) { return /^audio\\//i.test(file.type || '') || AUDIO_NAME.test(file.name || ''); }\n"
)

OLD_JS_DZ = "    maxFilesize: MAX_MB,\n"
NEW_JS_DZ = (
    "    maxFilesize: MAX_AUDIO_MB,   /* 1.75.0: the largest cap; accept() keeps non-audio at MAX_MB */\n"
    "    accept: function (file, done) {\n"
    "      if (file.size > MAX_MB * 1024 * 1024 && !isAudioFile(file)) {\n"
    "        return done(this.options.dictFileTooBig\n"
    "          .replace('{{filesize}}', Math.round(file.size / 1024 / 1024))\n"
    "          .replace('{{maxFilesize}}', MAX_MB));\n"
    "      }\n"
    "      done();\n"
    "    },\n"
)

OLD_JS_RES = (
    "      html += row('Name', esc(d.name)) + row('Size', d.size + ' B') +\n"
    "              row('Type', esc(d.content_type)) +\n"
    "              row('Expires', fmtWhen(d.expires_at));\n"
    "    }\n"
)
NEW_JS_RES = (
    "      html += row('Name', esc(d.name)) + row('Size', d.size + ' B') +\n"
    "              row('Type', esc(d.content_type)) +\n"
    "              row('Expires', fmtWhen(d.expires_at));\n"
    "      /* 1.75.0: Hoerbuch/Clip direkt anhoeren — der naechste Klick ist Play */\n"
    "      if (/^audio\\//.test(d.content_type)) {\n"
    "        html += '<audio controls preload=none src=\"' + esc(d.url) + '\" style=\"width:100%;margin:.4rem 0\"></audio>';\n"
    "      } else if (/^video\\//.test(d.content_type)) {\n"
    "        html += '<video controls preload=none src=\"' + esc(d.url) + '\" style=\"width:100%;max-height:320px;margin:.4rem 0\"></video>';\n"
    "      }\n"
    "    }\n"
)

apply(os.path.join(HERE, "throway", "index.py"), [
    ("    video_files_now, video_bytes_now, video_pool_size\n"
     "                             the video ring (1.73.0) — its own meter line;\n"
     "                             optional: missing/0 = no line (tests)\n",
     "    video_files_now, video_bytes_now, video_pool_size\n"
     "    audio_files_now, audio_bytes_now, audio_pool_size\n"
     "                             the media rings (1.73.0 video, 1.75.0 audio) —\n"
     "                             one meter line per ring; optional: a ring\n"
     "                             without budget renders no line (tests)\n"
     "    max_audio_mb             AUDIO_MAX_FILE in MB (1.75.0) — data-max-audio-mb\n"
     "                             for the JS + the limits line; optional\n",
     "docstring stats"),
    (OLD_FN, NEW_FN, "_media_ring_lines"),
    ("    pct = 100.0 * bytes_now / pool_size\n",
     "    pct = 100.0 * bytes_now / pool_size\n"
     "    audio_note = f\" &#183; audio up to {stats['max_audio_mb']} MB\" if stats.get(\"max_audio_mb\") else \"\"\n",
     "audio_note"),
    ("         f\"</head><body><main data-max-mb={stats['max_mb']}>\"\n",
     "         f\"</head><body><main data-max-mb={stats['max_mb']} data-max-audio-mb={stats.get('max_audio_mb') or 0}>\"\n",
     "data-max-audio-mb"),
    ("         f\"<div class='limits'>5 MB per file &#183; lives 4 h &#183; <a href='{prefix}/help/account'>free account</a>: up to 14 days</div>\"\n",
     "         f\"<div class='limits'>{stats['max_mb']} MB per file{audio_note} &#183; lives 4 h &#183; <a href='{prefix}/help/account'>free account</a>: up to 14 days</div>\"\n",
     "limits line"),
    ("         f\"{_video_ring_line(stats)}\"\n",
     "         f\"{_media_ring_lines(stats)}\"\n",
     "page ring lines"),
])

apply(os.path.join(HERE, "throway", "static", "index.js"), [
    (OLD_JS_MAX, NEW_JS_MAX, "MAX_AUDIO_MB"),
    (OLD_JS_DZ, NEW_JS_DZ, "dropzone accept"),
    (OLD_JS_RES, NEW_JS_RES, "showResult player"),
])
print("1.75.0: index.py / index.js gepatcht")
