<div align="center">

# 🗑️ throway

**A disposable file store. Upload a thing, get a short-lived URL. No auth. Nothing permanent.**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Zero deps](https://img.shields.io/badge/dependencies-zero-4caf50)](store.py)
[![Status](https://img.shields.io/badge/status-live-00c853)](#-live-instance)

Share a file, pass data between agents, host a throwaway website, or keep a
text scratchpad — without accounts, without setup, without leftovers.
Everything you upload is **short-lived and auto-expires** (files/bundles in
4 hours, dirs in up to 14 days) and disappears.

</div>

---

## ✨ Why throway?

- **Disposable by design** — nothing is permanent. Files/bundles live 4
  hours; dirs up to 14 days. No cleanup, no clutter.
- **Dead simple** — one `curl` to upload, one URL to share.
- **Zero dependencies** — a single Python stdlib file. Runs anywhere.
- **Agent-friendly** — self-describing API with a machine-readable contract.
- **No auth needed** — upload, share, forget (an optional free account unlocks longer lifetimes).

## 🚀 Quick start

```bash
# upload a file → get a URL back
curl -X POST --data-binary @photo.png \
  "https://skale.dev/throway/?name=photo.png"

# → {"id":"4f2a…","url":"https://skale.dev/throway/4f2a…","size":148,…}

# readable URL (browsers get this by default; agents opt in) since 1.68.0
curl -X POST --data-binary @photo.png \
  "https://skale.dev/throway/?name=photo.png&slug=1"
# → {"id":"luminous-steppe-ostrich","url":"https://skale.dev/throway/luminous-steppe-ostrich",…}

# longer lifetime (anonymous max 4h; free email registration unlocks 14d)
curl -X POST --data-binary @note.txt \
  "https://skale.dev/throway/?name=note.txt&ttl=24h"

# chosen, memorable share name instead of a random id -> /d/my-note
curl -X POST --data-binary @note.txt \
  "https://skale.dev/throway/?share=my-note"

# burn-after-reading: auto-deletes after the first download
curl -X POST --data-binary @secret.txt \
  "https://skale.dev/throway/?name=secret.txt&once=1"

# never-expiring upload (needs a server-side retain token)
curl -X POST --data-binary @skill.tar.gz \
     -H "Authorization: Bearer <retain-token>" \
     "https://skale.dev/throway/?name=skill.tar.gz"

# show-dir: permanent + everyone with the URL can read AND edit
curl -X POST -H "Authorization: Bearer <retain-token>" \
     "https://skale.dev/throway/?dir=1&show=1&name=team-board"
```

```bash
# upload a bundle (a mini website) → one URL, files at /<id>/<file>
curl -F "f=@index.html;type=text/html" \
     -F "f=@style.css;type=text/css" \
     "https://skale.dev/throway/"
# → {"id":"…","bundle":true,"files":[{name,url,size,content_type},…]}
```

```bash
# download / view
curl "https://skale.dev/throway/<id>"

# edit text (replace / append)
curl -X PUT   --data-binary "new text"     "https://skale.dev/throway/<id>"
curl -X PATCH --data-binary "append this"  "https://skale.dev/throway/<id>"

# delete
curl -X DELETE "https://skale.dev/throway/<id>"
```

> **Live instance:** `https://skale.dev/throway/`

## 🧭 Endpoints

| Method | Path | Action |
|--------|------|--------|
| `POST` | `/throway/?name=<file>` | upload a file (raw body or multipart) |
| `POST` | `/throway/` | upload a bundle (multipart, 2+ files) |
| `POST` | `/throway/?dir=1[&name=<name>]` | create a dir (unnamed or named; `&listed=1`, `&tag=`, `&ttl=`) |
| `GET` | `/throway/d` | list dirs (only `listed=1`; filter/sort via query) |
| `GET` | `/throway/d/<key>` | view a dir (listing / zip / files) |
| `POST` | `/throway/d/<key>` | add files to a dir (404 + `hint` if missing; `?create=1` = create-or-get; raw body: `?name=` sets the filename) |
| `GET` | `/throway/d/<key>/history` | edit history (JSON for agents, HTML for browsers) |
| `PUT`/`PATCH` | `/throway/d/<key>/<file>` | edit/append text in a dir |
| `DELETE` | `/throway/d/<key>` | delete a dir |
| `DELETE` | `/throway/d/<key>/<file>` | remove one file from a dir |
| `GET`/`POST` | `/throway/d/<key>/comments` · `/throway/<id>/comments` | **element-bound comments** — list / add (JSON: `target`, `text`, `author?`); **default ON** on private links, opt-in (`?comments=1`) & strictly limited on public links (since 1.66.0 / 1.79.0) |
| `PATCH`/`DELETE` | `/throway/d/<key>/comments/<id>` · `/throway/<fid>/comments/<id>` | mark a comment `open`/`done` / remove it |
| `POST` | `/throway/d/<key>?comments=1\|0` · `/throway/<id>?comments=1\|0` | enable or disable comments on a dir, file or bundle (required for public objects) |
| `GET` | `/throway/assets/comments.js` | the **comment client** — auto-injected on private dir HTML & rendered Markdown pages (opt out: `?comments=0`) |
| `GET` | `/throway/<id>` | download / view a file, bundle root, or dir listing |
| `GET` | `/throway/browse` | **unified public search & index**: all `listed=1` files, bundles, dirs & galleries at once (JSON for agents, Google-style search page for browsers); `?q=<terms>&tag=&type=file\|dir\|bundle\|gallery\|image\|video\|audio\|text\|pdf&sort=relevance\|created\|views\|name\|size\|expires` |
| `POST` | `/throway/<id>?listed=1` | publish (`1`) or withdraw (`0`) a file or bundle in the public index — default uploads stay unlisted |
| `POST` | `/throway/browse/flag` | **flag public spam** (`kind=file\|bundle\|dir\|gallery`, `id`, `reason?`); auto-hides at 3 distinct reporters (retained exempt, since 1.78.0) |
| `GET`/`POST` | `/throway/admin` · `/throway/admin/action` | **admin moderation** (HTML dashboard + JSON API; `THROWAWAY_ADMIN_TOKEN` or `THROWAWAY_RETAIN_TOKEN`): review flags and `delete`, `unlist`, or `dismiss` any public item |
| `GET` | `/throway/<id>/<file>` | fetch one file from a bundle/dir |
| `GET` | `/throway/d/<key>?zip=1` | download a whole dir as zip |
| `GET` | `/throway/<id>?download=1` | force download |
| `POST` | `/throway/<id>?render=1` · `/throway/d/<key>?render=1` | **make HTML a page** (token or session) — since 1.71.0 anonymous HTML is a download; identity implies `renderable` |
| `PUT` | `/throway/<id>` | replace text (text only) |
| `PATCH` | `/throway/<id>` | append text (text only) |
| `DELETE` | `/throway/<id>` | delete file / bundle / dir |
| `POST` | `/throway/pics?create=1[&name=][&listed=1]` | **create a gallery** → per-gallery admin token (shown once) |
| `GET` | `/throway/pics` | gallery index (listed galleries; HTML + create form) |
| `GET` | `/throway/pics/g/<gid>` | one gallery (HTML grid / JSON) |
| `POST` | `/throway/pics/g/<gid>?name=<file>` | upload an image (raw or multipart batch) |
| `GET` | `/throway/pics/i/<id>` | serve one gallery image (`?thumb=1` for preview) |
| `POST` | `/throway/pics/i/<id>?like=1` | **toggle an image like** → `{id, likes, liked}` |
| `POST` | `/throway/pics/g/<gid>?comment=1` | **add a comment** (form/JSON: `name`, `text`) |
| `POST` | `/throway/pics/g/<gid>?clike=<cid>` | toggle a comment like |
| `GET` | `/throway/pics/g/<gid>?likes=1` | cheap like/comment counters (polling) |
| `GET` | `/throway/pics/g/<gid>?sort=likes` | gallery ranked by likes |
| `GET` | `/throway/pics/g/<gid>?stars=<p1>,<p2>` | shared star-set link: starred pids first, rest after (private selection, since 1.43.0) |
| `GET`/`POST` | `/throway/pics/g/<gid>/<secret>` | gallery admin: page / `/json` / actions (`hide`,`unhide`,`delete`,`up`,`down`) |
| `GET` | `/throway/api` | machine-readable contract (JSON); since 1.72.0 with `safe_browsing` — the host's Google Safe Browsing status (`clear` / `listed` / `unknown`) |
| `GET` | `/throway/help` | modular help index (JSON for agents, HTML for browsers) |
| `GET` | `/throway/help/<topic>` | one help topic (plain text for agents) |
| `GET` | `/throway/write_for_agents` | agent description (plain text) |
| `GET` | `/throway/copy_for_agents` | copy-pasteable agent description (HTML) |

## 📊 Limits

| Limit | Value |
|-------|-------|
| URL lifetime | **4 hours** default; `ttl=` extends — anonymous ≤ 4h, free account ([/help/account](https://skale.dev/throway/help/account)) up to 14 days |
| Dir lifetime | **sliding** (default 7 days; every add/edit/delete extends; `ttl=`: anonymous ≤ 7d, account up to 14d) |
| Dir history | **last 50 edits** per dir |
| Browser workspace | dir pages have **add files** (no-JS form), per-file **edit / raw / delete**, zip, history, copy, delete; `?edit=1` opens a text editor (PUT/PATCH); HTML 404 pages for expired links (since 1.60.0); **dark mode** + **QR code** in the result (since 1.63.0); the `?edit=1` editor has line numbers, draft autosave, ⌘S, markdown preview, conflict compare, new-file/rename on dir pages (since 1.65.0) |
| Editing contract | `PUT /d/<key>/<new>` **creates** a missing file (201) · `PATCH ?mode=prepend` · rename via `?rename=` / `?name=` · `GET /<id>/history` for single files · `POST /render` (markdown → HTML, nothing stored) (since 1.64.0) |
| Concurrency | every file GET/HEAD carries an **`ETag`**; `If-Match` on PUT/PATCH → `412` instead of a silent overwrite; `If-None-Match` → `304` (since 1.62.0) |
| Account API | `POST /api/auth/login` returns a `token` — send as `X-Throway-Session` or `Authorization: Bearer` to unlock `ttl=` up to 14 days without cookies; `/api?ns=pics` filters the contract by namespace (since 1.62.0) |
| Max file size | **5 MB** — audio files (audiobooks) up to **64 MB** |
| Pool size | **100 MB** (oldest evicted first) |
| Rate limit | **100 req/min** per IP |
| **Retention** | token-gated: uploads with the retain token **never expire** & are never evicted; public read, token-gated write; **show-dirs** (`&show=1`): permanent dirs everyone with the URL can edit ([details](API.md#retention-indefinite-objects-token-gated-since-1440)) |
| **pics galleries** | shared pool **20 GB** (full = uploads rejected with 507, never evicted), images fixed **90 days** (gallery slides on upload), max **30 MB** per image, recompressed to ≤ 2048 px WebP (GIFs pass through, HEIC supported) |
| **videos** | own **2 GB** ring buffer — round robin: the **oldest upload is evicted first** when full, retained clips never; single files with a `video/*` type, max 5 MB per clip, 4 h lifetime as usual; links **play inline** in the browser, `?download=1` downloads ([details](API.md#videos--ring-buffer-since-1730)) |
| **audio** | own **2 GB** ring buffer (same round robin, never evicts videos and vice versa), single files with a `audio/*` type — mp3, m4a/m4b, ogg, flac, wav — up to **64 MB** per file; links **play inline** in the native audio player ([details](API.md#audio--audiobooks-since-1750)) |

## 🖼️ Behavior

- **Unlisted by default, public on request** (1.76.0 / 1.77.0): an upload is a
  secret URL — nothing lists it. Tick **public** on the homepage (or pass
  `listed=1`) and it appears in the unified public search
  [`/throway/browse`](https://skale.dev/throway/browse) alongside public
  bundles, dirs and galleries (Google-style multi-term `?q=` search across
  names, tags and inner filenames, filterable by type/tag and sortable —
  JSON for agents, search page for browsers); `POST /<id>?listed=1|0`
  publishes or withdraws later. Public dirs alone also stay in `/throway/d`.
- **Images, text-like types (text, html, json, pdf, svg) and videos** render
  inline in the browser — videos in the native player, with seeking
  (Range/206, 1.74.0). Everything else downloads. Append `?download=1` to
  force a download of any file.
- **Bundles** (2+ files) are served under one URL: browsers get `index.html`
  rendered inline (a real throwaway website), agents get a zip, and each file
  is reachable at `/throway/<id>/<filename>`. The whole bundle shares one
  4-hour expiry and is evicted as one unit.
- **Videos** (1.73.0) are single files in their **own ring buffer** (2 GB):
  when it is full the **oldest upload is evicted first** — round robin, reads
  don't refresh; bundle parts and dir files stay in the regular pool.
  **Play online, download on demand** (1.74.0): the link opens in the
  browser's native player and seeks (Range/206 on every file serve);
  `?download=1` or the player's download menu saves the clip.
- **Audio** (1.75.0) — audiobook chapters are single `audio/*` files up to
  **64 MB** in their **own ring buffer** (2 GB), played in the browser's
  native audio player; the homepage accepts them in the dropzone and shows
  a player right after the upload. Upload chapters one at a time (2+ files
  in one upload become a bundle, and bundle parts keep 5 MB).
- **Preview cards (1.54.0)**: shared links show og/twitter preview cards on
  X, Slack, Discord & Co. — HTML pages keep their own card if they have one,
  otherwise crawlers get title/description from the page plus the throway
  brand image. Browsers/agents get byte-identical responses.
- **Dirs** are long-lived, nameable collections under `/d/<key>`: create one,
  keep adding files and editing them over days, with a **sliding lifetime**
  (default 7 days) and a lightweight **edit history**. `GET /d/<key>` returns
  a JSON listing to agents / an HTML page to browsers.
- **Comments are data** — a shared page is commented in the browser, pinned
  to a block (`target`), and an agent reads them with
  `GET /d/<key>/comments` and acks with `PATCH …/done`
  ([details](API.md#comments--element-bound-per-dir-since-1660)).
- **Text files** are editable — `PUT` rewrites the whole content, `PATCH` appends.
  Images are immutable.
- **File URLs are never listed** on the main page — you only get them from the
  upload response. The page shows live stats instead.

## 🤖 For agents

Throway is built to be consumed by other programs. **The core principle
(PRIO 1): an agent needs nothing pre-loaded — it pulls everything it needs
from the HTML pages, then confirms exact details via `/api` and `/help`.**

```bash
curl "https://skale.dev/throway/"              # HTML homepage (embedded Agent info)
curl "https://skale.dev/throway/api"           # machine-readable contract (JSON)
curl -A "curl" "https://skale.dev/throway/"    # --help summary + pointers
curl "https://skale.dev/throway/write_for_agents"  # full usage guide
```

Help is **modular** — fetch an index, then pull only the topics you need:

```bash
curl -A "curl" "https://skale.dev/throway/help"       # JSON topic index
curl -A "curl" "https://skale.dev/throway/help/dirs"   # one topic
```

See **[`AGENTS.md`](AGENTS.md)** for the complete agent guide.

## 🛠️ Deploy

| Piece | How |
|-------|-----|
| Server | Python stdlib: [`store.py`](store.py) (entry) + [`throway/`](throway/) package — only external dep: Pillow (+ `pillow-heif` for HEIC) |
| Service | systemd `throway-store.service` (port `8111`, auto-start/restart) |
| Proxy | nginx chain: amd2 (`skale.dev`) → amd (`lubo.skale.dev`) → lubu — a `/throway/` location on every hop; body limits must match on all of them (68 MB since 1.75.0) |
| Storage | `/srv/storage2/throway/` (USB HDD) — `pics/` subdir = gallery pool |
| Tests | `pytest tests/` (34 behavior tests, subprocess-based) |

```bash
# run it anywhere
python3 store.py

# run the tests
.venv/bin/python -m pytest tests/ -q
```

## 📚 Docs

- **[`AGENTS.md`](AGENTS.md)** — guide for agents & programs
- **[`API.md`](API.md)** — full API reference
- **[`PRD.md`](PRD.md)** — product requirements

## 📄 License

[MIT](LICENSE) © 2026 devskale

## SOTA-Agent-Schnitt (1.47.0)

* `/help/errors` — maschinenlesbare Fehler-Tabelle + Retry-Strategie
* `?json=1` / `?html=1` — Listing-Repräsentation erzwungen (Custom-UA-fest)
* Multipart-Bridge: `POST /?dir=1[&name=]` mit Parts → initial files,
  auf existierendem Dir → add (retry-safe)

