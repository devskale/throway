# 🤖 AGENTS.md — Guide for Agents & Programs

This file is written for **agents, bots, and scripts** that want to use
throway. It carries the **semantics** (rules that are not obvious from
any single response) plus **pointers** — the full reference lives on the
live server, always current (PRIO 1). No API examples are cached here on
purpose: docs-drift incidents have proven the copy wrong twice.

---

## TL;DR

```
Base URL:  https://skale.dev/throway
Lifetime:  4 hours (files auto-delete); dirs 14d sliding; retained = never
Auth:      none required for the base service. Two opt-in gates: retain
           token for indefinite objects; free email registration
           (POST /api/auth/register) for file lifetimes beyond 4h (up to 14d)
HTML:      renders as a page only with identity (retain token or account
           session, since 1.71.0); anonymous HTML is delivered as a download
Comments:  ON by default on private (unlisted) uploads & dirs — pass
           &comments=0 at upload/create to deliberately turn them off;
           public (listed=1) objects default OFF (&comments=1 to allow)
```

> **CODING_RULES.md lesen vor jeder Code-Änderung** — Release-Checkliste,
> Deploy-Ritual (rsync-Falle), Test-Disziplin (`${PIPESTATUS[0]}`!),
> Security-Invarianten, Edit-Disziplin.

> **CONTEXT.md lesen vor Modul-Arbeit** — Architektur-Begriffe + Modulkarte:
> wo gehört was hin (Namespaces, Request-Kit, storage-Mechanik, Homepage).

> **Bumppush-Pflicht:** Jede Änderung = eigenes Release (Bugfix → Patch,
> Feature → Minor, Breaking → Major; unsicher → fragen): `VERSION` hoch,
> Release-Note in `RELEASES.md`, Commit `x.y.z: …`, push, Deploy-Ritual
> (`store.py` + `throway/` — **kein trailing slash auf throway/**), dann
> `sudo systemctl restart throway-store`.

> **Koordination (Pflicht vor jedem Bumppush):** Claim in
> `.work/issues/active/` anlegen; `release-check.sh` verweigert bei
> fremdem Claim.

1. `POST` a file → get back JSON with `id` and `url`. Share the `url`.
2. `GET` download · `PUT`/`PATCH` edit text · `DELETE` remove.
3. 2+ multipart parts in one POST → a **bundle** under one URL.
4. `POST /?dir=1[&name=]` → a **dir** (workspace: add/edit/delete over
   time); multipart parts on create = initial files, on an existing
   named dir = **add** (retry-safe).

---

## ⭐ PRIO 1 — Self-service: discover, don't assume

The service is designed so an agent needs **nothing pre-loaded**. Never
hardcode the contract — pull it from the live server:

```
curl the HTML pages          # homepage + dir listing + help carry the guide
curl /throway/api            # THE spec: limits + every endpoint (JSON)
curl /throway/help           # topic index
curl /throway/help/<topic>   # overview files bundles dirs markdown view
                             # edit delete limits contract errors retention pics
```

Every JSON response and file download carries
`Link: <…/api>; rel="help"`. Browser pages carry a collapsed **“agent
hint”** block with ready-to-run curl lines.

**Feature discovery from responses:** every upload/listing tells you per
file `editable` (`text/*` + `application/json` → PUT/PATCH work; binaries
→ 400; the dir/bundle container itself is always `editable: false` —
content question, not permission) and `writable` (permission: writes
accepted without a token? `false` = write-/retain-token needed — reads
stay open either way) and `persistence` (`type` single|dir|bundle,
`expires_at`, `extendable_by` none|activity, `max_age`). Trust those
over any doc.

**Errors:** every error JSON has a stable `code` (400 `bad_request`,
401 `write_denied`, 404 `not_found`, 413 `too_large`, 429 `rate_limited`,
507 `pool_full`, …). Only **429/507** mean „later again" (they carry
`Retry-After`); every other code means the request itself is wrong.
Full table: `GET /help/errors`.

---

## Semantics (the non-obvious rules)

- **The store is ephemeral and shared.** Anyone with a URL can read,
  edit or delete that object. Never put secrets in it.
- **Nothing is ignored silently (since 1.99.19):** an unknown option on `POST` is `400`
  with the right name in `hint`; one kind of change per request on a stored object.
- **`Accept` counts (since 1.99.19):** `application/json`, `text/plain` or `text/markdown`
  without a browser's `text/html` gets data, whatever the User-Agent. Short guide: `/llms.txt`.
- **IDs are opaque.** Never parse meaning into an id.
- **Readable IDs are opt-in for agents (since 1.68.0).** Browsers get
  adjective-scene-animal slugs (`swift-river-otter`); agents get hex-16 —
  add `?slug=1` to any create/upload (`?slug=0` forces hex). Hex-16 and
  1.67.0 slugs stay valid until their objects expire. Rationale:
  `docs/adr/0002-merkbare-ids-kuratiert-opt-in.md`.
- **Editing contract (since 1.64.0):** `PUT /d/<key>/<new>` creates a
  missing dir file (201); `PATCH …?mode=prepend` puts text at the top;
  rename with `POST …?rename=` (dirs) / `POST /<id>?name=` (single files);
  single files have a history too (`GET /<id>/history`); `POST /render`
  turns markdown into HTML without storing; unknown flags → 400.
- **No silent overwrites (since 1.62.0):** every file GET/HEAD carries a
  strong `ETag`; send `If-Match: "<etag>"` on PUT/PATCH — a stale tag is
  `412 precondition_failed` with `current_etag` (re-read, merge, retry).
  Without `If-Match` last-write-wins still applies. `If-None-Match` → 304.
  Since 1.81.0: `PUT` + `If-None-Match: *` = create only (`412` if it exists),
  `DELETE` + `If-Match` = delete only the version you read (`412` otherwise).
- **Registered session for scripts (since 1.62.0):** `POST /api/auth/login`
  returns `token`; send it as `X-Throway-Session` or `Authorization: Bearer`
  — unlocks `ttl=` up to 14d without a cookie jar. A session token in the
  Bearer header is never a retain token (`?retain=1` stays 401).
- **`/api` is layered (since 1.62.0):** every endpoint has `ns`
  (`core|pics|account|meta`) + a `help` pointer; `GET /api?ns=pics` filters;
  the default stays the full list.
- **Use `?name=`** on uploads so content type + download filename are
  right (especially images).
- **HTML renders only with identity (since 1.71.0):** anonymous HTML
  (single, bundle, dir file) is delivered as a download; a create or write
  with the retain token or an account session sets `renderable` ("identity
  implies renderable"); `POST /<id>?render=1` / `POST /d/<key>?render=1`
  flips existing objects. Responses carry `renderable`. With the gate off
  (`/api` → `html_render_auth: false`) browsers see a warning page before
  anonymous HTML (since 1.82.0, `warning_page: true` in the response); agents
  always get the bytes. All HTML runs sandboxed, in dirs too (since 1.85.1):
  no `localStorage`, cookies, forms or writes back.
  Details: **`GET /help/rendering`**.
- **Safe Browsing status (since 1.72.0):** `/api` → `safe_browsing.status`
  (`clear` | `listed` | `unknown`). `listed` means links from this host show
  a red browser warning until a Search Console review clears them — read it
  before handing out URLs. Details: **`GET /help/safebrowsing`**.
- **Lifetime:** files/bundles default 4h; anonymous `ttl=` is capped at
  4h (dirs 14d) — a free account (`POST /api/auth/register`, see
  `/help/account`) unlocks up to 14d. Beyond the cap → 403 with `hint`, never
  a silent clamp.
  Dirs: sliding 14d default (every add/edit/delete slides `expires_at`
  forward, capped 14d per slide / max age overall). `views=N`
  (1–100, since 1.99.16) = deleted after N downloads, `once=1` = `views=1`
  (single files only — not with `&share=`, several files or retention).
- **Dirs are create-or-get** (named: 5–32 chars `[a-z0-9-]`, ≥1 letter,
  not reserved). Create flags (`listed=`, `tag=`, `ttl=`, `write=`,
  `show=`) are honored **only on first creation**; re-calling create on
  an existing name returns it — multipart parts are **added** (since
  1.47.0, write gates apply).
- **Optional write protection** (`&write=1`): token shown exactly once;
  writes then need `X-Throway-Write` header or `?write=`; reads stay
  open. Whole-dir **delete** needs the dir's token on write-protected
  dirs, the retain token on retained dirs — on an **open dir it is
  open**: anyone with the URL can wipe it (use `&write=1` to protect).
- **`editable` vs `writable`** (seit 1.58.0): `editable` = Content-Frage
  (Text-Payload → PUT/PATCH möglich; pro Datei; Dir-/Bundle-Container
  sind immer `editable: false` — heißt NICHT read-only). `writable` =
  Berechtigungsfrage (Writes ohne Token möglich? offen/show-dirs/Files:
  `true`; write-/retain-gegate und Bundles: `false`; Reads immer offen).
- **`?json=1` / `?html=1`** force the listing representation on
  `/d/<key>`, `/d`, history, browse — against the UA heuristic (since
  1.47.0).
- **Unlisted by default — nothing is findable unless asked.** An upload is
  a secret URL: no route enumerates it, web or agent. Only objects created
  with `listed=1` enter a public index — `GET /browse` searches **all**
  public files, bundles, dirs and pics galleries at once (since 1.77.0:
  multi-term `?q=`, `?type=`, `?tag=`, relevance ranking; JSON `items` +
  backwards-compatible `files`/`dirs`/`galleries`/`counts`; Google-style
  search page for browsers). `GET /d` stays the dirs-only index (now also
  with `?tag=` and multi-term `?q=`). `POST /<id>?listed=1|0` publishes/
  withdraws a file or bundle; responses carry `listed`. Details:
  **`GET /help/files`**.
- **Public without an end (since 1.99.10):** `ttl=forever` together with `listed=1`
  (files, bundles, dirs); own space, the oldest goes first. Withdrawn from public →
  normal lifetime again.
- **Options can change later (since 1.91.0):** `POST /<id>` or `/d/<key>` with
  `listed=`, `views=` (single files), `ttl=` keeps the link; `move=<name>` gives
  it the link `/d/<name>` and ends the old one. A taken name is `400`, never a
  merge. Details: **`GET /help/files`**.
- **Listing `GET /d`:** filters `?q=`, `?tag=`, `?created_after/before=`,
  `?updated_after/before=`, sort `?sort=created|updated|name&order=`.
- **Spam flagging & admin moderation (since 1.78.0):** anyone can report
  any live object, listed or not, via `POST /browse/flag` (`url=<link>` or
  `kind=file|bundle|dir|gallery` + `id`, `reason?`; missing → 404; form: `GET /report`;
  deduplicated per reporter; auto-hides at `THROWAWAY_SPAM_HIDE_THRESHOLD`,
  default 3, retained exempt). Operators review and take down via
  `GET /admin` and `POST /admin/action` (`action=delete|unlist|dismiss|clear_comments`;
  auth via `THROWAWAY_ADMIN_TOKEN` or `THROWAWAY_RETAIN_TOKEN`). Details:
  **`GET /help/moderation`**.
- **Comments default ON on private links, opt-in & limited on public links (since 1.79.0):**
  private (`listed: false`) dir HTML pages and rendered Markdown pages (dirs
  & single files `/<id>/comments`) have `comments.js` active **by default** —
  if an agent intentionally wants comments **OFF** on a private upload/dir,
  pass **`&comments=0`** on the upload/create call (`POST /?name=…&comments=0`,
  `POST /?dir=1&name=…&comments=0`, `POST /d/<name>?create=1&comments=0`,
  `POST /?share=<name>&comments=0`; or flip later with `POST …?comments=0`;
  `?raw=1` & agents always stay byte-identical). Public (`listed=1`) objects
  have comments OFF (`403`) unless explicitly allowed with `?comments=1`
  (create or `POST …?comments=1`), with stricter env-tunable limits
  (`THROWAWAY_PUBLIC_COMMENT_*`, live in `/api` → `comments`). Rendered
  `.md` pages also carry a top `Edit` action bar (`e` shortcut) + `Save & view`
  in `?edit=1`. Details: **`GET /help/comments`**.

## Retention — indefinite objects (token-gated, seit 1.44.0)

Server-side token (`THROWAWAY_RETAIN_TOKEN`, comma-list for several).
Token-authenticated requests create/flip objects that **never expire**
and are **exempt from pool eviction** — public read, token-gated write
(`Authorization: Bearer <token>` or `?token=`). Details, Beispiele und
Show-Dirs (indefinite + public write, seit 1.45.0):
**`GET /help/retention`**.

Kernregeln: `?retain=1` ohne Token → 401 · Token-Upload und Token-Write
implizieren Retention („write implies retention") · `once=1` +
Retention → 400 · Flip-Routen `POST /<id>?retain=1` /
`POST /d/<key>?retain=1` (idempotent) · reservierte Namespaces
(`d`, `pics`) flippen nicht.

## Pics — event galleries (seit 1.20.0)

Beliebig viele Bildgalerien unter `/pics`: create-or-get, Admin per
per-Galerie-Token (genau einmal gezeigt), eigenes 20-GB-Budget, 90 Tage
pro Bild, eigene Limits (30 MB/Bild). Bilder ≤ 2048px byte-identisch
(Metadaten/GPS lossless entfernt), größere → 2048px WebP q90. Remote-
Import via `?url=`. Pool voll → 507, nie Eviction. Details:
**`GET /help/pics`**.

## Videos — ring buffer (seit 1.73.0)

Kleine Videoclips sind normale Einzeldateien — aber mit **eigenem
Byte-Budget** (Default 2 GB, `/api` → `video_pool_bytes`) statt des
100-MB-Wegwerf-Pools.

- **Round robin:** ist der Ring voll, fliegt der **älteste Upload** zuerst
  (nach Upload-Zeit — Reads/Downloads frischen nichts auf).
- **Retained** Videos werden nie evicted (Retention-Invariante).
- **Scope:** Einzeldateien mit `video/*`-Typ (Raw, Multipart, `?url=`).
  Bundle-Parts und Dir-Dateien bleiben im Wegwerf-Pool.
- Pro Datei weiter 5 MB; Lifetimes unverändert (4 h / 14 d); größer als der
  ganze Ring → `413` vor dem Speichern.
- **Spielt online (seit 1.74.0):** die URL ist `video/mp4` + `inline` — der
  Browser öffnet seinen nativen Player (Play/Seek/Fullscreen);
  `?download=1` ist der Download auf Wunsch. Kein Transcoding, keine
  Thumbnails.
- **Range/206** auf jedem File-Serve (Single, Bundle-Datei, Dir-Datei — ein
  Pfad): eine `bytes=`-Range → `206` + `Content-Range` + `Accept-Ranges`.
  Malformed, mehrere Ranges, fremde Unit, Start jenseits der Datei,
  `If-Range` veraltet → voller `200` (kein `416`); `If-None-Match` → `304`.

Details: **`GET /help/videos`**.

## Audio — Hörbücher (seit 1.75.0)

Ein Hörbuch-Kapitel ist eine `audio/*`-Einzeldatei wie ein Video-Clip —
mit dem Unterschied, der für Vorlesebücher zählt:

- **Eigene Datei-Kappe: 64 MB** (≈ 1 Stunde bei 128 kbps); alles andere
  bleibt 5 MB. Bundle-Parts und Dir-Dateien bleiben bei 5 MB → Kapitel
  **einzeln** hochladen (2+ Dateien in einem Upload = Bundle, 413 mit Hint).
- **Eigener Ring** (Default 2 GB, `/api` → `audio_pool_bytes`), Round robin
  wie Videos; die beiden Ringe evicten sich gegenseitig nie.
- Formate: mp3, m4a/**m4b** (`audio/mp4`), aac, ogg/opus, flac, wav. Der
  Browser-Label `application/octet-stream` wird für Medien aus dem
  Dateinamen korrigiert.
- Spielt online im nativen Audioplayer (Range/206 — Seeken in einer
  Stunde ist sofort), `?download=1` lädt herunter.
- **429 `rate_limited`** beim Upload = „Big-Upload-Slots belegt“ (Körper
  über 5 MB liegen ganz im RAM, 2 gleichzeitig) — wiederholen, nie „zu
  groß“. Multipart-Körper über der größten Kappe werden vor dem Lesen
  abgewiesen (413, genau einmal).

Details: **`GET /help/audio`**.

## Error codes

Siehe **`GET /help/errors`** (Code-Tabelle + Retry-Strategie, seit
1.47.0). Kurz: nur 429 (`rate_limited`, `Retry-After`) und 507
(`pool_full`) sind „später nochmal" — alles andere heißt Request falsch
(`412 precondition_failed` = If-Match-Konflikt: neu lesen, mergen, nicht
blind wiederholen).

---

## Self-check before acting

1. `GET /api` — limits + endpoints, jetzt und hier.
2. `GET /help/<topic>` — das Detail, das du gerade brauchst.
3. Response lesen: `editable` (Content) + `writable` (Berechtigung) +
   `persistence` entscheiden, nicht raten.
4. Fehler: `code` lesen — nur 429/507 sind ein „später".
