"""index — the throway homepage (upload UI under /).

Pure presentation module (mdrender precedent, 1.51.0): page(stats)
assembles the whole homepage HTML from a flat stats dict — no I/O, no
handler, no kit. store.py gathers the engine state (pool fill, session
counters, agent description, config) and sends the result.

stats contract (all keys required):
    files_now, bytes_now     current single files in the throwaway pool
    pool_size                THROW_POOL_SIZE (bytes) — pool meter denominator
    video_files_now, video_bytes_now, video_pool_size
    audio_files_now, audio_bytes_now, audio_pool_size
                             the media rings (1.73.0 video, 1.75.0 audio) —
                             one meter line per ring; optional: a ring
                             without budget renders no line (tests)
    max_audio_mb             AUDIO_MAX_FILE in MB (1.75.0) — data-max-audio-mb
                             for the JS + the limits line; optional
    since_files, since_bytes session counters (since server start)
    version, ttl_hours       live config values (badge + ttl defaults)
    prefix                   route prefix (PUBLIC_BASE-relative links)
    max_mb                   MAX_FILE in MB — substituted into the JS
    agent_description        plain text (the HELP-assembled agent copy);
                             page() HTML-escapes it

Everything below the interface is implementation; unit tests drive
page() directly (tests/test_index.py), behavior tests stay on HTTP.
"""
import html as _html
import json as _json

from throway import og as _og

DROPZONE_VERSION = "5.9.3"
DROPZONE_CSS = f"https://cdn.jsdelivr.net/npm/dropzone@{DROPZONE_VERSION}/dist/min/dropzone.min.css"
DROPZONE_JS = f"https://cdn.jsdelivr.net/npm/dropzone@{DROPZONE_VERSION}/dist/min/dropzone.min.js"
# 1.63.0: QR-Code im Ergebnis (Desktop -> Handy), progressive enhancement wie Dropzone
QR_JS = "https://cdn.jsdelivr.net/npm/qrcodejs@1.0.0/qrcode.min.js"

# same mobile/tint metas as store._META_MOBILE (shared presentation
# constant; joins the shared-mechanics theme when candidate 4 lands)
_META_MOBILE = ("<meta name=viewport content='width=device-width,initial-scale=1'>"
                "<meta name=theme-color content='#2563eb'>")

_INDEX_JS_URL = "index.js"

_INDEX_CSS_URL = "index.css"

def _fmt_size(n):
    """Format bytes with a sensible unit: B, kB, MB, GB (own copy, like
    pics._fmt — presentation formatter per module)."""
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} kB"
    if n < 1024 * 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    return f"{n / (1024 * 1024 * 1024):.1f} GB"


def _media_ring_lines(stats):
    """1.73.0/1.75.0: one line per media ring (video, audio) under the pool
    meter — media never counts against the throwaway pool. A ring without
    a budget in the stats renders no line (tests, older callers)."""
    out = []
    for key, singular, plural in (("video", "video", "videos"), ("audio", "audio", "audio")):
        pool = stats.get(key + "_pool_size") or 0
        if not pool:
            continue
        n = stats.get(key + "_files_now") or 0
        b = stats.get(key + "_bytes_now") or 0
        out.append(f"<div class='sub' title='{key} ring: {_fmt_size(b)} of {_fmt_size(pool)} — "
                   f"oldest upload evicted first'>{n} {singular if n == 1 else plural} · ring "
                   f"{_fmt_size(b)} / {_fmt_size(pool)}</div>")
    return "".join(out)


def _public_discovery(stats, prefix):
    """1.77.0: Google-style public search bar + Latest uploads & Most accessed
    public docs right on the homepage (strictly listed=1 objects only)."""
    latest = stats.get("latest_public") or []
    popular = stats.get("popular_public") or []

    def _rows(items, show_views=False):
        if not items:
            return "<li class='pempty'>No public uploads yet — tick <b>public</b> below to list yours.</li>"
        out = []
        for e in items:
            kind = _html.escape(e.get("kind") or "file")
            fam = _html.escape(e.get("family") or kind)
            lbl = kind if kind in ("dir", "bundle", "gallery") else fam
            name = _html.escape(e.get("name") or e.get("id") or "")
            url = _html.escape(e.get("url") or "#")
            if show_views:
                v = int(e.get("views") or 0)
                meta = f"{v} {'view' if v == 1 else 'views'}"
            else:
                meta = _html.escape(e.get("detail") or "")
            obj_id = _html.escape(e.get("id") or "")
            out.append(
                f"<li><span class='pbadge pb-{kind}'>{lbl}</span>"
                f"<a href='{url}' title='{name}'>{name}</a>"
                f"<span class='pmeta'>{meta}</span>"
                f"<button type='button' class='pflag' data-flag-kind='{kind}' data-flag-id='{obj_id}' "
                f"title='Flag as spam' aria-label='Flag as spam'>&#9873;</button></li>"
            )
        return "".join(out)

    return (
        f"<section class='discover' aria-label='Public search and highlights'>"
        f"<form class='gsearch' id='homeSearchForm' method='get' action='{prefix}/browse' role='search'>"
        f"<svg class='gicon' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' "
        f"stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'>"
        f"<circle cx='11' cy='11' r='8'/><path d='m21 21-4.35-4.35'/></svg>"
        f"<input type='search' id='homeSearch' name='q' "
        f"placeholder='Search public files, dirs, bundles &amp; galleries…' "
        f"autocomplete='off' spellcheck='false' enterkeyhint='search' aria-label='Search public documents'>"
        f"<button type='button' class='gclear' id='homeSearchClear' aria-label='Clear search' hidden>&times;</button>"
        f"<kbd class='gkbd' aria-hidden='true' title='Press / to search'>/</kbd>"
        f"<button type='submit' class='gsub'>Search</button>"
        f"</form>"
        f"<div class='pubgrid'>"
        f"<div class='pubcard' id='latestUploads'>"
        f"<div class='pubhead'><b>Latest uploads</b><a href='{prefix}/browse'>all &#8594;</a></div>"
        f"<ul class='publist'>{_rows(latest, show_views=False)}</ul>"
        f"</div>"
        f"<div class='pubcard' id='mostAccessed'>"
        f"<div class='pubhead'><b>Most accessed docs</b><a href='{prefix}/browse?sort=views'>all &#8594;</a></div>"
        f"<ul class='publist'>{_rows(popular, show_views=True)}</ul>"
        f"</div>"
        f"</div>"
        f"</section>"
    )


def page(stats):
    """Render the homepage as one HTML string (pure — see module docstring)."""
    files_now = stats["files_now"]
    bytes_now = stats["bytes_now"]
    pool_size = stats["pool_size"]
    since_files = stats["since_files"]
    since_bytes = stats["since_bytes"]
    version = stats["version"]
    ttl_hours = stats["ttl_hours"]
    prefix = stats["prefix"]
    public_base = (stats.get("public_base") or "https://skale.dev/throway").rstrip("/")
    canonical = public_base + "/"
    og_image = _og.OG_IMAGE
    seo_title = "throway — Disposable File Sharing, Temp URLs & Agent API"
    seo_desc = (
        f"Free disposable file sharing without signup. Upload files, folders, Markdown docs, "
        f"or event photo galleries for a {ttl_hours}h temp URL — with a plain curl & AI agent API."
    )
    ld_json = _json.dumps({
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebApplication",
                "name": "throway",
                "url": canonical,
                "description": seo_desc,
                "applicationCategory": "UtilitiesApplication",
                "operatingSystem": "Any",
                "softwareVersion": version,
                "isAccessibleForFree": True,
                "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
                "featureList": [
                    f"Disposable file uploads ({ttl_hours}h default, up to 14d with free account)",
                    "Multi-file static web bundles under one URL",
                    "Collaborative workspace dirs with 7-day sliding lifetime and edit history",
                    "Markdown rendering, split editor, and element-bound review comments",
                    "Inline video and 64 MB audiobook playback with HTTP Range/206 seeking",
                    "Event photo galleries with lossless EXIF stripping, likes, and stars",
                    "Self-describing JSON API and plain-text curl guide for AI agents",
                ],
                "sameAs": ["https://github.com/devskale/throway"],
                "publisher": {"@type": "Organization", "name": "skale.dev", "url": "https://skale.dev/"},
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": "Do I need an account to upload files to throway?",
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": f"No. Anyone can upload files, bundles, folders, or photo galleries without signup. Files expire after {ttl_hours} hours and folders after 7 days; a free email account unlocks lifetimes up to 14 days.",
                        },
                    },
                    {
                        "@type": "Question",
                        "name": "Are uploaded files public or indexed by search engines?",
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": "Uploads are unlisted by default and excluded from search engines so user files are never crawled or indexed. Only items explicitly marked public appear in the internal /browse search.",
                        },
                    },
                    {
                        "@type": "Question",
                        "name": "Can curl scripts and AI agents use throway?",
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": "Yes. Non-browser clients receive a plain-text guide at /, a live machine-readable contract at /api, modular /help/<topic> docs, ETag/If-Match optimistic concurrency, and stable error codes.",
                        },
                    },
                ],
            },
        ],
    }).replace("<", "\\u003c")
    pct = 100.0 * bytes_now / pool_size
    audio_note = f" &#183; audio up to {stats['max_audio_mb']} MB" if stats.get("max_audio_mb") else ""
    h = ("<!doctype html><html lang=en><head><meta charset=utf-8>"
         f"{_META_MOBILE}"
         f"<title>{_html.escape(seo_title)}</title>"
         f"<meta name=description content='{_html.escape(seo_desc, quote=True)}'>"
         f"<link rel=canonical href='{_html.escape(canonical, quote=True)}'>"
         f"<link rel=sitemap type='application/xml' href='{prefix}/sitemap.xml'>"
         f"<link rel=alternate type='application/json' title='Machine-readable API contract' href='{_html.escape(public_base + '/api', quote=True)}'>"
         f"<link rel=alternate type='text/plain' title='Agent usage guide' href='{_html.escape(public_base + '/write_for_agents', quote=True)}'>"
         "<meta property=og:type content=website>"
         "<meta property=og:site_name content='skale.dev Apps'>"
         f"<meta property=og:title content='{_html.escape(seo_title, quote=True)}'>"
         f"<meta property=og:description content='{_html.escape(seo_desc, quote=True)}'>"
         f"<meta property=og:url content='{_html.escape(canonical, quote=True)}'>"
         f"<meta property=og:image content='{_html.escape(og_image, quote=True)}'>"
         "<meta property=og:image:alt content='throway disposable file sharing and agent workspace'>"
         "<meta name=twitter:card content=summary_large_image>"
         f"<meta name=twitter:title content='{_html.escape(seo_title, quote=True)}'>"
         f"<meta name=twitter:description content='{_html.escape(seo_desc, quote=True)}'>"
         f"<meta name=twitter:image content='{_html.escape(og_image, quote=True)}'>"
         f"<script type='application/ld+json'>{ld_json}</script>"
         f"<link rel=stylesheet href='{DROPZONE_CSS}'>"
         f"<link rel=stylesheet href='{prefix}/assets/{_INDEX_CSS_URL}?v={version}'>"
         f"</head><body><main data-max-mb={stats['max_mb']} data-max-audio-mb={stats.get('max_audio_mb') or 0}>"
         f"<header><div class='brand'><h1>throway<span class='dot'>.</span></h1></div>"
         "<div class='hauth'>"
         "<div id='hauthAnon' class='hrow'>"
         "<button type=button class='hbtn ghost' id='hLogin'>Log in</button>"
         "<button type=button class='hbtn pill' id='hReg'>Register</button>"
         "</div>"
         "<button type=button class='chip' id='hauthUser' hidden>"
         "<span class='avatar' id='hAvatar'>?</span><span id='hWho'></span>"
         "<span class='chev'>&#9662;</span></button>"
         "<div class='pop' id='authPop' hidden>"
         "<div class='pophead'><b id='popTitle'>Log in</b>"
         "<button type=button class='popx' id='popClose' aria-label='close'>&#10005;</button></div>"
         "<div class='popmenu' id='chipMenu' hidden>"
         "<div class='who'><span class='avatar big' id='mAvatar'></span><div><div id='mWho'></div>"
         "<small>ttl up to 14d unlocked</small></div></div>"
         "<button type=button class='menubtn' id='hLogout'>Log out</button>"
         "</div>"
         "<div class='popform' id='popForm'>"
         "<input id='acctEmail' type='email' placeholder='you@example.org' autocomplete='email'>"
         "<input id='acctPass' type='password' placeholder='passphrase (8+ chars)' autocomplete='current-password'>"
         "<button type=button class='hbtn pill go' id='popGo'>Log in</button>"
         "<div class='hint' id='acctMsg'></div>"
         "<button type=button class='switch' id='popSwitch'>no account? register</button>"
         "</div>"
         "</div>"
         "</div></header>"
         "<p class='lede'>Upload a file, a folder or a photo gallery and share the link — it"
         " deletes itself afterwards. No account needed; a free one keeps links alive longer."
         " Nothing here is private or permanent.</p>"
         + _public_discovery(stats, prefix) +
         "<ul class='feats'>"
         "<li><b>Files</b> — one link per upload<small>images and text open right in the browser; several files become one bundle link</small></li>"
         "<li><b>Bundles</b> — many files, one link<small>a mini website (index.html) just works; everyone else gets a zip</small></li>"
         "<li><b>Dirs</b> — a folder link you keep adding to<small>lives 7 days, every change extends it; every edit is in the history; free account: up to 14 days</small></li>"
         "<li><b>Pics</b> — a photo gallery for an event<small>guests upload from their phones, images live 90 days, you get an admin link</small>"
         "<a class='more' href='" + prefix + "/pics'>browse galleries</a></li>"
         "</ul>"
         "<div class='uploader'>"
         "<div class='tabs' role='tablist' aria-label='Upload type'>"
         "<button type=button role=tab id=tab-files data-mode=files aria-controls=panel-files aria-selected=true tabindex=0>Files</button>"
         "<button type=button role=tab id=tab-text data-mode=text aria-controls=panel-text aria-selected=false tabindex=-1>Text</button>"
         "<button type=button role=tab id=tab-link data-mode=link aria-controls=panel-link aria-selected=false tabindex=-1>Link</button>"
         "<button type=button role=tab id=tab-gallery data-mode=gallery aria-controls=panel-gallery aria-selected=false tabindex=-1>Pics</button>"
         "</div>"
         "<div class='panel' id='panel-files' role='tabpanel' aria-labelledby='tab-files'>"
         "<div id='drop' class='dropzone'>"
         "<div class='dz-message'>"
         "<div class='big'>Choose files — or drop them here</div>"
         "<div class='sub'>one or many files <span class='pastehint'>&#183; paste an image with &#8984;V / Ctrl+V</span></div>"
         "</div></div>"
         # 1.60.0: No-JS-Fallback — Dropzone kommt aus einem CDN; ohne JS/CDN
         # blieb der Files-Tab tot. Plain-Formular (Dateien only), per
         # html.js ausgeblendet (index.js setzt die Klasse).
         "<form class='plain' method='post' enctype='multipart/form-data' action='" + prefix + "/'>"
         "<input type='file' name='f' multiple required>"
         "<button type='submit'>Upload</button>"
         "<span class='hint'>no-JavaScript fallback: one file = share URL, many = bundle</span>"
         "</form>"
         "<div class='controls'>"
         "<button id='up'>Upload</button>"
         "<label class='mode'><input type='checkbox' id='dirMode'>create a <b>dir</b></label>"
         "<label class='mode'><input type='checkbox' id='onceSel'>download <b>once</b></label>"
         "<label class='mode' title='list this upload in the public index /browse — anyone can find and open it'><input type='checkbox' id='pubSel'><b>public</b></label>"
         "<label class='mode'>live <select id='ttlSel'>"
         "<option value=''>" + str(ttl_hours) + "h (default)</option>"
         "<option value='24h'>24h</option>"
         "<option value='7d'>7d</option>"
         "<option value='14d'>14d (max)</option>"
         "</select></label>"
         "</div>"
         "<div class='shareline'><label class='mode'>share name</label>"
         "<input id='shareSel' placeholder='optional, e.g. my-note' maxlength=32>"
         "<span class='hint'>a memorable link instead of a random one, e.g. my-note</span>"
         "</div>"
         f"<div class='limits'>{stats['max_mb']} MB per file{audio_note} &#183; lives 4 h &#183; <a href='{prefix}/help/account'>free account</a>: up to 14 days</div>"
         "</div>"
         "<div class='panel' id='panel-text' role='tabpanel' aria-labelledby='tab-text' hidden>"
         "<textarea id='createText' placeholder='Paste or type text to share…' rows=8></textarea>"
         "<div class='createbar'>"
         "<input id='createName' placeholder='filename (optional, e.g. note.txt)' style='flex:1;min-width:180px'>"
         "<label class='mode' title='the file auto-deletes after the first download'><input type='checkbox' id='createOnce'>download once</label>"
         "<label class='mode' title='list this text in the public index /browse'><input type='checkbox' id='createPub'>public</label>"
         "<label class='mode'>live <select id='createTtl'>"
         "<option value=''>" + str(ttl_hours) + "h (default)</option>"
         "<option value='24h'>24h</option>"
         "<option value='7d'>7d</option>"
         "<option value='14d'>14d (max)</option>"
         "</select></label>"
         "<button id='create'>Create</button>"
         "</div>"
         "<div class='shareline'><label class='mode'>share name</label>"
         "<input id='createShare' placeholder='optional, e.g. my-note' maxlength=32>"
         "<span class='hint'>a memorable link instead of a random one, e.g. my-note</span>"
         "</div>"
         f"<div class='limits'>becomes a text file with its own link &#183; lives 4 h &#183; <a href='{prefix}/help/account'>free account</a>: up to 14 days</div>"
         "</div>"
         "<div class='panel' id='panel-link' role='tabpanel' aria-labelledby='tab-link' hidden>"
         "<div class='linkrow'>"
         "<input id='linkUrl' type='url' placeholder='https://example.com/page-or-file'>"
         "<input id='linkName' placeholder='filename (optional)'>"
         "<button id='linkGo'>Import</button>"
         "</div>"
         "<div class='limits'>the server fetches the URL and hosts it here &#183; &#8804; 5 MB, public http(s) URLs only &#183; lives 4h</div>"
         "</div>"
         "<div class='panel' id='panel-gallery' role='tabpanel' aria-labelledby='tab-gallery' hidden>"
         "<div class='galbar'>"
         "<input id='galName' type='text' placeholder='gallery name, e.g. hochzeit-2026' maxlength=80>"
         "<label class='mode'><input type='checkbox' id='galListed'> listed</label>"
         "<button type=button id='galCreate' title='create the gallery now — you can add images any time'>Create gallery</button>"
         "<a class='mode' href='" + prefix + "/pics' style='color:var(--accent);text-decoration:none'>all galleries &#8594;</a>"
         "</div>"
         "<div id='galDrop' class='minidrop'>"
         "<svg viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true' style='width:32px;height:32px;display:block;margin:0 auto .35rem;color:var(--accent)'>"
         "<rect x='3' y='3' width='18' height='18' rx='2'/><circle cx='8.5' cy='8.5' r='1.5'/>"
         "<path d='M21 15l-5-5L5 21'/></svg>"
         "<div class=big>Drop images here, or click to choose</div>"
         "<div class=sub>JPG · PNG · WebP · GIF · HEIC — max 30 MB, downscaled to 2048 px · or just paste (⌘/Ctrl+V)</div>"
         "</div>"
         "<input id='galFile' type='file' accept='image/*' multiple class=srinput>"
         "<div id='galRows'></div>"
         "<div id='galResult'></div>"
         "<div class='limits'>max 30 MB per image, downscaled in your browser to &#8804; 2048 px &#183; images live 90 days &#183; you get a private admin link (hide / delete / reorder)</div>"
         "</div>"
         "</div>"
         "<div id='status'></div>"
         "<div id='result'></div>"
         "<div class='stats'>"
         f"<div class='stat'><b>{files_now}</b><span>{'file' if files_now == 1 else 'files'}</span>"
         f"<div class='sub'>{_fmt_size(bytes_now)}</div>"
         f"<div class='meter' title='pool: {_fmt_size(bytes_now)} of {_fmt_size(pool_size)}'><i style='width:{min(100, pct) if pct >= 2 else (2 if bytes_now > 0 else 0):.0f}%'></i></div>"
         f"{_media_ring_lines(stats)}"
         f"<div class='when'>now</div></div>"
         f"<div class='stat'><b>{since_files}</b><span>{'file' if since_files == 1 else 'files'}</span>"
         f"<div class='sub'>{_fmt_size(since_bytes)}</div>"
         f"<div class='when'>since start</div></div>"
         "</div>"
         "<nav class='links' aria-label='Footer navigation'>"
         f"<a href='{prefix}/pics'>pics</a>"
         f"<a href='{prefix}/browse'>public</a>"
         f"<a href='{prefix}/api'>API</a>"
         f"<a href='{prefix}/help'>help</a>"
         f"<a href='{prefix}/write_for_agents'>for agents</a>"
         f"<a href='{prefix}/releases'>releases</a>"
         f"<a href='{prefix}/report'>report abuse</a>"
         "<a href='https://github.com/devskale/throway' target='_blank' rel='noopener noreferrer'>GitHub</a>"
         f"<span class='version'>v{version}</span>"
         "</nav>"
         "<details class='agents'><summary>Agent info — this page is machine-readable</summary><pre>" + _html.escape(stats["agent_description"]) + "</pre></details>"
         f"<script src='{DROPZONE_JS}'></script>"
         f"<script src='{QR_JS}'></script>"
         f"<script src='{prefix}/assets/{_INDEX_JS_URL}?v={version}' defer></script>"
         "</main></body></html>")
    return h
