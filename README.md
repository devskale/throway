<div align="center">

# 🗑️ throway

**A disposable file store, collaborative workspace, and AI-agent scratchpad.**<br>
Upload a file, folder, mini-website, audiobook, or photo gallery — get a short-lived URL back.<br>
**No auth required. No database. Zero JS build step. Nothing permanent.**

[![Live Instance](https://img.shields.io/badge/live-skale.dev%2Fthroway-2563eb?style=flat-square)](https://skale.dev/throway/)
[![Tests](https://github.com/devskale/throway/actions/workflows/test.yml/badge.svg)](https://github.com/devskale/throway/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Docker](https://img.shields.io/badge/docker-ready-2496ed?style=flat-square&logo=docker&logoColor=white)](Dockerfile)
[![License: MIT](https://img.shields.io/badge/license-MIT-16a34a?style=flat-square)](LICENSE)

[Live Demo](https://skale.dev/throway/) · [Screenshots](#-see-it-in-action) · [Quick Start](#-quick-start) · [For AI Agents](#-built-for-ai-agents) · [Architecture](#️-architecture--storage-pools) · [Security](#-security--privacy) · [Self-Hosting](#️-self-hosting)

<br>

<a href="https://skale.dev/throway/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screens/home-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/screens/home.png">
    <img alt="throway homepage in light and dark mode with drag-and-drop upload first, then public search and latest uploads" src="docs/screens/home.png" width="100%">
  </picture>
</a>

<sub>Adapts automatically to GitHub Light &amp; Dark mode — Google-style public search, latest &amp; most accessed docs, and drag-and-drop / clipboard paste upload.</sub>

</div>

---

## ✨ Why throway?

Most file-sharing tools force accounts, databases, or opaque web UIs that break scripts. **throway** treats **humans and AI agents as first-class citizens** on top of one tiny, auditable Python stdlib HTTP server and a flat filesystem:

| Primitive | Route | Default Lifetime | What it's great for |
|---|---|---|---|
| **Single File** | `/<id>` | **4 h** *(14 d w/ free account)* | One-shot drops, burn-after-reading (`?once=1`), inline Markdown, video clips & 64 MB audiobooks (`Range/206`) |
| **Bundle** | `/<id>/` | **4 h** | Multi-file static mini-websites (`index.html` renders inline; agents get a `.zip`) |
| **Workspace Dir** | `/d/<key>` | **7 d sliding** *(max 30 d)* | Collaborative folders with memorable names, in-browser split editor, `ETag` concurrency & 50-edit history |
| **Pinned Comments** | `/<id>/comments` · `/d/<key>/comments` | *Tied to object* | Figma-style review pins ON by default on private links (`&comments=0` opt-out); agents read JSON & mark `done` |
| **Event Gallery** | `/pics/g/<gid>` | **90 d** *(20 GB pool)* | Phone-friendly photo albums (JPG/PNG/WebP/GIF/HEIC), lossless metadata strip, likes, stars & per-gallery admin |

- **Unlisted by default, searchable on request** — every upload starts as a secret URL. Add `listed=1` to publish into the unified full-text search [`/browse`](https://skale.dev/throway/browse) with spam flagging & `/admin` moderation.
- **Self-describing API** — agents never need pre-loaded docs: `GET /api`, `GET /help/<topic>`, `Link: <…/api>; rel="help"`, `editable`/`writable`/`persistence` flags, and stable machine-readable error `code`s with `hint`s.
- **Hardened out of the box** — strict CSP sandboxes + nonce-based Markdown CSP, identity-gated HTML rendering, DNS-rebinding-safe SSRF IP pinning, lossless JPEG/PNG/WebP EXIF stripping, Safe Browsing watchdog, and 512 HTTP behavior tests.

---

## 📸 See it in action

### 1. Rendered Markdown, Quick Edit Bar & Element-Bound Comments
Private `.md` files render with clean typography, a top action bar (`✎ Edit` / `e` shortcut, `History`, `Raw`, `Copy MD`), and **Figma-style pinned comments** anchored directly to headings, tables, paragraphs, or code blocks — readable and resolvable by agents over JSON.

<p align="center">
  <img src="docs/screens/markdown-comments.png" alt="Rendered Markdown document with Quick Edit bar and Figma-style element-bound comments dock" width="100%">
</p>

### 2. Split Markdown Editor (`?edit=1`)
Edit any text or Markdown file right in the browser with formatting shortcuts, `⌘S` save, `Save & view`, draft autosave, `ETag` / `If-Match` conflict detection, and side-by-side live preview rendered by the exact same server renderer.

<p align="center">
  <img src="docs/screens/editor.png" alt="Split Markdown editor with live rendered preview and formatting toolbar" width="100%">
</p>

### 3. Instant Share Link + QR Code & Collaborative Workspace Dirs

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screens/upload-qr.png"><img src="docs/screens/upload-qr.png" alt="Completed upload card with memorable slug URL, copy button, QR code, and live storage ring meters" width="100%"></a>
      <br><sub><b>Instant Share Card &amp; QR Code</b> — memorable <code>adjective-scene-animal</code> slug URLs, one-click copy/open/edit/delete, desktop-to-phone QR code, and live pool &amp; media-ring meters.</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/screens/dir.png"><img src="docs/screens/dir.png" alt="Collaborative workspace dir with files, thumbnails, upload dropzone, history and zip download" width="100%"></a>
      <br><sub><b>Workspace Dirs (<code>/d/&lt;key&gt;</code>)</b> — multi-file folders with 14-day sliding lifetime, per-file edit/raw/rename/delete, thumbnail previews, edit history, and one-click zip export.</sub>
    </td>
  </tr>
</table>

### 4. Unified Public Search (`/browse`) & Admin Moderation (`/admin`)

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screens/browse.png"><img src="docs/screens/browse.png" alt="Unified Google-style public search across files, bundles, dirs and galleries" width="100%"></a>
      <br><sub><b>Unified Public Search (<code>/browse</code>)</b> — multi-term AND full-text search across public files, bundles, dirs &amp; galleries with highlighted matches, kind/tag facets, view counts, and spam flagging.</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/screens/admin.png"><img src="docs/screens/admin.png" alt="Admin moderation dashboard with flagged spam queue and live public items takedown controls" width="100%"></a>
      <br><sub><b>Admin Moderation (<code>/admin</code>)</b> — community spam-flagging queue (auto-hides at 3 distinct reporters) with one-click <code>Dismiss</code>, <code>Unlist</code>, <code>Delete</code>, and <code>Clear comments</code>.</sub>
    </td>
  </tr>
</table>

### 5. Event Photo Galleries (`/pics`)
Create a shareable photo album in one click — guests upload batches straight from their phones (JPG, PNG, WebP, GIF, HEIC up to 30 MB/image, EXIF/GPS stripped losslessly), like and star favorites into shareable sets, and leave guestbook comments.

<p align="center">
  <img src="docs/screens/pics.png" alt="Event photo gallery grid with image likes, stars, upload dropzone and guestbook comments" width="100%">
</p>

---

## 🚀 Quick start

> **Live instance:** [`https://skale.dev/throway/`](https://skale.dev/throway/) — try any command below immediately.

### Upload, share & publish files

```bash
# 1. Upload a file → short-lived unlisted URL (4h default)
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
# Create or add to a named workspace dir (sliding 14d lifetime; comments ON by default)
curl -X POST -F "f=@architecture.md" -F "f=@openapi.json" \
  "https://skale.dev/throway/?dir=1&name=api-rfc&tag=rfc"

# Edit safely without silent overwrites using ETag / If-Match
ETAG=$(curl -sI "https://skale.dev/throway/d/api-rfc/architecture.md" \
  | awk -F': ' 'tolower($1)=="etag"{print $2}' | tr -d '\r')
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

Throway is designed around **PRIO 1 self-service**: an agent needs zero hardcoded documentation — it discovers live limits, endpoints, and semantics directly from the server.

```bash
curl "https://skale.dev/throway/api"                 # Live machine-readable contract (JSON)
curl "https://skale.dev/throway/api?ns=core"         # Filter by namespace (core|pics|account|meta)
curl -A "curl" "https://skale.dev/throway/help"      # Modular plain-text help topic index
curl -A "curl" "https://skale.dev/throway/help/dirs" # Pull only the topic you need
curl "https://skale.dev/throway/write_for_agents"    # Compact all-in-one agent primer
```

**Agent contract highlights:**
- **Feature discovery from responses:** trust `editable` (content), `writable` (permission), `listed`, `comments_enabled`, `renderable`, and `persistence` over any static doc.
- **No silent overwrites:** send `If-Match: "<etag>"` on `PUT`/`PATCH`; stale tags return `412 precondition_failed` with `current_etag`. Use `Idempotency-Key` on retries.
- **Comments default ON for private objects:** pass `&comments=0` at upload/create to opt out; public (`listed=1`) objects default OFF (`&comments=1` to allow).
- **Stable error codes:** every error JSON includes a machine-readable `code` (`bad_request`, `write_denied`, `precondition_failed`, `length_required`, `too_large`, `rate_limited`, `pool_full`, …) + actionable `hint`. Only `429` and `507` (with `Retry-After`) should be retried unchanged.

See **[`AGENTS.md`](AGENTS.md)** for the full semantics guide and **[`API.md`](API.md)** for the complete reference.

---

## 🏗️ Architecture & storage pools

Everything runs in a single Python process with isolated per-namespace locks (`throway/storage.py`), unique-temp atomic JSON writes, and four independent storage budgets so heavy media or galleries never evict text notes:

```mermaid
flowchart LR
    Client["Browser / Agent / Phone"] --> HTTP["store.py (ThreadingHTTPServer + _RequestKit)"]
    HTTP --> Guard["guard.py · retain.py · authreg.py"]
    HTTP --> Core["Files · Bundles · /d Dirs\n100 MB LRU Pool (4h / 14d sliding)"]
    HTTP --> Video["media.py (video/*)\n2 GB FIFO Ring · 5 MB/file · Range/206"]
    HTTP --> Audio["media.py (audio/*)\n2 GB FIFO Ring · 64 MB/file · Range/206"]
    HTTP --> Pics["pics.py (/pics)\n20 GB Pool · 90d · 507 on full"]
    HTTP --> Social["comments.py · browse.py · moderation.py · safebrowse.py"]
```

---

## 🔒 Security & privacy

Throway is built for open, zero-auth links while defending operators and browsers against real-world abuse (see **[`SECURITY.md`](SECURITY.md)** for full details):

- **Strict CSP & XSS isolation:** All uploaded HTML (single, bundle, dir) runs inside an opaque-origin `CSP sandbox` (`form-action 'none'; frame-ancestors 'none'`). Rendered Markdown enforces attribute/tag escaping plus a per-request **nonce-based CSP** (`default-src 'none'`). SVGs run scriptless.
- **Identity-gated HTML rendering:** Anonymous HTML uploads download as attachments (`renderable: false`), defeating drive-by phishing/quishing lures; authenticated uploads render inline. If the operator turns the gate off, browsers see a click-through warning page before anonymous HTML, and anonymous dir HTML runs in an opaque origin.
- **Report any link:** `/report` (or `POST /browse/flag`) puts any object, listed or not, into the operator queue at `/admin`.
- **SSRF & DNS-rebinding protection:** `?url=` imports validate every redirect hop against `not ip.is_global` (blocking loopback, RFC 1918, link-local, CGNAT `100.64.0.0/10`, and IPv4-mapped private IPv6) and pin each HTTP/TLS connection to the validated IP (with proper `Host` + SNI/certificate verification).
- **Zero metadata leaks in `/pics`:** Lossless EXIF/GPS/XMP/comment stripping for **JPEG, PNG, and WebP** before storage, plus Pillow pixel-count decompression limits.
- **Runtime hardening:** Strict non-negative `Content-Length` validation, per-connection socket timeouts, proxy-safe `X-Forwarded-For` / `X-Real-IP` parsing, `HttpOnly; SameSite=Lax; Secure` cookies over HTTPS, constant-time token checks, `scrypt` login timing parity, and an automatic Google Safe Browsing watchdog.

---

## 📊 Limits & storage pools

| Resource | Default / Limit | Notes |
|---|---|---|
| **Files & Bundles** | **4 h** TTL · **5 MB** max · **100 MB** pool | Oldest evicted first; free account unlocks `ttl=` up to **14 d** |
| **Workspace Dirs** | **7 d** sliding TTL (max **14 d**) · **50** edits history | Every add/edit/delete slides expiry forward; optional `&write=1` token |
| **Videos** (`video/*`) | **5 MB** / clip · **2 GB** ring buffer | Round-robin eviction (oldest upload first); plays inline with `Range/206` |
| **Audio** (`audio/*`) | **64 MB** / file · **2 GB** ring buffer | Audiobooks (`mp3`, `m4a`/`m4b`, `ogg`, `flac`, `wav`); plays inline with `Range/206` |
| **Pics Galleries** (`/pics`) | **30 MB** / image · **90 d** · **20 GB** pool | ≤ 2048 px kept lossless (metadata stripped); larger → WebP; 507 when full |
| **Retention** | **Indefinite** (never expires, never evicted) | Server-side `THROWAWAY_RETAIN_TOKEN`; `&show=1` for public-write retained dirs |
| **Rate limit** | **100 req/min** per IP | Public comments & spam flags carry separate stricter per-IP limits |

---

## 🧭 Endpoints

<details>
<summary><b>Click to expand the full HTTP endpoint reference</b> (or fetch live JSON from <code>GET /throway/api</code>)</summary>

### Files & Bundles
| Method | Path | Action |
|---|---|---|
| `POST` | `/?name=<file>[&ttl=][&share=][&once=1][&listed=1][&comments=0\|1][&slug=1]` | Upload a single file (raw body, multipart, or `?url=` remote import) |
| `POST` | `/` | Upload a bundle (multipart, 2+ files under one URL) |
| `GET` | `/<id>` · `/<id>/<file>` | Download / view inline (`?download=1`, `?raw=1`, `?thumb=1`, `Range/206`) |
| `PUT` / `PATCH` | `/<id>` | Replace / append / prepend (`?mode=prepend`) text (`If-Match` supported) |
| `POST` | `/<id>?name=<new>` · `?tag=<t>` · `?listed=1\|0` · `?comments=1\|0` · `?render=1` · `?retain=1` | Rename, tag, publish/withdraw, toggle comments, enable HTML rendering, or retain |
| `GET` | `/<id>/history` | Edit history for a single file |
| `DELETE` | `/<id>` | Delete a file, bundle, or dir |

### Workspace Dirs & Element-Bound Comments
| Method | Path | Action |
|---|---|---|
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
|---|---|---|
| `GET` | `/browse[?q=&type=&tag=&sort=]` | Unified public search across files, bundles, dirs & galleries (HTML / JSON) |
| `POST` | `/browse/flag` | Report any link (`url`, or `kind` + `id`; `reason?`); auto-hides at 3 distinct reporters |
| `GET` / `POST` | `/admin` · `/admin/action` | Admin moderation dashboard & API (`delete`, `unlist`, `dismiss`, `clear_comments`) |
| `POST` / `GET` | `/pics?create=1` · `/pics` | Create or browse public event photo galleries |
| `GET` / `POST` | `/pics/g/<gid>` · `/pics/i/<pid>` | View gallery / upload images / toggle `?like=1` / `?comment=1` / `?stars=` / `?sort=likes` |
| `GET` / `POST` | `/pics/g/<gid>/<secret>` | Per-gallery admin (`hide`, `unhide`, `delete`, `up`, `down`) |

### Accounts, Discovery & Utilities
| Method | Path | Action |
|---|---|---|
| `POST` | `/api/auth/register` · `/api/auth/login` | Free email account — unlocks `ttl=` up to 14d (cookie or Bearer token) |
| `POST` | `/render` | Render Markdown to HTML without storing |
| `GET` | `/api` · `/help` · `/help/<topic>` · `/write_for_agents` | Live contract (incl. `safe_browsing` status), modular help & agent primer |

</details>

---

## 🛠️ Self-hosting

### Option A — Docker Compose (fastest)

```bash
git clone https://github.com/devskale/throway.git
cd throway
docker compose up -d
# → http://localhost:8111/
```

### Option B — Local Python (stdlib + Pillow)

```bash
git clone https://github.com/devskale/throway.git
cd throway
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt   # optional: server boots without Pillow too

# Serve at http://127.0.0.1:8111/ (THROWAWAY_PREFIX="" runs at root without nginx)
THROWAWAY_PREFIX="" THROWAWAY_PUBLIC_BASE="http://127.0.0.1:8111" \
  THROWAWAY_ROOT=./data STORE_PORT=8111 .venv/bin/python store.py
```

### Key environment variables

All settings with their current values: `python store.py --config`. Times and sizes take units (`15m`, `14d`, `5mb`).

| Variable | Default | Purpose |
|---|---|---|
| `THROWAWAY_ROOT` | `/srv/storage2/throway` | Storage root directory on disk |
| `STORE_PORT` | `8111` | HTTP listen port |
| `THROWAWAY_PREFIX` | `/throway` | External mount prefix (`""` for root) |
| `THROWAWAY_PUBLIC_BASE` | `https://skale.dev/throway` | Canonical public base URL for links & `/api` |
| `THROWAWAY_RETAIN_TOKEN` | *(unset)* | Comma-separated token(s) enabling indefinite retention & admin fallback |
| `THROWAWAY_ADMIN_TOKEN` | *(unset)* | Dedicated token(s) for `/admin` moderation |
| `THROWAWAY_TTL_HOURS` | `4` | Default lifetime of files and notes, in hours |
| `THROWAWAY_FILE_MAX_TTL` | `4h` | Longest lifetime of a file without an account |
| `THROWAWAY_FILE_ACCOUNT_MAX_TTL` | `14d` | The same with a free account |
| `THROWAWAY_DIR_DEFAULT_AGE` / `_MAX_AGE` | `14d` | Folders: default and longest time after the last change |
| `THROWAWAY_PUBLIC_POOL_BYTES` | `2gb` | Space for public uploads kept with `ttl=forever`, oldest goes first; `0` = off |
| `THROWAWAY_NOTE_ONCE` | `1` | Private notes are gone after one view unless chosen otherwise |
| `THROWAWAY_LOGIN_FAILS_PER_IP` | `10` | Failed logins per address in 15 minutes, then `429` |
| `THROWAWAY_LOGIN_FAILS_PER_ACCOUNT` | `50` | Failed logins per account in 15 minutes, across all addresses |
| `THROWAWAY_PRIVATE_COMMENTS_DEFAULT` | `1` | Default-on comments for private links (`0` to invert) |
| `THROWAWAY_PUBLIC_COMMENTS_DEFAULT` | `0` | Default-off comments for `listed=1` links (`1` to enable) |
| `THROWAWAY_SOCKET_TIMEOUT` | `30` | Per-connection socket timeout in seconds |
| `THROWAWAY_TRUSTED_PROXIES` | *(loopback/RFC 1918)* | Extra trusted proxy IPs allowed to supply `X-Real-IP` / `X-Forwarded-For` |
| `THROWAWAY_TRUSTED_PROXY_HOPS` | `0` *(auto)* | Explicit proxy hop count for rightmost `X-Forwarded-For` extraction |
| `THROWAWAY_PICS_MAX_PIXELS` | `50000000` | Max decoded pixels per image upload (decompression-bomb cap) |

> **Reverse proxy note:** Behind nginx, set `client_max_body_size 68m;` and `proxy_set_header X-Real-IP $remote_addr;` on every proxy hop so 64 MB audio uploads reach the server's JSON limit handler and client IPs stay unspoofable.

### Development & test suite

```bash
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt

# 512 behavior & unit tests (spawns real store.py subprocesses against tmp storage)
.venv/bin/python -m pytest tests/ -q

# Lint, framing/contract validators & release consistency check
ruff check .
.venv/bin/python scripts/validate-matrix.py
.venv/bin/python scripts/validate-gaps.py
.venv/bin/python scripts/validate-live.py
bash scripts/release-check.sh
```

---

## 📚 Documentation & community

- **[`AGENTS.md`](AGENTS.md)** — semantics & self-service guide for AI agents and scripts
- **[`API.md`](API.md)** — complete endpoint, limit, and error reference
- **[`SECURITY.md`](SECURITY.md)** — threat model, built-in protections & vulnerability reporting
- **[`CONTRIBUTING.md`](CONTRIBUTING.md)** — local setup, test gates & contribution guide
- **[`CONTEXT.md`](CONTEXT.md)** — architecture & domain glossary
- **[`RELEASES.md`](RELEASES.md)** — full changelog from `1.0` to current

## 📄 License

[MIT](LICENSE) © 2026 devskale
