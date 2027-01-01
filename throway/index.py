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

from throway import config, og as _og, theme

# same mobile/tint metas as store._META_MOBILE (shared presentation
# constant; joins the shared-mechanics theme when candidate 4 lands)
_META_MOBILE = ("<meta name=viewport content='width=device-width,initial-scale=1'>"
                "<meta name=theme-color content='" + theme.BRAND + "'>" + _og.icon_links())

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


def _status_line(stats):
    """1.84.0: one small line instead of the stat tiles — files in the pool,
    plus one entry per media ring that holds something."""
    n, b, pool = stats["files_now"], stats["bytes_now"], stats["pool_size"]
    out = [f"<span title='pool: {_fmt_size(b)} of {_fmt_size(pool)}'>"
           f"{n} {'file' if n == 1 else 'files'} stored &#183; {_fmt_size(b)} of {_fmt_size(pool)}</span>"]
    for key, singular, plural in (("video", "video", "videos"), ("audio", "audio", "audio")):
        ring = stats.get(key + "_pool_size") or 0
        n = stats.get(key + "_files_now") or 0
        if not ring or not n:
            continue
        b = stats.get(key + "_bytes_now") or 0
        out.append(f"<span title='{key} ring: {_fmt_size(b)} of {_fmt_size(ring)} — oldest upload "
                   f"evicted first'>{n} {singular if n == 1 else plural} &#183; "
                   f"{_fmt_size(b)} of {_fmt_size(ring)}</span>")
    return "".join(out)


def _params(ttl_hours):
    """1.99.8: the one small line of options for every tab. data-for names the
    tabs that show a field ("open" = a note anyone can edit). 1.99.11: it stands
    above the areas, because files are uploaded as soon as they are chosen."""
    def tick(el, tabs, text, title):
        return (f"<label class='mode' data-for='{tabs}' title='{title}'{'' if 'files' in tabs else ' hidden'}>"
                f"<input type='checkbox' id='{el}'>{text}</label>")

    def field(el, tabs, text, title, attrs):
        return (f"<label class='field' data-for='{tabs}' title='{title}'{'' if 'files' in tabs else ' hidden'}>{text} "
                f"<input id='{el}' autocomplete=off autocapitalize=off spellcheck=false {attrs}></label>")
    return (
        "<div class='optline' id='params'>"
        + field("ttlSel", "files text open link", "Keep", "Deleted after this time: 15m, 4h, 3d",
                f"class='ttl' list='ttls' maxlength=7 placeholder='{ttl_hours}h'")
        + field("viewsSel", "files text open link", "Views", f"Deleted after this many views, 1 to {config.VIEWS_MAX}. Empty: no limit",
                f"class='ttl num' inputmode=numeric maxlength={len(str(config.VIEWS_MAX))} placeholder='\u221e'")
        + tick("createOpen", "text open", "Anyone can edit", "Not encrypted; everybody with the link can change it")
        + tick("pubSel", "files open link gallery", "Public", "Anyone can find it under Public uploads")
        + tick("cmtSel", "files open", "Comments", "Anyone with the link can comment")
        + tick("dirMode", "files", "Folder", "You can add files later")
        + field("createName", "open", "File", "The ending decides how it is shown", "placeholder='note.md'")
        + field("shareSel", "files open", "Custom link", "Choose the end of the link: /d/my-files", "placeholder='my-files' maxlength=32")
        + "</div><datalist id='ttls'>" + "".join(f"<option>{_html.escape(c)}</option>" for c in config.TTL_CHOICES) + "</datalist>")


def _public_discovery(stats, prefix):
    """Public search and the latest public uploads (strictly listed=1 objects).
    1.84.0: below the uploader, one list; popular items are one link away."""
    latest = stats.get("latest_public") or []

    def _rows(items):
        out = []
        for e in items:
            kind = _html.escape(e.get("kind") or "file")
            fam = _html.escape(e.get("family") or kind)
            lbl = {"dir": "folder", "other": "file"}.get(fam if kind == "file" else kind, fam if kind == "file" else kind)
            name = _html.escape(e.get("name") or e.get("id") or "")
            url = _html.escape(e.get("url") or "#")
            meta = _html.escape(e.get("detail") or "")
            out.append(
                f"<li>{e.get('preview') or ''}"
                f"<a href='{url}' title='{name}'>{name}</a>"
                f"<span class='pmeta'>{lbl} &#183; {meta}</span></li>"
            )
        return "".join(out)

    return (
        f"<section class='discover' aria-label='Public search and highlights'>"
        "<div class=dhead><h2>Public uploads</h2>"
        f"<form class='gsearch' id='homeSearchForm' method='get' action='{prefix}/browse' role='search'>"
        f"<input type='search' id='homeSearch' name='q' placeholder='Search' "
        f"autocomplete='off' spellcheck='false' enterkeyhint='search' aria-label='Search public uploads'>"
        f"</form></div>"
        + (f"<div id='latestUploads'><ul class='publist'>{_rows(latest)}</ul>"
           f"<p class='more'><a href='{prefix}/browse'>All public uploads</a> or "
           f"<a href='{prefix}/browse?sort=views'>the most viewed</a></p></div>" if latest else "")
        + "</section>"
    )


def _faq(stats):
    """Questions on the page and in its structured data: one source, because
    search engines only accept answers that visitors can read, too (1.99.4)."""
    audio = f", audio up to {stats['max_audio_mb']} MB" if stats.get("max_audio_mb") else ""
    return [
        ("Do I need an account?",
         f"No. Files last {stats['ttl_hours']} hours, folders {config.span(config.DIR_DEFAULT_AGE)} after the last change, photo galleries {config.span(stats.get('pics_ttl') or 90 * 86400)}. " +
         ("Public uploads can stay without an end; when their space is full, the oldest goes first. " if config.PUBLIC_POOL > 0 else "") +
         f"You can choose less, or a number of views. A free account keeps files up to {config.span(config.FILE_ACCOUNT_MAX_TTL)}."),
        ("Who can see my upload?",
         "Anyone with the link, and they can change or delete it, too. Nobody else finds it unless you list it publicly."),
        ("Can I share a password?",
         "Yes, as a note. Your browser encrypts it, the key is only in the link and the server cannot read it. "
         f"It is gone after one view or {config.span(stats['ttl_hours'] * 3600)}."),
        ("How large can a file be?",
         f"{stats['max_mb']} MB{audio}, gallery photos up to {stats.get('pics_mb') or 30} MB."),
        ("Can I upload from the command line?",
         f"Yes: curl --data-binary @notes.md '{(stats.get('public_base') or 'https://skale.dev/throway').rstrip('/')}/?name=notes.md'"),
        ("Does it work with AI agents?",
         "Yes. They get a plain-text guide at this address and every function at /api. "
         "People can comment on a page an agent shares, and the agent reads the comments."),
    ]


def _faq_html(stats):
    return ("<section class='faq'><h2>Questions</h2>"
            + "<div class=qa>" + "".join(f"<div><h3>{_html.escape(q)}</h3><p>{_html.escape(a)}</p></div>" for q, a in _faq(stats))
            + "</div></section>")


def page(stats):
    """Render the homepage as one HTML string (pure — see module docstring)."""
    version = stats["version"]
    ttl_hours = stats["ttl_hours"]
    prefix = stats["prefix"]
    public_base = (stats.get("public_base") or "https://skale.dev/throway").rstrip("/")
    canonical = public_base + "/"
    og_image = _og.OG_IMAGE
    seo_title = "throway — " + theme.SLOGAN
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
                    f"Disposable file uploads ({ttl_hours}h default, up to {config.short(config.FILE_ACCOUNT_MAX_TTL)} with free account)",
                    "Multi-file static web bundles under one URL",
                    f"Collaborative workspace dirs with {config.short(config.DIR_DEFAULT_AGE)} sliding lifetime and edit history",
                    "Markdown rendering, split editor, and element-bound review comments",
                    "Inline video and audiobook playback with HTTP Range/206 seeking",
                    "Event photo galleries with lossless EXIF stripping, likes, and stars",
                    "Self-describing JSON API and plain-text curl guide for AI agents",
                ],
                "sameAs": ["https://github.com/devskale/throway"],
                "publisher": {"@type": "Organization", "name": "skale.dev", "url": "https://skale.dev/"},
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                    for q, a in _faq(stats)
                ],
            },
        ],
    }).replace("<", "\\u003c")
    audio_note = f", audio {stats['max_audio_mb']} MB" if stats.get("max_audio_mb") else ""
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
         f"<meta property=og:image:alt content='throway — {_html.escape(theme.SLOGAN)}'>"
         "<meta name=twitter:card content=summary_large_image>"
         f"<meta name=twitter:title content='{_html.escape(seo_title, quote=True)}'>"
         f"<meta name=twitter:description content='{_html.escape(seo_desc, quote=True)}'>"
         f"<meta name=twitter:image content='{_html.escape(og_image, quote=True)}'>"
         f"<script type='application/ld+json'>{ld_json}</script>"
         f"<style>{theme.TOKENS}{theme.CORE}{theme.SMALL}</style>"
         f"<link rel=stylesheet href='{prefix}/assets/{_INDEX_CSS_URL}?v={version}'>"
         f"</head><body><main data-ttl={config.short(stats['ttl_hours'] * 3600)} data-dir-ttl={config.short(config.DIR_DEFAULT_AGE)} data-forever={int(config.PUBLIC_POOL > 0)} data-note-once={int(config.NOTE_ONCE)} data-links={config.LINKS_MAX} data-copies={config.COPIES_MAX} data-max-mb={stats['max_mb']} data-max-audio-mb={stats.get('max_audio_mb') or 0}>"
         + theme.header(prefix,
         "<div class='hauth'>"
         "<div id='hauthAnon' class='hrow'>"
         "<button type=button id='hLogin'>Log in</button>"
         "<button type=button id='hReg'>Register</button>"
         "</div>"
         "<button type=button class='chip' id='hauthUser' hidden>"
         "<span class='avatar' id='hAvatar'>?</span><span id='hWho'></span>"
         "<span class='chev'>&#9662;</span></button>"
         "<div class='pop' id='authPop' hidden>"
         "<div class='pophead'><b id='popTitle'>Log in</b>"
         "<button type=button class='popx' id='popClose' aria-label='close'>&#10005;</button></div>"
         "<div class='popmenu' id='chipMenu' hidden>"
         "<div class='who'><span class='avatar big' id='mAvatar'></span><div><div id='mWho'></div>"
         f"<small>Files can live up to {config.span(config.FILE_ACCOUNT_MAX_TTL)}</small></div></div>"
         "<button type=button class='menubtn' id='hLogout'>Log out</button>"
         "</div>"
         "<div class='popform' id='popSent' role='status' hidden>"
         f"<div><span id='sentLead'></span> <b id='sentTo'></b>. Open the link in it <span id='sentWhat'></span>. It is valid for {config.span(config.MAIL_LINK_TTL)}.</div>"
         "<div class='hint' id='sentMsg'></div>"
         "<button type=button id='sentOk'>OK</button>"
         "<button type=button class='switch' id='sentAgain'>Nothing there? Send it again</button>"
         "</div>"
         "<div class='popform' id='popForm'>"
         "<input id='acctEmail' type='email' placeholder='you@example.org' autocomplete='email'>"
         "<input id='acctPass' type='password' placeholder='Passphrase, 8 characters or more' autocomplete='current-password'>"
         "<button type=button class='go' id='popGo'>Log in</button>"
         "<div class='hint' id='acctMsg'></div>"
         "<button type=button class='switch' id='popForgot'>Forgot passphrase?</button>"
         "<button type=button class='switch' id='popSwitch'>No account? Register</button>"
         "</div>"
         "</div>"
         "</div>")
         + f"<h1 class='lede'>{_html.escape(theme.SLOGAN)}</h1>"
         "<div class='uploader'>"
         "<div class='tabs' role='tablist' aria-label='Upload type'>"
         "<button type=button role=tab id=tab-files data-mode=files aria-controls=panel-files aria-selected=true tabindex=0>Files</button>"
         "<button type=button role=tab id=tab-text data-mode=text aria-controls=panel-text aria-selected=false tabindex=-1>Note</button>"
         "<button type=button role=tab id=tab-link data-mode=link aria-controls=panel-link aria-selected=false tabindex=-1>Link</button>"
         "<button type=button role=tab id=tab-gallery data-mode=gallery aria-controls=panel-gallery aria-selected=false tabindex=-1>Photos</button>"
         "</div>"
         "<div class='frame'>"
         + _params(ttl_hours) +
         "<div class='panel' id='panel-files' role='tabpanel' aria-labelledby='tab-files'>"
         "<div id='drop' class='dropzone' role=button tabindex=0 aria-label='Choose files to upload'>"
         "<div class='dz-message'>"
         "<span class=dot>" + theme.icon('up', 26) + "</span>"
         "<div class='big'>Choose files or drop them here</div>"
         "<div class='sub'>Uploaded right away<span class='pastehint'>. Pasting an image works, too.</span></div>"
         "</div></div>"
         # 1.60.0: No-JS-Fallback — Dropzone kommt aus einem CDN; ohne JS/CDN
         # blieb der Files-Tab tot. Plain-Formular (Dateien only), per
         # html.js ausgeblendet (index.js setzt die Klasse).
         "<form class='plain' method='post' enctype='multipart/form-data' action='" + prefix + "/'>"
         "<input type='file' name='f' multiple required>"
         "<button type='submit'>Upload</button>"
         "<span class='hint'>no-JavaScript fallback: one file = share URL, many = bundle</span>"
         "</form>"
         f"<div class='limits'>Up to {stats['max_mb']} MB per file{audio_note}. Anyone with the link can open, change or delete it."
         f" <a href='{prefix}/help/account'>Keep it {config.span(config.FILE_ACCOUNT_MAX_TTL)}</a></div>"
         "</div>"
         "<div class='panel' id='panel-text' role='tabpanel' aria-labelledby='tab-text' hidden>"
         "<textarea id='createText' aria-label='Note' placeholder='Write or paste a note…' rows=6></textarea>"
         "<div class='slot'><button id='create'>Create link</button></div>"
         "<div class='limits' id='noteHint' aria-live=polite>Encrypted in your browser. Only the full link opens it.</div>"
         "</div>"
         "<div class='panel' id='panel-link' role='tabpanel' aria-labelledby='tab-link' hidden>"
         "<textarea id='linkUrls' rows=6 spellcheck=false autocapitalize=off aria-label='Web addresses, one per line' "
         "title='With a title: My title | https://example.com' placeholder='https://example.com'></textarea>"
         "<fieldset class='choice'><legend class='vh'>What to share</legend>"
         "<label class='mode'><input type='radio' name='linkMode' value='keep' checked>Keep the link</label>"
         "<label class='mode'><input type='radio' name='linkMode' value='copy'>Save a copy</label></fieldset>"
         "<div class='linkrow'><input id='linkName' placeholder='Title, optional' aria-label='Title, optional' maxlength=80>"
         "<button id='linkGo'>Create link</button></div>"
         "<div class='limits' id='linkHint' aria-live=polite></div>"
         "</div>"
         "<div class='panel' id='panel-gallery' role='tabpanel' aria-labelledby='tab-gallery' hidden>"
         "<div id='galDrop' class='minidrop'>"
         "<span class=dot>" + theme.icon('up', 26) + "</span>"
         "<div class=big>Choose photos or drop them here</div>"
         f"<div class=sub>JPG, PNG, WebP, GIF or HEIC, up to {stats.get('pics_mb') or 30} MB each</div>"
         "</div>"
         "<div class='galbar'>"
         "<input id='galName' type='text' placeholder='Gallery name, e.g. summer-party' maxlength=80>"
         "<button type=button id='galCreate' title='create the gallery now — you can add images any time'>Create gallery</button>"
         "<a class='mode' href='" + prefix + "/pics'>All galleries</a>"
         "</div>"
         "<input id='galFile' type='file' accept='image/*' multiple class=srinput>"
         "<div id='galRows'></div>"
         "<div id='galResult'></div>"
         f"<div class='limits'>Anyone with the link can add photos. They stay {config.span(stats.get('pics_ttl') or 90 * 86400)}. Your admin link hides, deletes and sorts them.</div>"
         "</div>"
         "</div></div>"
         "<div id='status'></div>"
         "<div id='result'></div>"
         + _public_discovery(stats, prefix) + _faq_html(stats) +
         "<nav class='links' aria-label='Footer navigation'>"
         f"<a href='{prefix}/browse'>Public uploads</a>"
         f"<a href='{prefix}/pics'>Galleries</a>"
         f"<a href='{prefix}/help'>Help</a>"
         f"<a href='{prefix}/api'>API</a>"
         f"<a href='{prefix}/write_for_agents'>For agents</a>"
         f"<a href='{prefix}/report'>Report abuse</a>"
         "<a href='https://github.com/devskale/throway' target='_blank' rel='noopener noreferrer'>GitHub</a>"
         "</nav>"
         f"<div class='status'>{_status_line(stats)}<a href='{prefix}/releases'>v{version}</a></div>"
         "<details class='agents'><summary>For scripts and AI agents</summary><pre>" + _html.escape(stats["agent_description"]) + "</pre></details>"
         f"<script src='{prefix}/assets/dropzone.min.js'></script>"
         f"<script src='{prefix}/assets/qrcode.min.js'></script>"
         f"<script src='{prefix}/assets/{_INDEX_JS_URL}?v={version}' defer></script>"
         + theme.SHARE_JS + "<script type='application/json' id='icons'>" + _json.dumps(theme.icons()).replace("</", "<\\/") + "</script>" +
         "</main></body></html>")
    return h
