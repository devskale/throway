<div align="center">

# 🗑️ throway

**A disposable file store, collaborative workspace, and agent scratchpad.**<br>
Upload a file, folder, mini-site, or photo gallery — get a short-lived URL.<br>
**No auth required. No database. Nothing permanent.**

[![Live Instance](https://img.shields.io/badge/live-skale.dev%2Fthroway-2563eb?style=flat-square)](https://skale.dev/throway/)
[![Tests](https://github.com/devskale/throway/actions/workflows/test.yml/badge.svg)](https://github.com/devskale/throway/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-16a34a?style=flat-square)](LICENSE)

[Live Demo](https://skale.dev/throway/) · [Screenshots](#-see-it-in-action) · [Quick Start](#-quick-start) · [For Agents](#-built-for-ai-agents) · [Limits](#-limits--storage-pools) · [API](#-endpoints) · [Self-Hosting](#️-self-hosting--development)

<br>

<a href="https://skale.dev/throway/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screens/home-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/screens/home.png">
    <img alt="throway homepage with unified public search, latest uploads, most accessed docs, and drag-and-drop upload" src="docs/screens/home.png" width="100%">
  </picture>
</a>

<sub>Homepage adapts automatically to Light &amp; Dark mode — Google-style public search, latest &amp; most accessed docs, and drag-and-drop / paste upload.</sub>

</div>

---

## ✨ Why throway?

- **Disposable by design** — files and bundles auto-delete after **4 hours**, workspace dirs slide for **7 days** (up to **14 days** with a free email account), and optional token-gated **retention** pins objects indefinitely.
- **Unlisted by default, searchable when you want** — every upload starts as a secret URL. Opt into public visibility (`listed=1`) to appear in the unified Google-style search [`/browse`](https://skale.dev/throway/browse) with spam flagging and admin moderation.
- **Built for humans *and* AI agents** — browsers get rich HTML, Markdown rendering, dark mode, QR codes, and a live editor; agents get JSON, plain-text `/help/<topic>`, strong `ETag`/`If-Match` concurrency, and a live `/api` contract.
- **Element-bound review comments** — private dir HTML pages and rendered Markdown docs ship with Figma-style pinned comments **ON by default** (pass `&comments=0` to opt out). Agents read comments via JSON and mark them `done`.
- **Media-ready** — dedicated 2 GB round-robin ring buffers for inline **video** (5 MB) and **audio / audiobooks** (up to **64 MB**) with HTTP `Range/206` seeking, plus a 20 GB **event photo gallery** (`/pics`) with likes, stars, and comments.
- **Minimal footprint** — pure Python stdlib HTTP server (`store.py` + `throway/`), flat filesystem storage with atomic JSON writes, zero JS build step, and only `Pillow` (+ optional `pillow-heif`) for image thumbnails & galleries.

---

## 📸 See it in action

### Rendered Markdown, Quick Edit Bar & Pinned Comments
Private Markdown files render with clean typography, a top action bar (`✎ Edit` / `e` shortcut, `History`, `Raw`, `Copy MD`), and **element-bound comments** pinned directly to headings, tables, paragraphs, or code blocks — readable and actionable by agents via `/comments`.

<p align="center">
  <img src="docs/screens/markdown-comments.png" alt="Rendered Markdown document with Quick Edit bar and Figma-style element-bound comments dock" width="100%">
</p>

### Built-in Split Markdown Editor (`?edit=1`)
Edit any text or Markdown file directly in the browser with formatting shortcuts, `⌘S` save, `Save & view`, draft autosave, `ETag` conflict detection, and side-by-side live preview rendered by the exact same server renderer.

<p align="center">
  <img src="docs/screens/editor.png" alt="Split Markdown editor with live rendered preview and toolbar" width="100%">
</p>

### Unified Public Search (`/browse`) & Workspace Dirs (`/d/<key>`)

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screens/browse.png"><img src="docs/screens/browse.png" alt="Unified Google-style public search across files, bundles, dirs and galleries" width="100%"></a>
      <br><sub><b>Unified Public Search (<code>/browse</code>)</b> — multi-term full-text search across public files, bundles, dirs &amp; galleries with highlighted matches, kind/tag facets, view counts, and spam flagging.</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/screens/dir.png"><img src="docs/screens/dir.png" alt="Collaborative workspace dir with files, thumbnails, upload dropzone, history and zip download" width="100%"></a>
      <br><sub><b>Workspace Dirs (<code>/d/&lt;key&gt;</code>)</b> — multi-file folders with 7-day sliding lifetime, per-file edit/raw/rename/delete, thumbnail previews, edit history, and one-click zip export.</sub>
    </td>
  </tr>
</table>

### Event Photo Galleries (`/pics`)
Create a shareable photo album in one click — guests upload batches straight from their phones (JPG, PNG, WebP, GIF, HEIC up to 30 MB/image), like and star favorites into shareable sets, and leave comments.

<p align="center">
  <img src="docs/screens/pics.png" alt="Event photo gallery grid with image likes, stars, upload dropzone and comments" width="100%">
</p>

---

## 🚀 Quick start

> **Live instance:** [`https://skale.dev/throway/`](https://skale.dev/throway/) — try any command below immediately.

### Upload, share & edit files

```bash
# 1. Upload a file → get a short-lived URL (4h default, unlisted)
curl -X POST --data-binary @photo.png \
  "https://skale.dev/throway/?name=photo.png"
# → {"id":"4f2a…","url":"https://skale.dev/throway/4f2a…","editable":false,"comments_enabled":true,…}

# 2. Request a memorable slug URL (browsers get slugs by default; agents opt in with &slug=1)
curl -X POST --data-binary @report.md \
  "https://skale.dev/throway/?name=report.md&slug=1"
# → {"id":"swift-river-otter","url":"https://skale.dev/throway/swift-river-otter",…}

# 3. Disable default-on comments at upload time (for private links)
curl -X POST --data-binary @notes.md \
  "https://skale.dev/throway/?name=notes.md&comments=0"

# 4. Publish publicly to the /browse search index (with tags)
curl -X POST --data-binary @release-notes.md \
  "https://skale.dev/throway/?name=release-notes.md&listed=1&tag=release&tag=docs"

# 5. Burn-after-reading (auto-deletes after the first download)
curl -X POST --data-binary @one-time.txt \
  "https://skale.dev/throway/?name=one-time.txt&once=1"
```

### Collaborative dirs & safe concurrent edits

```bash
# Create or add to a named workspace dir (sliding 7d lifetime; comments ON by default)
curl -X POST -F "f=@architecture.md" -F "f=@openapi.json" \
  "https://skale.dev/throway/?dir=1&name=api-rfc&tag=rfc"

# Edit safely without silent overwrites using ETag / If-Match
ETAG=$(curl -sI "https://skale.dev/throway/d/api-rfc/architecture.md" | awk -F': ' 'tolower($1)=="etag"{print $2}' | tr -d '\r')
curl -X PATCH -H "If-Match: $ETAG" \
  --data-binary $'\n## Follow-up\n- Ready to ship.\n' \
  "https://skale.dev/throway/d/api-rfc/architecture.md"

# Read pinned browser comments as JSON & mark one resolved
curl "https://skale.dev/throway/d/api-rfc/comments"
curl -X PATCH -H "Content-Type: application/json" -d '{"status":"done"}' \
  "https://skale.dev/throway/d/api-rfc/comments/<comment-id>"
```

### Bundles, longer lifetimes & retention

```bash
# Host a throwaway mini-website (2+ multipart files → bundle under one URL)
curl -F "f=@index.html;type=text/html" \
     -F "f=@style.css;type=text/css" \
     "https://skale.dev/throway/"

# Extend lifetime up to 14 days (free account token from POST /api/auth/login)
curl -X POST -H "Authorization: Bearer <session-token>" \
  --data-binary @draft.md \
  "https://skale.dev/throway/?name=draft.md&ttl=14d"

# Pin indefinitely with server-side retain token (or permanent public-write show-dir with &show=1)
curl -X POST -H "Authorization: Bearer <retain-token>" \
  "https://skale.dev/throway/?dir=1&show=1&name=team-board"
```

---

## 🤖 Built for AI agents

Throway is designed around **PRIO 1 self-service**: an agent needs zero hardcoded documentation — it discovers limits, endpoints, and capabilities directly from the live server.

```bash
curl "https://skale.dev/throway/api"                 # Live machine-readable contract (JSON)
curl "https://skale.dev/throway/api?ns=core"         # Filter contract by namespace (core|pics|account|meta)
curl -A "curl" "https://skale.dev/throway/help"      # Modular plain-text help topic index
curl -A "curl" "https://skale.dev/throway/help/dirs" # Pull only the topic you need
curl "https://skale.dev/throway/write_for_agents"    # Compact all-in-one agent primer
```

**Key agent semantics:**
- **Trust response fields, never guess:** every object declares `editable` (content capability), `writable` (permission), `listed`, `comments_enabled`, `renderable`, and `persistence`.
- **Comments default ON for private objects:** pass `&comments=0` on upload/create if you deliberately want a private file or dir without comments. Public (`listed=1`) objects default OFF (`&comments=1` to allow).
- **Identity implies HTML rendering:** anonymous HTML uploads download safely; uploads authenticated with an account session or retain token render inline as web pages (`renderable: true`).
- **Stable error codes:** every error JSON includes a machine-readable `code` (`bad_request`, `write_denied`, `precondition_failed`, `rate_limited`, `pool_full`, …). Only `429` and `507` (with `Retry-After`) should be retried blindly.

See **[`AGENTS.md`](AGENTS.md)** for the full semantics guide and **[`API.md`](API.md)** for the complete reference.

---

## 📊 Limits & storage pools

| Resource | Default / Limit | Notes |
|----------|----------------|-------|
| **Files & Bundles** | **4 h** TTL · **5 MB** max · **100 MB** pool | Oldest evicted first; free account unlocks `ttl=` up to **14 d** |
| **Workspace Dirs** | **7 d** sliding TTL (max **14 d**) · **50** edits history | Every add/edit/delete slides expiry forward; optional `&write=1` protection |
| **Videos** (`video/*`) | **5 MB** / clip · **2 GB** ring buffer | Round-robin eviction (oldest upload first); plays inline with `Range/206` seeking |
| **Audio** (`audio/*`) | **64 MB** / file · **2 GB** ring buffer | Audiobooks (`mp3`, `m4a`/`m4b`, `ogg`, `flac`, `wav`); plays inline with `Range/206` |
| **Pics Galleries** (`/pics`) | **30 MB** / image · **90 d** · **20 GB** pool | Recompressed to ≤ 2048 px WebP (EXIF/GPS stripped, GIF/HEIC supported); 507 when full, never evicts |
| **Retention** | **Indefinite** (never expires, never evicted) | Server-side `THROWAWAY_RETAIN_TOKEN`; `&show=1` creates public-write retained dirs |
| **Rate limit** | **100 req/min** per IP | Public comments & spam flags carry separate stricter per-IP limits |

---

## 🧭 Endpoints

<details>
<summary><b>Click to expand the full HTTP endpoint reference</b> (or fetch live JSON from <code>GET /throway/api</code>)</summary>

### Files & Bundles
| Method | Path | Action |
|--------|------|--------|
| `POST` | `/?name=<file>[&ttl=][&share=][&once=1][&listed=1][&comments=0\|1][&slug=1]` | Upload a single file (raw body, multipart, or `?url=` remote import) |
| `POST` | `/` | Upload a bundle (multipart, 2+ files under one URL) |
| `GET` | `/<id>` · `/<id>/<file>` | Download / view inline (`?download=1`, `?raw=1`, `?thumb=1`, `Range/206`) |
| `PUT` / `PATCH` | `/<id>` | Replace / append / prepend (`?mode=prepend`) text (`If-Match` supported) |
| `POST` | `/<id>?name=<new>` · `?tag=<t>` · `?listed=1\|0` · `?comments=1\|0` · `?render=1` · `?retain=1` | Rename, tag, publish/withdraw, toggle comments, enable HTML rendering, or retain |
| `GET` | `/<id>/history` | Edit history for a single file |
| `DELETE` | `/<id>` | Delete a file, bundle, or dir |

### Workspace Dirs & Element-Bound Comments
| Method | Path | Action |
|--------|------|--------|
| `POST` | `/?dir=1[&name=][&listed=1][&comments=0\|1][&tag=][&ttl=][&write=1][&show=1]` | Create (or add multipart files to) a dir |
| `GET` | `/d` | List public (`listed=1`) dirs (`?q=`, `?tag=`, `?sort=`) |
| `GET` | `/d/<key>` · `/d/<key>/<file>` | View dir listing (HTML/JSON), download `?zip=1`, or open a file (`?edit=1`, `?raw=1`) |
| `POST` | `/d/<key>[?create=1&comments=0\|1]` | Add files to a dir (`?create=1` creates if missing) |
| `PUT` / `PATCH` / `DELETE` | `/d/<key>/<file>` | Create/replace/append or delete a file in a dir |
| `GET` | `/d/<key>/history` | Dir edit history (last 50 edits) |
| `GET` / `POST` | `/d/<key>/comments` · `/<id>/comments` | List or add element-bound comments (`target`, `text`, `author?`) |
| `PATCH` / `DELETE` | `/d/<key>/comments/<cid>` · `/<id>/comments/<cid>` | Resolve (`open`/`done`) or delete a comment |
| `GET` | `/assets/comments.js` | Drop-in comment UI (auto-injected on private dir HTML & rendered `.md` pages) |

### Public Search, Moderation & Pics Galleries
| Method | Path | Action |
|--------|------|--------|
| `GET` | `/browse[?q=&type=&tag=&sort=]` | Unified public search across files, bundles, dirs & galleries (HTML / JSON) |
| `POST` | `/browse/flag` | Flag public spam (`kind`, `id`, `reason?`); auto-hides at 3 distinct reporters |
| `GET` / `POST` | `/admin` · `/admin/action` | Admin moderation dashboard & API (`delete`, `unlist`, `dismiss`, `clear_comments`) |
| `POST` / `GET` | `/pics?create=1` · `/pics` | Create or browse public event photo galleries |
| `GET` / `POST` | `/pics/g/<gid>` · `/pics/i/<pid>` | View gallery / upload images / toggle `?like=1` / `?comment=1` / `?stars=` / `?sort=likes` |
| `GET` / `POST` | `/pics/g/<gid>/<secret>` | Per-gallery admin (`hide`, `unhide`, `delete`, `up`, `down`) |

### Accounts, Discovery & Utilities
| Method | Path | Action |
|--------|------|--------|
| `POST` | `/api/auth/register` · `/api/auth/login` | Free email account — unlocks `ttl=` up to 14d (cookie or Bearer token) |
| `POST` | `/render` | Render Markdown to HTML without storing |
| `GET` | `/api` · `/help` · `/help/<topic>` · `/write_for_agents` | Live contract (incl. `safe_browsing` status), modular help & agent primer |

</details>

---

## 🛠️ Self-hosting & development

### Run locally in 10 seconds

```bash
git clone https://github.com/devskale/throway.git
cd throway
python3 -m venv .venv
.venv/bin/pip install pillow        # optional: pillow-heif for HEIC galleries

# Run locally on http://127.0.0.1:8111/ (THROWAWAY_PREFIX="" serves at root without nginx)
THROWAWAY_PREFIX="" THROWAWAY_ROOT=./data STORE_PORT=8111 .venv/bin/python store.py
```

### Key environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `THROWAWAY_ROOT` | `/srv/storage2/throway` | Storage root directory on disk |
| `STORE_PORT` | `8111` | HTTP listen port |
| `THROWAWAY_PREFIX` | `/throway` | External mount prefix (`""` for root) |
| `THROWAWAY_PUBLIC_BASE` | `https://skale.dev/throway` | Canonical public base URL for links & `/api` |
| `THROWAWAY_RETAIN_TOKEN` | *(unset)* | Comma-separated token(s) enabling indefinite retention & admin fallback |
| `THROWAWAY_ADMIN_TOKEN` | *(unset)* | Dedicated token for `/admin` moderation |
| `THROWAWAY_DEFAULT_PRIVATE_COMMENTS` | `1` | Default-on comments for private links (`0` to invert) |
| `THROWAWAY_DEFAULT_PUBLIC_COMMENTS` | `0` | Default-off comments for `listed=1` links |

> **Reverse proxy note:** Behind nginx, set `client_max_body_size 68m` on every proxy hop so 64 MB audio uploads reach the server's JSON limit handler instead of returning an nginx HTML 413.

### Run the test suite

```bash
# 462 behavior & unit tests (spawns real store.py subprocesses against tmp storage)
.venv/bin/python -m pytest tests/ -q

# Lint & release consistency check
ruff check store.py throway/
bash scripts/release-check.sh
```

---

## 📚 Documentation

- **[`AGENTS.md`](AGENTS.md)** — semantics & self-service guide for AI agents and scripts
- **[`API.md`](API.md)** — complete endpoint, limit, and error reference
- **[`RELEASES.md`](RELEASES.md)** — full changelog from `1.0` to current
- **[`CONTEXT.md`](CONTEXT.md)** — architecture & module map
- **[`PRD.md`](PRD.md)** — product requirements

## 📄 License

[MIT](LICENSE) © 2026 devskale
