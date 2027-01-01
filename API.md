# Throwaway Store — Agent API

**Disposable File Sharing, Temp URLs & Agent API.** Upload a file — or a **bundle** of files (e.g. a
website) — and get back a URL valid for **4 hours**. Files auto-expire and
are deleted. No auth required.

**Base URL:** `https://skale.dev/throway`

> The machine-readable contract is always available at `GET {base}/api`.
> An agent should read that endpoint first to discover current limits.

## Limits
<!-- gen:limits -->
| Limit | Value |
|---|---|
| URL lifetime | 4 hours (14400s) default — single files & bundles |
| Single-file lifetime | default 4h; `ttl=` override clamped to [4h, 14d] (max 14 days) |
| Dir lifetime | fixed, default 14 days (**max 14 days**: `ttl=` clamp [4h, 14d]) |
| Dir history | last 50 edits per dir |
| Max file size | 5 MB — audio files (audiobooks) up to 64 MB |
| Pool size | 100 MB (oldest files evicted first) |
| Video pool | 2 GB ring buffer for `video/*` single files — round robin: the oldest upload is evicted first when full, retained videos never; bundle parts and dir files stay in the throwaway pool; links play inline in the browser (Range/206, since 1.74.0) (see [Videos](#videos--ring-buffer-since-1730)) |
| Audio pool | own 2 GB ring buffer for `audio/*` single files (mp3, m4a/m4b, ogg, flac, wav …) — 64 MB per file, same round robin; links play inline in the native audio player (since 1.75.0; see [Audio](#audio--audiobooks-since-1750)) |
| Rate limit | 100 req/min per IP |
| Retention | token-gated (server-side `THROWAWAY_RETAIN_TOKEN`): token uploads **never expire**, exempt from pool eviction; public read, token-gated write (see [Retention](#retention--indefinite-objects-token-gated-since-1440)) |
| pics gallery | own 20 GB pool (full → 507 reject, never evicts), fixed 90-day lifetime, 30 MB max/image; ≤ 2048 px stored byte-identical (JPEG metadata stripped losslessly), larger downscaled to 2048 px WebP q90 (≤ 1 MB) |
<!-- /gen:limits -->

## IDs — readable slugs, opt-in for agents (since 1.67.0 / 1.68.0)

Every create/upload takes `&slug=1` (force a readable id) or `&slug=0`
(force hex). Without the flag the UA decides: **browsers get
`adjective-scene-animal`** (`luminous-steppe-ostrich`, `swift-river-otter`),
**agents get hex-16** (`4f2a9c…`, 16 chars). Applies to single files,
bundles, unnamed dirs, unnamed galleries and pic ids; `?name=` stays a
name (create-or-get, never an id). Invalid values → `400 bad_request`.

```bash
curl -X POST --data-binary @a.png "$BASE/?name=a.png&slug=1"   # -> slug id
curl -X POST --data-binary @a.png "$BASE/?name=a.png"         # agent -> hex-16
```

Slugs come from three hand-curated lists (417 × 280 × 464 ≈ 2^25.7, see
`docs/adr/0002-…`); a collision is re-rolled, never suffixed. The rate
limit (all methods) guards the smaller address space — hex-16 and
1.67.0 slugs stay addressable until their objects expire.

## Public listing & unified search — `listed=1` (since 1.76.0, unified search 1.77.0)

**An upload is a secret URL by default.** Nothing enumerates it — not
`/browse`, not any other route, for browsers or agents. Only objects you
publish are findable:

```bash
# publish at upload (single file, raw or multipart; ?url= import; bundle)
curl -X POST --data-binary @report.pdf "$BASE/?name=report.pdf&listed=1"
# -> 200 {..., "listed": true}

# publish / withdraw an EXISTING single file or bundle (idempotent)
curl -X POST "$BASE/<id>?listed=1"        # -> {..., "listed": true}
curl -X POST "$BASE/<id>?listed=0"        # -> {..., "listed": false}

# 1.91.0: change the other upload options of an existing object, too
curl -X POST "$BASE/<id>?views=3"         # delete after 3 more downloads (once=1: after the next)
curl -X POST "$BASE/<id>?ttl=4h"          # new end, counted from now
curl -X POST "$BASE/d/<key>?listed=1&ttl=7d"   # dirs: listed=, ttl=
curl -X POST "$BASE/<id>?move=my-note"    # new link /d/my-note, the old one ENDS
                                          # (move=1: dir with a generated key)

# unified Google-style search across ALL public files, bundles, dirs & galleries
curl "$BASE/browse?q=release+docs&type=all"
```

- **The unified public index & search:** `GET $BASE/browse` — searches
  **all** live `listed=1` objects at once: single files, bundles, dirs and
  pics galleries (never unlisted objects or hidden gallery images).
  - **Agents (JSON / `?json=1`):** returns `items` (unified, sorted, each
    with `kind`: `file|bundle|dir|gallery`), plus backwards-compatible
    `files` (single files + bundles), `dirs`, `galleries`, facet `counts`,
    `query`, and `total`.
  - **Browsers (HTML / `?html=1`):** search bar,
    type and sort menus with counts, clickable `#tag` filters, media
    previews (including gallery cover thumbs), and highlighted `matched_files`
    snippets.
- **Query & filters:**
  - `?q=<terms>` — multi-term AND search (decoded with `unquote_plus`;
    leading `#tag` matches tags) across name, id, tags, content_type, kind,
    inner filenames of public dirs/bundles/galleries (`matched_files`), and
    bounded full-text bodies of public text files (≤ 256 KB, returning a
    Google-style `snippet`).
  - `?type=all|file|dir|bundle|gallery|image|video|audio|text|pdf|other`
  - `?tag=<t>` (repeatable, AND)
  - `?sort=relevance|created|views|name|size|expires` (default `relevance`
    when `q` is set, else `created`) and `?order=asc|desc` (default `desc`).
    Each public item carries a `views` counter (only tracked for `listed=1`
    objects on real `GET` reads; private IDs are never recorded).
- **Homepage discovery (`GET /`):** browsers see a Google-style search bar
  submitting to `/browse` and the **latest public uploads** (strictly
  `listed=1` objects only), below the uploader. Popular items:
  `/browse?sort=views`.
- **Dirs-only index:** `GET $BASE/d` still lists only public dirs (now with
  multi-term `?q=`, `?tag=` AND filter, and a Web search/sort UI).
  `listed=1` with `share=` is a 400 (a share is a dir — create it with
  `?dir=1&name=<name>&listed=1`).
- **Validation:** `listed=<anything else>` → `400 bad_request` and nothing
  is stored. Retained objects need the retain token to flip.
- **Breaking note for `/browse` consumers:** before 1.76.0 `/browse`
  listed every live single file; it now lists published objects only —
  agents that relied on enumeration must upload with `listed=1`.
- The homepage offers **List publicly** under Options on the Files and Text
  tabs (adds `listed=1`) and links to the index.

- **Spam flagging & admin moderation (since 1.78.0, topic `moderation`):**
  - `POST $BASE/browse/flag` (`kind=file|bundle|dir|gallery`, `id=<id>`,
    optional `reason` ≤ 200 chars) reports any live object, listed or
    not (missing → `404`); `url=<any throway link>` replaces `kind` + `id`
    (since 1.82.0). Browser form: `GET $BASE/report`. One flag per reporter (pseudonymous IP
    hash). At `THROWAWAY_SPAM_HIDE_THRESHOLD` (default `3`) distinct
    reporters, non-retained objects auto-hide from `/`, `/browse`, `/d` and
    `/pics` until reviewed.
  - `GET $BASE/admin` (HTML login + dashboard for browsers; JSON for agents
    with `Authorization: Bearer <token>` or `X-Throway-Admin`) lists the
    reported objects (listed or not) and all live public objects. While
    logged in, our overview pages show a small status line with the number of
    open reports (since 1.83.0). Auth accepts
    `THROWAWAY_ADMIN_TOKEN` or `THROWAWAY_RETAIN_TOKEN`.
  - `POST $BASE/admin/action` (`action=delete|unlist|dismiss`, `kind`, `id`)
    deletes permanently, sets `listed=false`, or clears flags & restores.

Help topic: `files` (section PUBLIC LISTING) and `moderation` — `GET $BASE/help/moderation`.

## Pics — event galleries (`/pics`, since 1.20.0)

Anyone can create a gallery and becomes its admin via a per-gallery secret
token (dirs-style: create-or-get for dir-shaped names, unlisted by default,
`listed=1` for the public index). Own pool shared across galleries —
independent of the 4h throwaway pool.

```bash
BASE=https://skale.dev/throway

# create (token + admin_url shown exactly once; create-or-get for
# dir-style names like "hochzeit-2026" -> /pics/g/hochzeit-2026)
curl -X POST "$BASE/pics?create=1&name=hochzeit-2026"

# upload (raw bytes; multipart for batches) -> JSON with id, url, thumb
curl --data-binary @photo.jpg "$BASE/pics/g/hochzeit-2026?name=photo.jpg"

# gallery listing: JSON for agents, HTML grid for browsers (paginated ?p=N)
curl -A curl "$BASE/pics/g/hochzeit-2026"

# embed a gallery anywhere (minimal view, transparent bg, no uploader):
#   <iframe src="$BASE/pics/g/hochzeit-2026?embed=1"
#           style="width:100%;height:640px;border:0" loading="lazy"></iframe>
#   full copy-paste snippet (auto-height + lightbox viewport handshake)
#   sits on each gallery page ("diese Galerie einbetten"): the host
#   posts {type:"throway:pics:viewport",height} to the iframe, which
#   acks with {type:"throway:pics:ready"} once its listener is live.

# index (only listed=1 galleries)
curl -A curl "$BASE/pics"

# one image / its thumbnail (?thumb=1 default, ?thumb=160|320|640 exact)
curl "$BASE/pics/i/<id>"
curl "$BASE/pics/i/<id>?thumb=1"
curl "$BASE/pics/i/<id>?thumb=320"
```

### Likes & comments (since 1.38.0)

No login: likes toggle per visitor (pseudonymous fingerprint from IP+UA,
keyed by the gallery's secret — never exposed). Comments are a guestbook:
name optional, nothing personal persisted.

```bash
# like / unlike an image (toggle) -> {id, likes, liked}
curl -X POST "$BASE/pics/i/<id>?like=1"

# add a comment (form or JSON: name <=40 optional, text <=500)
curl -X POST "$BASE/pics/g/hochzeit-2026?comment=1" \
     -d "name=Anna&text=War%20sch%C3%B6n!"

# like a comment (toggle)
curl -X POST "$BASE/pics/g/hochzeit-2026?clike=<cid>"

# cheap counters for polling / live ranking (no image payloads)
curl "$BASE/pics/g/hochzeit-2026?likes=1"

# rank images by likes (ties keep curated order; ?embed=1 keeps it too)
curl -A curl "$BASE/pics/g/hochzeit-2026?sort=likes"
```

Cooldown 20 s per visitor (RAM only — restarts clear it), max 500
comments per gallery (`THROWAWAY_PICS_MAX_COMMENTS`). Browsers get heart
buttons on every thumb + in the lightbox, an AJAX comment form, and on
`sort=likes` pages liked images FLIP-climb live (30 s poll). Admins
delete comments via the admin page (action `cdel`).

### Star & share-set (since 1.43.0)

Starring is a **private** per-browser selection (localStorage
`ty_stars_<gid>`), separate from public likes — guests pick favourite
photos and share them as a set. No server state, no counters, no rate
limits, no "who may delete the set" problem.

```bash
# the shared link — starred pids first (in link order), rest after
curl -A curl "$BASE/pics/g/hochzeit-2026?stars=<pid1>,<pid2>"
#   -> "selected": ["<pid1>", "<pid2>"], images sorted starred-first
```

Unknown/hidden/expired pids in the link are silently skipped — the link
never 404s. `?sort=likes` still ranks the non-starred rest. Browsers
mark starred cells with a filled star and show an "Als Set teilen"
button (visible once >= 1 star is picked) that builds the `?stars=` link
from localStorage and shares it via `navigator.share` (copy fallback);
stars persist across reloads.

Behavior: uploads are recompressed server-side to max 2048 px WebP q80
(EXIF rotation respected; GIFs pass through untouched; HEIC/AVIF decoded
via pillow-heif). The original bytes are discarded. Images live a fixed
90 days; an upload slides the gallery's lifetime (90 days after last
upload the gallery and its images are swept). Hidden images (admin)
return 404 for everyone but the admin view. Full pool → 507, never
eviction.

Admin (per-gallery token from creation, or the server-wide superadmin
env token — always a **path segment**, never a query param; wrong token
→ 404):

```bash
# admin page (HTML) or JSON listing incl. hidden images
curl -A curl "$BASE/pics/g/<gid>/<secret>/json"

# actions: hide | unhide | delete | up | down | cdel  (form-encoded id + action;
# cdel removes a comment, id carries the comment id)
curl -A "Mozilla" -d "id=<id>&action=hide&p=1" "$BASE/pics/g/<gid>/<secret>"

# the whole gallery with images and comments, for good (since 1.99.22)
curl -X DELETE "$BASE/pics/g/<gid>/<secret>"
```

Re-creating an existing named gallery returns it WITHOUT the token
(`existed:true`) — guessing a name never grants admin.

## Videos — ring buffer (since 1.73.0)

Small clips are ordinary single files — same upload, same `ttl=`,
`?once=1`, retention and `DELETE` — but they do **not** share the
100 MB throwaway pool. `video/*` single files have their **own budget**
(`/api` → `video_pool_bytes`, default 2 GB) with **round robin** eviction:

```bash
curl -X POST --data-binary @clip.mp4 "$BASE/?name=clip.mp4"
# -> 200 {"content_type":"video/mp4","editable":false,...}
curl "$BASE/<id>"                    # video/mp4, inline — a browser opens its native player
curl -H "Range: bytes=0-1023" "$BASE/<id>"   # 206 Partial Content + Content-Range
curl -O -J "$BASE/<id>?download=1"   # the opt-in download (attachment, original name)
curl -X DELETE "$BASE/<id>"          # frees the slot at once
```

- **Round robin:** when the video bytes exceed the budget, the **oldest
  upload** is evicted first — by upload time; reads and downloads never
  refresh a slot. The ring rotates; popularity protects nothing.
- **Retained** videos (retain token) are never evicted; a ring over
  budget only through retained videos stays over.
- **Scope:** single files with a `video/*` content type (raw, multipart,
  `?url=` import). Bundle parts and dir files stay in the throwaway pool.
- **Per-file cap** stays 5 MB (`413 too_large`); a clip larger than the
  whole ring is rejected before it is stored (`413`, `code: too_large`).
- **Plays inline (since 1.74.0):** the URL answers `video/mp4` with
  `Content-Disposition: inline` — a browser opens its native player (play,
  pause, seek, fullscreen, picture-in-picture); messengers that preview
  mp4 links play it too. `?download=1` is the download on demand. No
  transcoding, no thumbnails — the bytes exactly as uploaded.
- **Range/206 on every file serve (since 1.74.0)** — single files, bundle
  files, dir files, one path: one `bytes=` range → `206` + `Content-Range` +
  `Accept-Ranges: bytes` (browsers need it to seek, Safari to play at all).
  `If-Range` with a stale ETag, a malformed or multi-range header, another
  unit or a start beyond the file → the full `200` (there is no `416`); an
  `If-None-Match` hit still wins with `304`.
- **Lifetimes unchanged** (4 h default, `ttl=` per account rules) — the
  ring bounds bytes, not time.
- Isolation works both ways: video bytes never count against the
  throwaway pool, and a throwaway eviction never touches a clip.

- Since 1.75.0 audio has a ring of its own (`audio_pool_bytes`) — the two
  rings never evict each other; see [Audio](#audio--audiobooks-since-1750).
  Module for both: `throway/media.py` (kinds `video` | `audio`).

Help topic: `videos` — `GET $BASE/help/videos`.

## Audio — audiobooks (since 1.75.0)

Audiobook chapters are single `audio/*` files that work exactly like video
clips — with **one difference that matters for Vorlesebücher**: audio files
may be up to **64 MB** (`/api` → `audio_max_file_bytes`; about an hour at
128 kbps) while everything else keeps 5 MB, and audio has its **own ring**
(`audio_pool_bytes`, default 2 GB) — videos never evict it and it never
evicts videos.

```bash
curl -X POST --data-binary @kapitel1.mp3 "$BASE/?name=kapitel1.mp3"
# -> 200 {"content_type":"audio/mpeg", ...}
curl -X POST --data-binary @buch.m4b "$BASE/?name=buch.m4b"
# -> 200 {"content_type":"audio/mp4"}          .m4b is known here
curl "$BASE/<id>"                               # audio/*, inline — the native audio player
curl -H "Range: bytes=0-1023" "$BASE/<id>"      # 206 — seeking in an hour-long file is instant
curl -O -J "$BASE/<id>?download=1"              # the opt-in download
```

- **Formats:** whatever the browser plays — mp3, m4a/m4b (both
  `audio/mp4`), aac, ogg/oga/opus (`audio/ogg`), flac, wav. The type comes
  from `?name=` or the multipart part; a browser label of
  `application/octet-stream` is corrected from the file name for media
  (and only for media).
- **Plays inline:** the native audio player (play, pause, seek, speed,
  AirPlay/Chromecast); Range/206 on every request. The homepage dropzone
  accepts audio up to 64 MB and shows a player right after the upload.
- **One file per upload:** 2+ files in one upload become a **bundle**, and
  bundle parts keep the 5 MB cap (413 with a hint). Upload chapters one at
  a time — each gets its own link. Dir files keep the 5 MB cap too.
- **Round robin** like videos: over budget the oldest upload goes first;
  retained audio is never evicted. Lifetimes unchanged (4 h / 14 d with an
  account / indefinite with the retain token).
- **`429 rate_limited` + `Retry-After`** on an upload means "large-upload
  slots busy" (bodies above 5 MB are read whole into memory on the server;
  two fit at a time) — retry unchanged; it never means "too large".
- Multipart bodies above the largest cap plus envelope are rejected before
  they are read (`413`) — exactly once.

Help topic: `audio` — `GET $BASE/help/audio`.

## Retention — indefinite objects (token-gated, since 1.44.0)

throway is disposable by default. When the server has a **retain token**
configured (`/api` limits: `"retention_token": true`), requests that
authenticate with it create objects that **never expire** and are exempt
from pool eviction — stable URLs for skill installs, share slugs, etc.

```bash
BASE=https://skale.dev/throway
TOKEN=<retain-token>

# upload that never expires (Bearer header preferred — query reaches logs)
curl -X POST --data-binary @skill.tar.gz \
     -H "Authorization: Bearer $TOKEN" \
     "$BASE/?name=skill.tar.gz"
# -> {"expires_at": null, "persistence": {"retention": "indefinite", ...}}

# same via query param
curl -X POST --data-binary @note.txt "$BASE/?name=note.txt&token=$TOKEN"

# flip an EXISTING file/bundle to indefinite (idempotent)
curl -X POST -H "Authorization: Bearer $TOKEN" "$BASE/<id>?retain=1"

# flip a dir
curl -X POST -H "Authorization: Bearer $TOKEN" "$BASE/d/<key>?retain=1"
```

Rules:

- Works for single files, bundles, dirs, `?share=` names and `?url=`
  server-side imports alike.
- **Reads stay public** (anyone with the URL). **Writes and deletes on
  retained objects require the token** (401 otherwise) — a permanent URL
  must not be defaceable.
- Token-authenticated `PUT`/`PATCH` (or dir writes) make the target
  indefinite — *write implies retention*.
- `&once=1` (burn-after-reading) cannot be combined with retention (400).
- Retained units are never swept and never pool-evicted; when the pool
  runs tight, only disposable units are evicted — and they do not
  count against the pool.
- Wrong/missing token on a retention request: `401`. On servers without
  a retain token: `401 retention is not enabled`.

### Show-Dirs (`&show=1`, since 1.45.0)

A dir that is **retained AND publicly writable** — one token-holder
generates it once, then everyone with the URL reads and edits (any file
type):

```bash
# create (retain token)
curl -X POST -H "Authorization: Bearer $TOKEN" \
     "$BASE/?dir=1&show=1&name=team-board"

# flip an existing dir (idempotent)
curl -X POST -H "Authorization: Bearer $TOKEN" "$BASE/d/<key>?show=1"
```

- File-level ops (add/edit/delete) need **no token** — open collaboration.
- **Whole-dir delete needs the token** (protects the retention promise).
- `write_token` (if set at create) still takes precedence over `open`.
- Dir responses carry `"open": true`; history records every change.
- Details: `GET /help/retention` (topic `retention`).

## HTML rendering — identity-gated (since 1.71.0)

User-uploaded HTML opens as a **page** only when the object is renderable;
otherwise the URL is a **download** (`Content-Disposition: attachment`) —
useful as a file, useless as a phishing page. `GET /api` shows
`html_render_auth`.

```bash
# anonymous: a download (the response carries "renderable": false + "render_hint")
curl --data-binary @page.html "https://skale.dev/throway/?name=page.html"

# with identity (retain token or account session): a page
curl --data-binary @page.html -H "Authorization: Bearer <token>" "https://skale.dev/throway/?name=page.html"

# flip an existing file / bundle / dir (idempotent; 401 without identity)
curl -X POST -H "Authorization: Bearer <token>" "https://skale.dev/throway/<id>?render=1"
curl -X POST -H "Authorization: Bearer <token>" "https://skale.dev/throway/d/<key>?render=1"
```

- Identity implies renderable: every create or write with the retain token
  or an account session sets the flag (`"renderable": true` in the
  response) — for dirs on the dir, covering all its files. Anonymous
  writes never remove it. Server-generated documents (`?link=1`) are
  always renderable.
- Gated: single files, bundle `index.html` (a non-renderable bundle root is
  the zip for everyone), dir files and a dir's `index.html` (a
  non-renderable dir root shows the listing). Non-HTML stays inline.
- `THROWAWAY_HTML_RENDER_AUTH=0` turns the gate off (operator switch).
- **Warning page (since 1.82.0), gate off:** anonymous HTML opens as a page,
  but a browser sees a warning first. It opens the page after a 3 second
  countdown or on "Continue" (since 1.88.0; `once=1` links wait for the
  click), remembered per link for 7 days. During the countdown the page
  lies blurred behind the warning and gets sharper (since 1.89.0): a preview
  in a frame that runs no scripts and takes no clicks. Agents, `fetch()`, `?download=1` and HTML with identity never see
  it. Upload responses carry `"warning_page": true`, `/api` shows
  `html_warning_page`.
- **All uploaded HTML** runs in its own sandboxed origin — in dirs and with
  identity too since 1.85.1: scripts, comments and `fetch()` reads below
  `/d/<key>` work (CORS); `localStorage`, cookies, form submits and writes
  back to the store do not.
- Help topic: `rendering`.

## Safe Browsing watchdog (since 1.72.0)

`GET /api` carries `safe_browsing`: the host's Google Safe Browsing status,
checked in the background (first run 120 s after boot, then every 6 h).

```json
"safe_browsing": {"status": "clear", "source": "safe-browsing-api",
                  "host": "skale.dev", "checked_at": "…Z", "detail": "…",
                  "alert_error": null, "help": "…/help/safebrowsing"}
```

- `status`: `clear` | `listed` | `unknown` — a failed lookup is `unknown`,
  never `clear`. `listed` means browser links from this host show a red
  warning until a Search Console review clears it.
- `source`: `safe-browsing-api` (official Lookup API v4, key in
  `THROWAWAY_SB_API_KEY`) or `transparency-report (unofficial)` (fallback
  without a key — stable so far, not a contract).
- Operator mail on the transition to `listed`: `THROWAWAY_OPERATOR_EMAIL`
  (needs SMTP); a failed handover shows in `alert_error`.
- Help topic: `safebrowsing`.

## Browser rendering (since 1.27.0 / 1.28.0)

- **`.md` files** render as self-contained HTML for browsers (own
  stdlib renderer: headings, lists, tables, fences, links, emphasis;
  link schemes restricted, everything HTML-escaped). Agents keep getting
  raw bytes; `?raw=1` is the explicit escape for browsers.
- **DIR roots** with an `index.html` serve it inline to browsers (like
  bundle URLs), with a small footer link to the file listing.
  `?listing=1` forces the classic listing; agents keep getting JSON.
- **Social preview cards (since 1.54.0):** rendered `.md` pages, dir
  pages and bundle index pages embed `og:`/`twitter:` meta (title,
  description, brand image) so links shared on X/Twitter, Slack,
  Discord & Co. show a preview card. Raw `.html` files get the meta
  injected **only for card crawlers** (Twitterbot, facebookexternalhit,
  Slackbot, Discordbot, WhatsApp, Telegram, LinkedIn) — the page's own
  `<title>`/`<meta description>` become the card text, and pages that
  carry their own `og:` tags stay untouched. Browsers and agents always
  get byte-identical responses; the crawler variant sends
  `Vary: User-Agent`.

## Browser workspace (since 1.60.0)

The browser surfaces now expose what the API could do all along:

- **Dir page** `GET /d/<key>` (browser): *add files* (a plain HTML form —
  works without JavaScript; write-protected dirs get a token field, sent by the page as
  the `X-Throway-Write` header — `?write=` remains the curl/no-JS path; the
  editor offers the same token field), per-file **edit** (text), **raw**, **delete**, plus
  *download as zip*, *history*, *copy link*, *delete dir*; expiry shown in
  local time. A form post from a browser navigation (`Accept: text/html`)
  answers **303 → back to the dir page** (PRG); `fetch()` and agents keep
  getting the JSON response as before.
- **Editor** `GET /d/<key>/<file>?edit=1` and `GET /<id>?edit=1` (browser,
  text files): textarea with *save (replace = PUT)* and *append (PATCH)*,
  links to raw/history. Binaries get an explaining page (`editable: false`);
  agents always get the raw bytes.
- **404 pages**: a browser navigation to an unknown or expired object gets
  an HTML page ("Nothing here — never existed or expired") instead of a
  JSON blob; `fetch()` (`Accept: */*`) and agents still get JSON.
- **Homepage**: no-JavaScript fallback form (Dropzone loads from a CDN),
  result box with *open / edit / delete* and local expiry time, copy
  feedback; gallery status lines are English throughout.
- **Byte-exact multipart** (bugfix): every multipart upload (file, bundle,
  dir — Dropzone, `curl -F`, agents) lost trailing `\n`, `\r` and `-`
  bytes of each file (`rstrip` treated as a character set). Now exactly one
  CRLF before the boundary is removed; `tests/test_multipart_bytes.py` is
  the table-driven contract.
- **Polish (1.61.0):** tab "Pics" matches the feature card; delete actions
  are red; the file input sits behind a "choose files" button (with a
  file counter); the editor has *Save* (⌘/Ctrl+S) / *Append to file*, an
  "unsaved changes" status and a leave-guard; 404 pages say "Link expired
  or not found" (the technical hint lives in the collapsed agent block).
- **Dark mode + QR (1.63.0):** homepage, dir pages, editor, 404 and the
  releases page follow `prefers-color-scheme: dark` (CSS variables, no
  hard-coded colors; danger actions red in both modes). The upload result
  shows a **QR code** of the link next to the share button (qrcodejs from
  the same CDN as Dropzone — progressive enhancement, no QR without it).
- **Editor (1.65.0):** `?edit=1` is a real editor — sticky toolbar (Save,
  Append, bold/italic/list/code/link on desktop, preview, view, history,
  back, fullscreen, font size), line numbers, status line (line/column,
  words, bytes, unsaved), **draft autosave** in localStorage (a reload
  restores your text — no "leave site?" dialogs anymore), Tab inserts two
  spaces, ⌘/Ctrl+S saves, **markdown preview** via `POST /render`, and on
  a `412` conflict the current server version is shown read-only with
  *Overwrite anyway* / *Reload*. Saving keeps you in the editor. Dir pages
  get **new file** (opens the editor in create mode — the first save is a
  create-on-PUT `201`) and **rename** per file.

## Concurrency — ETag / If-Match (since 1.62.0)

Every file `GET`/`HEAD` carries a strong `ETag` (sha256 of the bytes).
Send it back on `PUT`/`PATCH` to avoid silent overwrites — the common case
is two agents (or an agent and a human in the browser editor) editing the
same note:

```bash
ET=$(curl -sI -A curl "$BASE/d/notes/todo.txt" | awk 'tolower($1)=="etag:"{print $2}' | tr -d '\r')
curl -T todo.txt -H "If-Match: $ET" "$BASE/d/notes/todo.txt"      # 200 + new ETag
curl -T mine.txt  -H "If-Match: $ET" "$BASE/d/notes/todo.txt"      # 412 — changed meanwhile
# -> {"code":"precondition_failed", "current_etag":"\"…\"", "hint":"GET the file again …"}
```

Two more guards for clients that sync a shared dir (since 1.81.0):

```bash
# create only — never overwrite someone else's file
curl -T new.txt -H "If-None-Match: *" "$BASE/d/notes/new.txt"      # 201, or 412 if it exists
# delete only the version you read
curl -X DELETE -H "If-Match: $ET" "$BASE/d/notes/todo.txt"         # 200, or 412 if it changed
```

Check and write happen under one lock: of several parallel requests with the
same precondition exactly one wins. Both work on single files (`/<id>`) too.
Dirs and bundles have no ETag — `If-Match` on their `DELETE` is a `412`.

Without `If-Match` the old last-write-wins behaviour applies (compatible);
`If-Match: *` means "exists". `If-None-Match` on `GET` answers `304` for an
unchanged file. The browser editor sends `If-Match` and says so on `412`.

## Comments — element-bound, private default ON, public opt-in (1.66.0; 1.79.0)

A shared page (HTML report, visualize page, Markdown doc) is commented in
the browser — pinned to a block — and an agent reads the comments back as
data and rebuilds in place. Every comment carries a `target` (CSS
selector or free anchor) the client resolves to a pin.

```
GET    /d/<key>/comments           (or /<id>/comments) — list + ETag + limits
POST   /d/<key>/comments           (or /<id>/comments) — JSON: target, text, author? -> 201
PATCH  /d/<key>/comments/<id>      (or /<fid>/comments/<id>) — JSON: status = open | done
DELETE /d/<key>/comments/<id>      (or /<fid>/comments/<id>) — remove
POST   /d/<key>?comments=1|0       (or /<id>?comments=1|0) — enable / disable comments
```

- **Private vs. Public policy (since 1.79.0, all env-tunable via `THROWAWAY_*`):**
  - **Private (`listed: false`, default):** comments are **ON by default**
    (`THROWAWAY_PRIVATE_COMMENTS_DEFAULT=1`). Browsers automatically get
    `assets/comments.js` injected on dir HTML pages (`/d/<key>/*.html`,
    `/d/<key>` `index.html`) and all rendered Markdown pages (single files
    `/<id>` and dir `.md` files). **To deliberately disable comments on a
    private upload/dir, pass `&comments=0` at upload/create**
    (`POST /?name=…&comments=0`, `POST /?dir=1&name=…&comments=0`,
    `POST /d/<name>?create=1&comments=0`, `POST /?share=<name>&comments=0`),
    flip later with `POST …?comments=0`, or add `<meta name="throway:comments"
    content="off">`. Agents, `?raw=1` and `?download=1` always stay
    byte-identical.
  - **Public (`listed: true`):** comments are **OFF by default**
    (`THROWAWAY_PUBLIC_COMMENTS_DEFAULT=0`; `POST …/comments` → `403`, no
    JS injected) until explicitly enabled (`?comments=1` at create or via
    `POST …?comments=1`), with stricter public limits.
- **Storage:** comments live in the object manifest (`meta["comments"]` in
  dirs or `<id>.meta` on single files/bundles) — never in the file listing,
  travel with expiry/retention/delete. On dirs, a comment slides the dir
  lifetime and logs `action: comment` in history.
- **Who may write:** `POST` is open to everyone with the URL when comments
  are enabled (on write-token dirs too). Retained objects without `open`
  need the retain token unless `?comments=1` was explicitly enabled.
  `PATCH`/`DELETE`/`comments=1|0` follow write-/retain-/admin-token rules.
  Admins can also clear comments via `POST /admin/action` (`action=clear_comments`).
- **Concurrency:** strong `ETag` over the list; `If-None-Match` → `304`.
  `POST` with `If-Match` → `412` + `current_etag`. `PUT …/comments` → `405`.
- **Limits (all env-tunable, live values in `GET /api` → `comments`):**
  - Private (`THROWAWAY_COMMENT_*`): text ≤ 2000 chars, author ≤ 40,
    ≤ 200 per object, 20 s cooldown per IP (`429` + `Retry-After`).
  - Public (`THROWAWAY_PUBLIC_COMMENT_*`): text ≤ 500 chars, author ≤ 40,
    ≤ 30 per object, 60 s cooldown per IP.
- **Easy Markdown editing (since 1.79.0):** rendered `.md` pages carry a
  top action bar (`Edit` + shortcut `e`, `History`, `Raw`, `Copy MD`;
  configurable via `THROWAWAY_MD_EDIT_BAR=1`), dark mode, and `Save & view`
  in the `?edit=1` editor.

## Editing contract (since 1.64.0)

- **Create-on-PUT:** `PUT /d/<key>/<new>.md` on a *missing* dir file creates
  it → `201` + `Location` + `ETag` (type from `Content-Type` or the name).
  `If-Match` on a missing file → `412`; `PATCH` on a missing file → `404`.
- **Prepend:** `PATCH …?mode=prepend` puts the text at the top (default
  `append`); applies to dir files and single files.
- **Rename:** `POST /d/<key>/<file>?rename=<new>` (meta, disk and history
  follow; collision → `400`) and `POST /<id>?name=<new>` for single files.
- **History for single files:** every PUT/PATCH on a single file is logged;
  `GET /<id>/history` (JSON for agents, HTML for browsers) — before, only
  dirs had a history and `/<id>/history` served the file itself.
- **Render:** `POST /render` (markdown body, max 256 KB) → `{"html": …}`
  with the same escaped, scheme-guarded renderer as the `.md` pages —
  editor previews and pipelines store nothing.
- **Fail-loud flags:** unknown query flags on `PUT`/`PATCH` → `400`
  (`mode=prepend` used to be silently ignored).

## Dirs — write protection (optional, since 1.29.0)

Create a dir with `&write=1` (server generates a token) or
`&write=<own token>` (8-64 chars `[A-Za-z0-9._-]`). The create response
contains `write_token` **exactly once**.

Afterwards writes — `POST /d/<key>`, `PUT`/`PATCH`/`DELETE` on its
files, `DELETE /d/<key>`, and `POST /?share=<name>` into it — require
the token as the `X-Throway-Write` header or `?write=<token>`:

```bash
curl -X POST "$BASE/?dir=1&name=report&write=1"     # -> write_token
curl -H "X-Throway-Write: <token>" -F "f=@report.md" "$BASE/d/report"
curl -X PUT -H "X-Throway-Write: <token>" --data-binary v2 "$BASE/d/report/report.md"
# oder per Query: ?write=<token> — ohne/falsch: 401
```

Reads, listing, history and zip stay open without the token; the
listing shows `write_protected: true`. Re-creating an existing protected
dir never re-reveals the token. Dirs without the flag behave as ever.

**`editable` vs `writable` (since 1.58.0):** every object response carries
two booleans that answer different questions:

- `editable` — **content**: is the payload text (`text/*` or
  `application/json`) so `PUT`/`PATCH` work? Per file; a dir or bundle
  container is always `editable: false` (it is not a text payload —
  this does NOT mean read-only).
- `writable` — **permission**: are writes accepted **without a token**?
  `true` for open dirs (the default), show-dirs and plain files;
  `false` when a write token or the retain token gates writes, and for
  immutable bundles. `writable: false` never blocks reads — reads are
  always open.

```json
{"dir": true, "editable": false, "writable": true, "files": [
  {"name": "a.txt", "editable": true, ...}]}
```

The open dir above is writable by anyone with the URL; only its text
files are `editable`.

**Multipart bridge (P5, since 1.47.0):** multipart file parts on the
`?dir=1[&name=]` create call become the dir's **initial files** — and
posting parts to an EXISTING named dir **adds** them like `POST /d/<key>`
(retry-safe: an agent retry loop converges without data loss; write
gates apply).

**Fail-loud dir 404 + `?create=1` (since 1.57.0):** `POST /d/<key>` on a
dir that does not exist answers `404` with a `hint` field naming the
create endpoint — the dir is never silently created. Scripts that want
create-or-get semantics in one call add `?create=1`:

```bash
# 404 with hint (the dir must be created first):
curl -F "f=@report.html" "$BASE/d/gibts-nicht"
# -> {"error": "dir not found", "code": "not_found",
#     "hint": "create first: POST $BASE/?dir=1&name=gibts-nicht&write=1
#              (or POST $BASE/d/gibts-nicht?create=1 to create-or-get) …"}

# create-or-get: missing named dir is created, files added in one call
curl -F "f=@report.html" "$BASE/d/gibts-nicht?create=1"
```

`?create=1` validates the name like the create call (5-32 chars,
`[a-z0-9-]`, not reserved) and cannot be combined with `dir=1`,
`share=`, `once=1`, `retain=1` or `show=1` (400).

With a **raw body** (no multipart) the filename comes from `?name=`
(fallback: the dir name) and the content type from the request or is
guessed from the filename — `curl --data-binary @note.txt -H
'Content-Type: text/plain' "$BASE/d/notes?create=1&name=note.txt"`
yields an editable `note.txt` (since 1.58.1; before, the file was
always named after the dir and typed `application/octet-stream`).

**Representation override (P6, since 1.47.0):** all listing endpoints
(`GET /d/<key>`, `GET /d`, `GET /d/<key>/history`, `GET /browse`) honor
`?json=1` / `?html=1` to force JSON/HTML regardless of User-Agent.

## Account — free email registration (since 1.55.0)

Anonymous use is the default (files 4h, dirs 7d sliding) and needs no
account. A free email account lifts **only** the lifetime cap — objects
stay public (anyone with a URL can read/edit/delete).

```bash
curl -X POST -H 'Content-Type: application/json' \
     -d '{"email":"me@example.org","passphrase":"at-least-8-chars"}' \
     "$BASE/api/auth/register"          # -> verify link by mail (30 min)
curl -X POST -H 'Content-Type: application/json' \
     -d '{"email":"me@example.org","passphrase":"…"}' \
     -c cookies.txt "$BASE/api/auth/login"   # HttpOnly session cookie
curl -b cookies.txt "$BASE/api/auth/whoami"  # {"user": "me@example.org"}
```

Registered: `&ttl=` on upload up to **14d** for files *and* dirs, and
`PUT /<id>?ttl=<h|d>` (empty body) extends an existing file later.
Anonymous beyond the cap → `403 forbidden` with a `hint` — never a silent
clamp. **Scripts (since 1.62.0):** the `login`/`verify`/`reset` JSON includes
`token` — send it as `X-Throway-Session: <token>` or `Authorization: Bearer
<token>`, no cookie jar needed (a session token in the Bearer header is not
a retain token). Also: `POST /api/auth/verify` `{token}`, `/api/auth/resend`
`{email}`, `/api/auth/reset-request` `{email}`, `/api/auth/reset`
`{token, passphrase}`, `POST /api/auth/logout`, `GET /api/auth/config`
(registration mode, `mail_configured`). Details: `GET /help/account`.

## Error hints (since 1.57.0 / 1.59.0)

Every error JSON carries `code` and — where a next step exists — a `hint`
(`404` expired-or-unknown, `401` where the token came from, `413` →
`/help/limits`, `403` ttl cap → `/help/account`, dir container → edit a
file inside, `412` If-Match conflict → re-read and merge, `current_etag`
in the body). JSON responses carry `Link: <…/help/<topic>>; rel="help"`
pointing at their own topic (`files`, `bundles`, `dirs`, `errors`).

## Endpoint index

Generated from the code (`Handler.api_spec()`, the same data `GET /api`
serves) — do not edit by hand. Bodies, notes and response shapes: `GET /api`.

<!-- gen:endpoints -->
| Key | Method | Path | Help |
|---|---|---|---|
| `upload` | POST | `/?name=<filename>[&ttl=<m\|h\|d>][&share=<name>][&views=<n>\|once=1][&secret=1][&listed=1][&comments=0\|1][&slug=1]` | [`files`](https://skale.dev/throway/help/files) |
| `upload_bundle` | POST | `/` | [`bundles`](https://skale.dev/throway/help/bundles) |
| `download` | GET | `/<id>` | [`view`](https://skale.dev/throway/help/view) |
| `import_url` | POST | `/?url=<url>[&name=<name>][&link=1][&ttl=<m\|h\|d>][&views=<n>\|once=1][&tag=<t>]` | [`files`](https://skale.dev/throway/help/files) |
| `browse_files` | GET | `/browse[?q=<terms>][&type=file\|dir\|bundle\|gallery\|image\|video\|audio\|text\|pdf\|other][&tag=<t>][&sort=relevance\|created\|views\|name\|size\|expires][&order=asc\|desc]` | [`files`](https://skale.dev/throway/help/files) |
| `tag_file` | POST | `/<id>?tag=<t>[&tag=<t2>][&untag=<t3>]` | [`files`](https://skale.dev/throway/help/files) |
| `list_file` | POST | `/<id>?listed=1` | [`files`](https://skale.dev/throway/help/files) |
| `set_options` | POST | `/<id>?views=<n>[&ttl=<m\|h\|d>][&listed=1]` | [`files`](https://skale.dev/throway/help/files) |
| `move` | POST | `/<id>?move=<name>` | [`files`](https://skale.dev/throway/help/files) |
| `download_bundle_file` | GET | `/<id>/<filename>` | [`view`](https://skale.dev/throway/help/view) |
| `create_dir` | POST | `/?dir=1[&name=<name>][&listed=1][&comments=0\|1][&tag=<tag>][&ttl=<m\|h\|d>][&write=1\|<token>][&slug=1]` | [`dirs`](https://skale.dev/throway/help/dirs) |
| `add_to_dir` | POST | `/d/<key>[?url=<url>]` | [`dirs`](https://skale.dev/throway/help/dirs) |
| `get_dir` | GET | `/d/<key>` | [`dirs`](https://skale.dev/throway/help/dirs) |
| `get_dir_file` | GET | `/d/<key>/<file>` | [`dirs`](https://skale.dev/throway/help/dirs) |
| `dir_zip` | GET | `/d/<key>?zip=1` | [`dirs`](https://skale.dev/throway/help/dirs) |
| `get_dir_history` | GET | `/d/<key>/history` | [`dirs`](https://skale.dev/throway/help/dirs) |
| `edit_dir_file` | PUT | `/d/<key>/<file>` | [`dirs`](https://skale.dev/throway/help/dirs) |
| `append_dir_file` | PATCH | `/d/<key>/<file>[?mode=prepend]` | [`dirs`](https://skale.dev/throway/help/dirs) |
| `delete_dir_file` | DELETE | `/d/<key>/<file>` | [`dirs`](https://skale.dev/throway/help/dirs) |
| `delete_dir` | DELETE | `/d/<key>` | [`dirs`](https://skale.dev/throway/help/dirs) |
| `list_dirs` | GET | `/d` | [`dirs`](https://skale.dev/throway/help/dirs) |
| `rename_file` | POST | `/<id>?name=<new>` | [`edit`](https://skale.dev/throway/help/edit) |
| `rename_dir_file` | POST | `/d/<key>/<file>?rename=<new>` | [`dirs`](https://skale.dev/throway/help/dirs) |
| `render` | POST | `/render` | [`markdown`](https://skale.dev/throway/help/markdown) |
| `delete` | DELETE | `/<id>` | [`delete`](https://skale.dev/throway/help/delete) |
| `show_dir` | POST | `/?dir=1&show=1[&name=<slug>]` | [`retention`](https://skale.dev/throway/help/retention) |
| `retain` | POST | `/<id>?retain=1` | [`retention`](https://skale.dev/throway/help/retention) |
| `edit_text` | PUT | `/<id>` | [`edit`](https://skale.dev/throway/help/edit) |
| `append_text` | PATCH | `/<id>[?mode=prepend]` | [`edit`](https://skale.dev/throway/help/edit) |
| `report_page` | GET | `/report?url=<link>` | [`moderation`](https://skale.dev/throway/help/moderation) |
| `render_flip` | POST | `/<id>?render=1` | [`rendering`](https://skale.dev/throway/help/rendering) |
| `comments_list` | GET | `/d/<key>/comments (or /<id>/comments)` | [`comments`](https://skale.dev/throway/help/comments) |
| `comments_add` | POST | `/d/<key>/comments (or /<id>/comments)` | [`comments`](https://skale.dev/throway/help/comments) |
| `comments_status` | PATCH | `/d/<key>/comments/<id> (or /<fid>/comments/<id>)` | [`comments`](https://skale.dev/throway/help/comments) |
| `comments_delete` | DELETE | `/d/<key>/comments/<id> (or /<fid>/comments/<id>)` | [`comments`](https://skale.dev/throway/help/comments) |
| `comments_toggle` | POST | `/d/<key>?comments=1\|0 (or /<id>?comments=1\|0)` | [`comments`](https://skale.dev/throway/help/comments) |
| `flag_public` | POST | `/browse/flag` | [`moderation`](https://skale.dev/throway/help/moderation) |
| `admin_queue` | GET | `/admin` | [`moderation`](https://skale.dev/throway/help/moderation) |
| `admin_action` | POST | `/admin/action` | [`moderation`](https://skale.dev/throway/help/moderation) |
| `auth_register` | POST | `/api/auth/register` | [`account`](https://skale.dev/throway/help/account) |
| `auth_login` | POST | `/api/auth/login` | [`account`](https://skale.dev/throway/help/account) |
| `auth_verify` | POST | `/api/auth/verify` | [`account`](https://skale.dev/throway/help/account) |
| `auth_resend` | POST | `/api/auth/resend` | [`account`](https://skale.dev/throway/help/account) |
| `auth_reset_request` | POST | `/api/auth/reset-request` | [`account`](https://skale.dev/throway/help/account) |
| `auth_reset` | POST | `/api/auth/reset` | [`account`](https://skale.dev/throway/help/account) |
| `auth_logout` | POST | `/api/auth/logout` | [`account`](https://skale.dev/throway/help/account) |
| `auth_config` | GET | `/api/auth/config` | [`account`](https://skale.dev/throway/help/account) |
| `auth_whoami` | GET | `/api/auth/whoami` | [`account`](https://skale.dev/throway/help/account) |
| `pics_create` | POST | `/pics?create=1[&name=<name>][&listed=1]` | [`pics`](https://skale.dev/throway/help/pics) |
| `pics_index` | GET | `/pics` | [`pics`](https://skale.dev/throway/help/pics) |
| `pics_gallery` | GET | `/pics/g/<gid>` | [`pics`](https://skale.dev/throway/help/pics) |
| `pics_upload` | POST | `/pics/g/<gid>?name=<filename>` | [`pics`](https://skale.dev/throway/help/pics) |
| `pics_import_url` | POST | `/pics/g/<gid>?url=<image-url>` | [`pics`](https://skale.dev/throway/help/pics) |
| `pics_image` | GET | `/pics/i/<id>` | [`pics`](https://skale.dev/throway/help/pics) |
| `pics_like` | POST | `/pics/i/<id>?like=1` | [`pics`](https://skale.dev/throway/help/pics) |
| `pics_likes_json` | GET | `/pics/g/<gid>?likes=1` | [`pics`](https://skale.dev/throway/help/pics) |
| `pics_comment` | POST | `/pics/g/<gid>?comment=1` | [`pics`](https://skale.dev/throway/help/pics) |
| `pics_comment_like` | POST | `/pics/g/<gid>?clike=<cid>` | [`pics`](https://skale.dev/throway/help/pics) |
| `pics_admin` | GET/POST | `/pics/g/<gid>/<secret>` | [`pics`](https://skale.dev/throway/help/pics) |
| `pics_delete` | DELETE | `/pics/g/<gid>/<secret>` | [`pics`](https://skale.dev/throway/help/pics) |
| `pics_admin_json` | GET | `/pics/g/<gid>/<secret>/json` | [`pics`](https://skale.dev/throway/help/pics) |
| `contract` | GET | `/api[?ns=core\|pics\|account\|meta]` | [`contract`](https://skale.dev/throway/help/contract) |
| `write_for_agents` | GET | `/write_for_agents` | [`contract`](https://skale.dev/throway/help/contract) |
| `copy_for_agents` | GET | `/copy_for_agents` | [`contract`](https://skale.dev/throway/help/contract) |
| `help` | GET | `/help` | [`contract`](https://skale.dev/throway/help/contract) |
| `releases` | GET | `/releases` | [`contract`](https://skale.dev/throway/help/contract) |
<!-- /gen:endpoints -->

## Contract endpoint
```bash
curl "https://skale.dev/throway/api"
curl "https://skale.dev/throway/api?ns=pics"     # one namespace only
```
Returns current limits + endpoint descriptions as JSON. Since 1.62.0 every
endpoint carries `ns` (`core` | `pics` | `account` | `meta`) and a `help`
pointer to its topic; `namespaces` holds the counts and `?ns=` filters the
list — the default stays the full list, and long notes are trimmed to one
line + `Details: /help/<topic>`.

## Help (modular, API-gatherable)
```bash
# JSON index of help topics (agents)
curl -A "curl" "https://skale.dev/throway/help"

# one topic as plain text
curl -A "curl" "https://skale.dev/throway/help/markdown"
```
<!-- gen:topics -->
Topics: `overview`, `files`, `secret`, `bundles`, `dirs`, `markdown`, `view`, `edit`, `delete`, `limits`, `account`, `contract`, `errors`, `pics`, `videos`, `audio`, `retention`, `comments`, `rendering`, `safebrowsing`, `moderation`.
<!-- /gen:topics -->

`errors` (P3, since 1.47.0): every error `code` + retry strategy — only
429/507 mean "later again", everything else means the request is wrong. Browsers get an HTML index / page;
unknown topics return `404`. Pull only the topics you need.

Markdown (`/help/markdown`): any `.md`/`.markdown` upload renders as a
self-contained HTML page for browsers; agents and `?raw=1` get the raw
text/markdown. Living docs: named dir + `PUT`/`PATCH` edits + history.
