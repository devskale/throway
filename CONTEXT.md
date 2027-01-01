# CONTEXT.md — throway domain glossary

Kleine, präzise Sprache des Projekts. Implementierungsfrei: nur Begriffe
und ihre Bedeutung. Erste Fassung mit der dirs-Extraktion (1.49.0); Begriffe
wachsen, wenn Gespräche sie schärfen.

## Objekte

**File** — Eine Einzeldatei unter `/<id>` (Browser: Slug `adjektiv-ort-tier`
wie `swift-river-otter`, Agents: hex-16 — `?slug=1` opt-in, 1.68.0; Legacy-Hex-16
und 1.67.0-Slugs laufen regulär aus). Feste Lifetime (Default 4 h,
`ttl=` bis 14 d), Metadaten in `<id>.meta`. Kleinste Einheit des Pools.

**Bundle** — Mehrere Dateien aus einem Multipart-Upload unter `/<id>/`
(ID-Regel wie File);
feste Lifetime wie ein File. Engine-Objekt: kein Sliding, keine Write-Gates.

**Dir** — Ein Workspace-Verzeichnis unter `/d/<key>` (`key` = opaque Slug-Id
oder Name), adressierbar per Id ODER Name. Was einen Dir ausmacht:
- **sliding lifetime** — jede Aktivität (add/edit/delete) schiebt
  `expires_at` um das `ttl` nach vorn, gedeckelt am absoluten Maximum
  (30 d ab Creation); ein aktiver Dir lebt, ein idle Dir stirbt.
- **create-or-get** — benannte Dirs: zweiter Create-Aufruf liefert das
  existierende Objekt zurück; Flags wirken nur bei der ersten Erzeugung.
- **History** — `<key>.history` protokolliert jede Mutation (add|put|
  append|delete mit Byte-Deltas), begrenzt auf die jüngsten Einträge.
- **Meta-Format** — `<key>.meta` ist das Manifest (type, files, tags,
  lifetime, write_token, retain). Das Format gehört dem dirs-Modul.

**Share** — Eine Ein-Datei-Dir unter selbstgewähltem Namen (`?share=`);
nutzt die komplette Dir-Maschinerie (sliding, create-or-get, write-gates).

**Show-dir** — Ein Dir, der retained (unbefristet) UND öffentlich
beschreibbar ist (`open: true`). Whole-dir-Delete bleibt token-gepflöckt.

**Gallery (pics)** — Ereignis-Galerie unter `/pics` mit eigenem Pool,
eigenen Limits, 90 Tagen pro Bild, Admin per Galerietoken. Eigene Domäne,
kein Dir.

## Lifetime & Schutz

**Retention** — Token-gepflöste Unbefristetheit: tokenauthentifizierte
Uploads/Writes erzeugen oder flippen Objekte auf `retain` („write implies
retention"); retained Objekte sind public-read, token-gated-write, vom
Sweep und Pool-Eviction ausgenommen.

**Renderable** — Manifest-Flag (`renderable`): HTML dieses Objekts darf als
Seite ausgeliefert werden. Identität (Retain-Token oder Account-Session)
setzt es bei Erzeugung und bei jedem Write („identity implies renderable");
servergenerierte Dokumente tragen es immer. Ohne Flag ist HTML ein Download.
Querschnitts-Konzept in `throway/guard.py` (1.71.0).

**Warnseite** — Ist das Gate aus, sehen Browser vor HTML ohne Identität zuerst
eine eigene Seite (`throway/warnpage.py`, 1.82.0); sie öffnet nach 3 Sekunden
Countdown oder per Klick (1.88.0, `views=`/`once=1` nur per Klick). Gemerkt je Objekt
per Cookie, nie per Query-Flag. Dort lebt auch `/report`.

**Write token** — Optionale Dir-Schreibprotektion (`&write=1` bei
Erzeugung, genau einmal gezeigt). Schreibzugriffe brauchen danach
`X-Throway-Write`-Header oder `?write=`, konstantzeitverglichen.

**Pool** — Das Wegwerf-Budget (Default 100 MB, LRU-evicted). Pics hat
einen eigenen Pool (reject-at-full, nie evicted), Medien haben je Kind
einen eigenen **Medien-Ring** (Video, Audio). Die Pools sehen sich
gegenseitig nicht.

**Medien-Ring** — Das Byte-Budget für Medien-Einzeldateien, je Kind
eins (`video/*`, `audio/*`; Default je 2 GB) mit Ring-Puffer-Politik
(Video seit 1.73.0, Audio seit 1.75.0): über Budget fliegt der älteste
Upload zuerst — nach Upload-Reihenfolge, Reads frischen nichts auf.
Retained Medien bleiben. Audio hat zusätzlich eine eigene Datei-Kappe
(64 MB statt 5 MB) — ein Hörbuch-Kapitel ist 15–60 Minuten lang.
Querschnitts-Modul ohne Route (`throway/media.py`); Bundle-Parts und
Dir-Dateien sind keine Ring-Mitglieder.

**Big-Upload-Slot** — Concurrency-Guthaben für Request-Körper über der
ordinary Kappe (Default 2): Bodies werden ganz in den RAM gelesen, ohne
Slot antwortet der Server 429 + Retry-After statt Arbeitsspeicher zu
riskieren (seit 1.75.0, `throway/media.py`).

**Gelistet (listed)** — Manifest-Flag (`listed`): das Objekt steht im
öffentlichen Index — vereint und durchsuchbar in `GET /browse`
(`throway/browse.py`, seit 1.77.0: Einzeldateien, Bundles, Dirs und
Pics-Galerien gleichzeitig, Web-Suche + JSON), sowie nach Namespace
getrennt in `GET /d` (Dirs) und `GET /pics` (Galerien). Alles andere ist
eine geheime URL — der Besitz der URL ist kein Recht, nur ein Geheimnis.
Default unlisted; `?listed=1` bei der Erzeugung oder `POST /<id>?listed=1`
später.

**Optionen nachträglich** (`throway/options.py`, 1.91.0): `listed`, `once`,
`ttl` ändern das Manifest, der Link bleibt. `move` gibt eine neue Adresse unter
`/d/`, der alte Link endet. Nie „dirs“ sperren, während „files“ gehalten wird.

## Architektur-Begriffe

**Namespace** — Ein Route-/Storage-Präfix mit eigener Domäne: `d` (dirs),
`pics` (Galerien). Namespace-Module leben in `throway/` (pics, dirs) und
besitzen ihre Routen-Domäne, ihre HELP-Topics und ihren Storage.

**Querschnitts-Modul** — Ein Modul ohne eigene Route, das ein Konzept
über alle Namenspaces legt (retain: Token-Gates). Dispatcher-nahe
Flip-Routen dürfen in store.py bleiben; die Konzeptlogik lebt im Modul.

**Storage-Mechanik** — Die eine geteilte Mechanik unter allen Namespaces
(`throway/storage.py`, 1.52.0): `atomic_json` (tmp + os.replace — Leser
sehen nie Halbdateien) und `locked(ns)` (pro-Namespace-RLock um
load→mutate→save). Pools, Accounting und Eviction bleiben pro Namespace —
geteilt ist nur die Mechanik. Lock-Reihenfolge bei Schachtelung:
pics → files; Sweeps und Bildverarbeitung bleiben bewusst ungelockt.

**Request-Kit** — Die eine Naht zwischen Handler und den Modulen: das
explizite Objekt (Senden, Request-Kontext, geteilte Helfer, Konfig), das
Module statt des Handlers erhalten. Geboren mit dirs (1.49.0).

**Agent** — Nicht-Browser-Client (curl, Skripte, Bots). Agents bekommen
JSON und Agent-Hinweise; Browser bekommen HTML. `?json=1`/`?html=1`
überschreiben die UA-Heuristik.

**Card** — Die Social-Preview-Repräsentation (`og:`/`twitter:`-Meta)
für Card-Crawler (Twitterbot, facebookexternalhit, Slackbot, Discordbot,
…). Server-gerenderte Seiten (Docs, Dir-Listings, Bundle-Index) tragen
sie für alle; auf rohen HTML-Uploads wird sie nur Crawlern injiziert —
eigene `og:`-Tags des Uploads gewinnen, Browser/Agents bekommen die
Bytes byte-identisch (`Vary: User-Agent` auf der Crawler-Variante).
Lebt in `throway/og.py` (1.54.0).

**Eigene Seite** — HTML, das throway selbst erzeugt, im Gegensatz zum Upload.
`_send` versiegelt es über `throway/pagecsp.py` (1.86.0): Inline-Skripte
beginnen mit `pagecsp.SCRIPT`, nie mit `<script>`, und `onclick=`-Attribute
laufen nicht. Uploads bekommen ihre Header von `throway/guard.py`.

**Theme** — das Aussehen aller eigenen Seiten (`throway/theme.py`, 1.94.0):
Farben, Schrift, Buttons, Listen (`BASE`) und die Kopfzeile (`header()`).
Seiten ergänzen nur ihr Besonderes und definieren keine eigenen Farben.
Regeln für Aussehen, Verhalten und Wortwahl: `docs/UX.md`.
Ausnahme ist die Galerie-Einbettung, sie liegt auf fremden Seiten.

**Login-Bremse** — zählt nur Fehlversuche, je Netz und je Konto. Lebt in
`throway/throttle.py` (1.86.0), getrennt vom allgemeinen Anfragelimit.

**Homepage** — Die Upload-UI unter `/` (nur Browser; Agents bekommen den
Klartext-Help): Files/Text/Link/Gallery-Tabs, Dropzone, Pool- und
Session-Stats, eingebettete Agent-Info. Lebt als reines Präsentations-
Modul (`throway/index.py`, `page(stats)`) über einem flachen Stats-Dict;
Engine-Zustand sammelt der Handler.

**Safe-Browsing-Watchdog** — Querschnitts-Modul ohne Route
(`throway/safebrowse.py`, 1.72.0): prüft im Hintergrund den eigenen Host
gegen Google Safe Browsing und hält das Ergebnis für Agents in
`/api` → `safe_browsing` (`clear` | `listed` | `unknown`); ein
fehlgeschlagener Lookup ist `unknown`, nie `clear`.

**Moderation** — Öffentliches Spam-Flagging & Admin-Takedown
(`throway/moderation.py`, 1.78.0): `POST /browse/flag` meldet lebende
`listed=1`-Objekte aller vier Arten (pseudonymer Reporter-Hash, Auto-Hide
ab Schwelle 3 außer Retained); `/admin` + `POST /admin/action` bieten dem
Operator (Admin-/Retain-Token oder `HttpOnly`-Cookie) Queue-Sicht sowie
`delete`, `unlist`, `dismiss` und `clear_comments`.

**Kommentare (Default-Policy)** — Element-gebundene Kommentare auf Dirs
(`/d/<key>/comments`) und Einzeldateien (`/<id>/comments`, seit 1.79.0):
auf **privaten** Links (`listed: false`) standardmäßig **AN** inkl.
automatischem `comments.js`-Inject auf Dir-HTML und gerendertem Markdown
(Opt-out `?comments=0`, `?raw=1`/Agents byte-identisch); auf
**öffentlichen** Links (`listed: true`) standardmäßig **AUS** (`403`) —
nur auf Erlaubnis (`?comments=1`) und mit strengeren, env-parametrisierbaren
Limits (`THROWAWAY_PUBLIC_COMMENT_*`).
