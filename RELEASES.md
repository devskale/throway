# throway — Releases

**Current version:** `1.99.23`

**Disposable File Sharing, Temp URLs & Agent API.** Upload a file — or a bundle of files (e.g. a
website) — and get a short-lived URL. No auth. Nothing permanent.

---

## 1.99.23 — 2027-01-02 — Bessere Google-Auffindbarkeit (`skale.dev` im Titel, Roh-Endpunkte `noindex`)

- **Geändert:** `<title>` und `<meta name=description>` der Startseite nennen jetzt `skale.dev` (`throway (skale.dev) — Disposable File Sharing, Temp URLs & Agent API`), damit Suchanfragen nach „skale throway“ direkt die App treffen.
- **Geändert:** `/api` (JSON) und `/write_for_agents` (Plaintext) liefern jetzt `X-Robots-Tag: noindex, nofollow` und `/write_for_agents` steht nicht mehr in `/sitemap.xml` — sie bleiben für Agenten und `curl` unverändert abrufbar, verdrängen aber nicht mehr die HTML-Startseite in Google.

## 1.99.22 — 2027-01-01 — Galerien löschen

- **Ganze Galerie löschen:** über den Admin-Link, im Browser mit Rückfrage, für Skripte mit `DELETE /pics/g/<gid>/<token>`. Fotos, Kommentare und Likes gehen mit.
- **Uploads während des Löschens** lassen keine Fotos zurück, auch nicht in einer neuen Galerie mit demselben Namen.
- **Klare Fehler für Skripte:** Eine Admin-Aktion auf ein Foto oder einen Kommentar, den es nicht gibt, ist jetzt `404` statt ein stiller Erfolg.

## 1.99.21 — 2027-01-01 — `/api` ist kürzer

- **Ein Endpunkt pro Zeile:** `curl …/api | grep '"upload"'` liefert genau einen Eintrag.
- **Kürzere Hinweise:** Was ausführlich in `/help/<topic>` steht, wird in `/api` nur noch knapp genannt. Alle Endpunkte und Felder sind geblieben.

## 1.99.20 — 2027-01-01 — Hilfe in einfachen Sätzen

- **Neu:** jedes Hilfethema beginnt mit wenigen einfachen Sätzen für Menschen. Der technische Teil
  steht zugeklappt darunter.
- **Unverändert:** Agenten und Skripte bekommen unter derselben Adresse genau den bisherigen Text.
- **Geändert:** die Themenliste am Seitenende zeigt Titel statt interner Namen.

## 1.99.19 — 2027-01-01 — Für Agenten: nichts wird mehr still ignoriert

Ein Agent ohne Vorwissen hat elf typische Aufgaben nur über die Adresse gelöst. Seine Funde:

- **Geändert:** unbekannte Optionen beim Hochladen und Ändern sind `400` statt still ignoriert.
  Bei geratenen Namen wie `expires=` oder `public=1` nennt die Meldung den richtigen.
- **Geändert:** mehrere verschiedene Änderungen in einem Aufruf (`name=` mit `ttl=`) sind `400`.
  Bisher fiel eine davon still weg.
- **Geändert:** `write=1` auf einen bestehenden Ordner ohne Schutz ist `400` statt wirkungslos.
- **Neu:** wer per `Accept` JSON, Text oder Markdown verlangt, bekommt es auch mit
  Browser-Kennung. Web-Abruf-Werkzeuge erhielten bisher die ganze HTML-Seite.
- **Neu:** `/llms.txt` mit der Kurzanleitung. Die Kurzanleitung nennt auch private Notizen,
  öffentliche Suche, Kommentare und nachträgliche Optionen.
- **Behoben:** Kommentare an Bundles ließen sich nicht abrufen (`404`).
- **Behoben:** `/d/<key>/<datei>/irgendwas` lieferte die Datei, jetzt `404` mit Erklärung.
- **Behoben:** `curl -d` ohne Namen speichert Text als Text. Dateien mit begrenzten Aufrufen
  tragen einen `ETag`. `X-Expires` ist auch bei Ordnern die Restzeit in Sekunden.
- **Behoben:** widersprüchliche Texte zu Laufzeit von Bundles, Schreib-Token und HTML-Seiten.

## 1.99.18 — 2027-01-01 — UX-Styleguide, Ausreißer angeglichen

- **Neu:** `docs/UX.md` beschreibt Aussehen, Verhalten und Wortwahl der Seiten. Ein Test prüft
  Schriftgrößen, Farben und Seitentitel dagegen.
- **Geändert:** eine Schriftleiter statt vieler fast gleicher Größen.
- **Geändert:** Seitentitel heißen überall `Name — throway`. In der Oberfläche steht `folder`
  statt `dir` und `Public` statt `List publicly`. Die Hilfe hat kurze Titel.
- **Geändert:** Ordner und Dateien haben in allen Listen dieselben Symbole. Der Knopf
  `Create gallery` ist so groß wie die anderen.
- **Behoben:** am Handy brach in `Public uploads` ein einzelner Trennpunkt um, Treffer waren rot
  statt blau markiert, und ein Hinweis nannte eine Option, die es nicht mehr gibt.

## 1.99.17 — 2027-01-01 — Kommentieren stört nicht mehr beim Lesen und Bearbeiten

- **Geändert:** ein normaler Klick setzt keinen Kommentar mehr. Klicken, Text markieren und
  kopieren gehen auf kommentierbaren Seiten wieder wie gewohnt.
- **Neu:** mit gedrückter Cmd-Taste (Mac) oder Strg-Taste wird der Zeiger zum `+`: Klick setzt
  einen Kommentar, Ziehen markiert einen Bereich.
- **Neu:** Knopf `+` neben `Comments`, auch am Handy. Ist Text markiert, kommentiert er ihn.
- **Neu:** ein Klick neben ein leeres Kommentarfeld schließt es.
- **Behoben:** in der Liste stand die Nummer der Nadel im Text der kommentierten Stelle.
- **Geändert:** Nadeln und Zeiger sind überall blau statt grün.

## 1.99.16 — 2027-01-01 — Anzahl der Aufrufe wählbar

- **Neu:** ein Link kann nach 1 bis 100 Aufrufen enden: Feld `Views` auf der Startseite
  statt des Häkchens `1× view`, auch nachträglich in den Optionen; leer heißt ohne Grenze.
  Private Notizen stehen wie bisher auf 1. API: `views=N`, `once=1` bleibt als Kurzform.
  Antworten nennen `views_left`. Höchstwert: `THROWAWAY_VIEWS_MAX`.
- **Neu:** Häkchen `Comments` bei Dateien und offenen Notizen, auch nachträglich. Die Vorgabe
  bleibt: an bei privaten Links, aus bei öffentlichen.
- **Geändert:** das Feld `Link name` heißt `Custom link`, mit Beispiel.
- **Behoben:** `once=1` mit mehreren Dateien in einem Upload oder mit `dir=1` wurde still
  ignoriert, jetzt kommt eine Meldung.

## 1.99.15 — 2027-01-01 — Der blaue Punkt ist zurück, neue Startseite

- **Geändert:** der blaue Punkt ist wieder das Erkennungszeichen: groß im Logo auf allen
  Seiten und als Ziel im Ablagefeld, auch im Symbol und im Vorschaubild.
- **Geändert:** Optionen, Ablagefeld und Hinweise stehen auf der Startseite in einem
  gemeinsamen Rahmen, in allen vier Reitern gleich. Das Feld ist größer.
- **Geändert:** die Suche steht neben „Public uploads“ und startet mit Enter, der Knopf
  entfällt. Die Fragen stehen am Rechner in zwei Spalten.

## 1.99.14 — 2027-01-01 — Slogan direkt unter dem Logo

- **Geändert:** der Slogan steht auf der Startseite direkt unter dem Logo.

## 1.99.13 — 2027-01-01 — Nur noch der Slogan

- **Geändert:** die Startseite hat oben keine große Überschrift mehr, nur den Slogan in
  einer kleinen Zeile. Das Ablagefeld rückt nach oben.

## 1.99.12 — 2027-01-01 — Ein Slogan überall

- **Geändert:** throway beschreibt sich überall gleich: „Disposable File Sharing, Temp URLs & Agent API“. Das gilt für Startseite,
  Hilfe, Text für Agents, Mails, README und API-Doku. Der Satz steht einmal in `theme.SLOGAN`.
- **Neu:** eigenes Vorschaubild für geteilte Links (`/assets/og.png`) mit dem Slogan im
  Aussehen der Seite, statt des alten Bildes auf skale.dev.

## 1.99.11 — 2027-01-01 — Optionen vor dem Hochladen

- **Geändert:** die Optionen stehen auf der Startseite über dem Ablagefeld, in allen
  Reitern an derselben Stelle. Dateien werden sofort hochgeladen, darunter kamen sie zu spät.
- **Geändert:** der Knopf für den fertigen Link trägt das Wort `Copy`.
- **Geändert:** unter dem Ablagefeld steht, dass jeder mit dem Link eine Datei auch
  ändern und löschen kann. Der Beispieltext für Links ist kürzer.
- **Geändert:** der Slogan aus dem Seitentitel steht auch unter der Überschrift:
  „Disposable file sharing, temp URLs & agent API“.

## 1.99.10 — 2027-01-01 — Öffentliche Uploads ohne Ablauf

- **Neu:** öffentliche Uploads können ohne Ablauf bleiben: `ttl=forever` mit `listed=1`,
  auf der Startseite `forever` im Feld `Keep`, sobald `Public` gewählt ist. Sie teilen
  sich einen eigenen Speicher (`THROWAWAY_PUBLIC_POOL_BYTES`, 2 GB, `0` = aus); ist er
  voll, geht der älteste zuerst. Nicht mehr öffentlich heißt wieder normale Zeit.
- **Behoben:** `ttl=` galt nicht beim Hochladen mehrerer Dateien, und `listed=1` ging
  zusammen mit einem Linknamen verloren.
- **Behoben:** `Public` zusammen mit `Link name` war auf der Startseite ein Fehler.
- **Geändert:** Fehlermeldungen sagen in normalen Worten, was geht, statt Parameter zu
  nennen. Eine Linkliste heißt im Ergebnis „List of 2 links“, `1× view` verschwindet
  bei Ordnern, Ordner zeigen das Ende ohne Jahr und Sekunden.

## 1.99.9 — 2027-01-01 — Ordner leben 14 Tage, alles einstellbar

- **Geändert:** Ordner leben 14 Tage ab der letzten Änderung statt 7, auch ohne
  Konto; mehr geht nicht. Bestehende Ordner behalten ihre Zeit.
- **Behoben:** wer einen Linknamen einträgt, sieht im Feld `Keep` die Zeit, die für
  Ordner gilt.
- **Neu:** `throway/config.py` sammelt alle Zeiten und Grenzen. Jede lässt sich per
  Umgebungsvariable ändern, auch mit Einheit (`14d`, `5mb`); Texte und Hilfe nennen
  immer den eingestellten Wert. `python store.py --config` zeigt alles.
- **Neu:** getrennte Grenzen für Dateien ohne Konto (`THROWAWAY_FILE_MAX_TTL`) und
  mit Konto (`THROWAWAY_FILE_ACCOUNT_MAX_TTL`).

## 1.99.8 — 2027-01-01 — Kleinere Optionen, freie Ablaufzeit

- **Geändert:** eine kleine Optionszeile für alle Tabs, mit gleichen Namen und
  gleicher Reihenfolge; Links haben damit auch Ablaufzeit, `1× view` und `Public`. Die Eingabefelder sind
  niedriger.
- **Neu:** die Ablaufzeit ist frei eintippbar (`15m`, `4h`, `3d`) und nach dem
  Hochladen änderbar, auch bei privaten Notizen.
- **Behoben:** `ttl=` und `once=1` wurden bei `?url=` ignoriert; Ordner lebten immer
  mindestens 4 Stunden. Beide halten jetzt die gewählte Zeit ein, ab 1 Minute.
- **Geändert:** eine private Notiz ist ohne weitere Angaben nach einmal Ansehen oder
  4 Stunden weg, je nachdem, was zuerst kommt.
- **Neu:** die Startseite lässt sich per Adresse voreinstellen:
  `?tab=note&ttl=15m&once=1&edit=1&public=1&folder=1&name=…`.

## 1.99.7 — 2027-01-01 — Private Notizen, Symbole statt Wörter

- **Neu:** Notizen von der Startseite sind privat. Der Browser verschlüsselt sie,
  der Schlüssel steht nur hinter dem `#` im Link; der Server kann sie nicht lesen.
  Ablauf ab 10 Minuten, auf Wunsch `Delete after reading`. Mit `Anyone can edit`
  entsteht eine offene Notiz wie bisher.
- **Neu:** `?secret=1` für Skripte, siehe `/help/secret`.
- **Neu:** `ttl=` nimmt Minuten (`10m`). Dateien können kürzer als 4 Stunden leben;
  `ttl=1h` wurde bisher still auf 4 Stunden verlängert.
- **Geändert:** Abgelaufenes wird auch ohne Besucher jede Minute gelöscht.
- **Geändert:** Bearbeiten, Verlauf, Link kopieren, Herunterladen, Löschen und
  die übrigen Nebenaktionen sind Symbole (Lucide, im Quelltext eingebettet). Der
  Name steht im Hinweis beim Zeigen und für Vorleseprogramme.
- **Geändert:** nach dem Kopieren wird das Symbol kurz zu einem Haken.
- **Neu:** links in der Leiste führt ein Pfeil zurück zum Ordner oder zur Startseite.
- **Geändert:** Texte auf Startseite, Galerien und Fehlerseiten gekürzt, Doppeltes entfernt.
- **Geändert:** der Editor hat eine Zeile: zurück, Name, Formate, Vorschau, `Save`.
  `Save` führt zur fertigen Seite, Strg/⌘+S speichert und bleibt. Entfallen sind
  `Append`, `View`, `History`, Vollbild und Schriftgröße; anhängen geht weiter
  per `PATCH`.

## 1.99.6 — 2027-01-01 — Eine Seite für alle Uploads, kompaktes Ergebnis

- **Neu:** Bilder, Videos und Audio öffnen sich im Browser als Seite mit
  derselben Leiste wie Texte (`Download`, `Copy link`) und mit Kommentaren, auch
  an einer Stelle im Bild. Eingebettete Bilder, Skripte und `?raw=1` bekommen
  weiter die Datei.
- **Neu:** HTML-Seiten haben oben dieselbe Leiste mit `Edit`, `History`, `Raw` und
  `Copy link`, in Ordnern auch `Files`. Einzelne HTML-Dateien lassen sich jetzt
  kommentieren. Die Leiste ist vom Stil der Seite getrennt und wird nicht gedruckt.
- **Behoben:** `Raw` und `Copy text` auf Markdown-Seiten führten ins Leere.
- **Behoben:** in fremde Seiten eingebettete Textdateien wurden seit 1.99.5
  blockiert.
- **Geändert:** nach dem Hochladen stehen Link, `Copy link` und `Open` in einer
  Zeile, darunter in einer zweiten Name, Ablauf, `Edit`, `Options`, `QR code` und
  `Delete`. Optionen und QR-Code klappen erst auf Klick auf.
- **Geändert:** kürzerer Hinweis unter dem Tab `Note`.

## 1.99.5 — 2027-01-01 — Notizen und Linklisten zum Bearbeiten

- **Geändert:** der Tab `Text` heißt `Note`. Eine Notiz ohne Dateinamen ist jetzt
  eine Seite mit `Edit`, Überschriften und Listen statt nacktem Text.
- **Neu:** auch andere Texte (`.txt`, `.json`, Code) öffnen sich im Browser als
  Seite mit `Edit`, `History`, `Raw`, `Copy text` und `Copy link`, Zeichen für
  Zeichen unverändert. Skripte, Agenten und `?raw=1` bekommen weiter die Datei.
- **Geändert:** `View` und `Back` im Editor zeigen Text an, statt ihn
  herunterzuladen.
- **Neu:** Linklisten lassen sich direkt auf der Seite pflegen: hinzufügen,
  bearbeiten, mit × entfernen und zurückholen, bis zu 250 Links. Gleichzeitige
  Änderungen gehen nicht verloren. Die Datei bleibt normales Markdown.
- **Geändert:** ein einzelner Link zeigt nach dem Erstellen sein Ziel statt des
  Dateinamens, ohne `Edit` auf den HTML-Code. Seine Seite ist ruhiger und hat
  einen dunklen Modus.
- **Behoben:** lange Adressen liefen auf dem Handy aus Markdown-Seiten heraus.

## 1.99.4 — 2027-01-01 — Fragen und Antworten auf der Startseite

- **Neu:** unter den öffentlichen Uploads stehen fünf kurze Fragen und
  Antworten. Bisher standen Antworten nur in den Seitendaten für Suchmaschinen.
- **Neu:** die `sitemap.xml` nennt für die Startseite das Datum des Releases.

## 1.99.3 — 2027-01-01 — Ruhigere Typografie und feinere Linien auf allen Seiten

- **Geändert:** die Überschrift `Dump it. Link it. Forget it.` auf der Startseite
  ist deutlich ruhiger und proportional (`clamp(1.65rem, 3.8vw, 2.2rem)` statt
  `4.3rem`), mit saubererem Kerning und kompakteren Abständen.
- **Geändert:** einheitlich verfeinerte Typografie auf allen Seiten
  (`throway/theme.py`, Markdown, `/browse`, `/pics`, `/help`): Antialiasing,
  ruhigere Überschriften-Gewichte (`650` statt `750`), feine Rahmen (`--line`)
  für Dropzones, sekundäre Buttons (`Copy link`, `Search`, `Open`) und
  Code-Blöcke, dezente Trennlinie vor Login/Register sowie geerdete
  Markdown-Aktionsleiste.
- **Beweise:** `tests/test_theme.py::test_refined_typography_and_calm_borders`,
  `pytest` 711/711, `ruff` 0, `validate-matrix` 30/30, `validate-gaps` 37/37,
  `validate-live` 54/54, lokale Screenshots (Hell/Dunkel, Startseite,
  `/browse`, `/help/files`, `/pics`, Markdown).

## 1.99.2 — 2027-01-01 — Link-Tab, Copy link, Vorschaubilder, weniger Mails

- **Neu:** der Tab `Link` nimmt eine oder mehrere Adressen, eine pro Zeile, auch
  mit Titel (`Titel | Adresse`).
- **Neu:** `Keep the link` macht aus einer Adresse einen kurzen Link und aus
  mehreren eine Seite mit allen Links, die man danach bearbeiten kann.
- **Neu:** `Save a copy` speichert den Inhalt, mehrere zusammen in einem Ordner.
  Weitere Links auf den Seiten werden nicht verfolgt.
- **Neu:** `POST /d/<key>?url=<url>` holt eine Adresse in einen Ordner.
- **Geändert:** der Tab behält jetzt den Link, statt immer eine Kopie zu holen.
- **Geändert:** nach dem Registrieren oder Zurücksetzen verschwindet das
  Formular. Stattdessen steht da, an welche Adresse die Mail ging und was zu
  tun ist, mit der Möglichkeit, sie noch einmal zu senden.
- **Neu:** wer den Link in der Mail geöffnet hat und zur Startseite zurückkehrt,
  ist dort gleich angemeldet.
- **Geändert:** weniger Mails. Nach der Bestätigung kommt keine Willkommensmail
  mehr, und wer sich mit einer vorhandenen Adresse registriert, löst keine aus.
- **Behoben:** wenn eine Konto-Mail nicht gesendet werden konnte, stand das
  nirgends. Jetzt steht es im Log, ohne Adresse.
- **Behoben:** in der Großansicht einer Galerie taten die Pfeiltasten links und
  rechts nichts, solange man nicht vorher einen Knopf angeklickt hatte.
- **Geändert:** der Knopf `Share` heißt überall `Copy link`, denn er kopiert den
  Link. Bei der Auswahl mit Sternen heißt er `Copy link to set`.
- **Neu:** in der Großansicht einer Galerie kann man das Bild herunterladen.
- **Neu:** die öffentlichen Uploads haben auf der Startseite ein kleines Bild:
  das Foto selbst, bei Galerien und Ordnern das erste Bild, sonst ein Symbol
  für die Art. Die Suche zeigt jetzt auch Ordner und andere Dateien so.

## 1.99.1 — 2027-01-01 — Herz und Stern ohne Kreis

- **Geändert:** Herz und Stern auf den Galeriebildern sind nur noch kleine
  Symbole ohne Kreis. Mit der Maus erscheinen sie erst auf dem Bild, auf das
  man zeigt. Gewählte und Like-Zahlen bleiben sichtbar, auf Touch-Geräten
  immer. Großansicht und Kommentare ebenso.
- **Behoben:** ein Klick auf den Stern öffnete zusätzlich die Großansicht.

## 1.99.0 — 2027-01-01 — Gute Link-Vorschauen

- **Neu:** X, Facebook und LinkedIn zeigen auch für einzelne Dateien eine
  Karte, Bilder mit sich selbst als Vorschau. `?raw=1` bleibt die Datei.
- **Neu:** Ordner zeigen ihr erstes Bild, ihren Namen und die Dateien.
- **Behoben:** ein Einmal-Link war schon verbraucht, sobald ihn jemand in einem
  Chat oder auf X gepostet hat. Der Abruf für die Vorschau zählt nicht mehr.
- **Behoben:** Markdown-Seiten hatten auf X keine Karte.
- **Geändert:** die eigene `robots.txt` lässt die Vorschau-Abrufe zu.

## 1.98.0 — 2027-01-01 — Share überall

- **Neu:** überall steht derselbe Knopf `Share`, er kopiert den Link: nach dem
  Hochladen, in Ordnern und für jede Datei darin, auf Markdown-Seiten, in
  Galerien, in `/browse` und `/d`.
- **Neu:** einzelne Galeriebilder haben einen eigenen Link,
  `/pics/g/<gid>?pic=<pid>`. `Share` in der Großansicht kopiert ihn.
- **Neu:** Galerien und einzelne Bilder zeigen in Link-Vorschauen das Bild.
- **Geändert:** `Share` ersetzt `Copy` und `Copy link`. Auf Markdown-Seiten heißt
  das Kopieren des Inhalts jetzt `Copy text`.

## 1.97.0 — 2027-01-01 — Passwort vergessen

- **Neu:** im Anmeldefenster gibt es `Forgot passphrase?`. Der Link aus der
  Mail öffnet ein Formular für das neue Passwort und meldet danach an. Vorher
  stand dort nur ein Hinweis für Skripte.
- **Geändert:** bei falscher Anmeldung steht da, woran es liegen kann: falsche
  Angaben oder noch kein Konto.
- **Geändert:** die Seiten hinter den Konto-Mails sehen aus wie der Rest.

## 1.96.0 — 2027-01-01 — Teilen und Öffnen, gleich große Flächen

- **Neu:** unter jedem neuen Link stehen zwei kleine Buttons, `Share` und
  `Open`, auch bei Galerien. Ohne Teilen-Funktion im Browser kopiert `Share`
  den Link.
- **Geändert:** die Flächen für Dateien, Text und Fotos sind gleich groß und
  stehen an derselben Stelle.
- **Geändert:** die Startseite sagt, dass Bilder, Video und Audio direkt im
  Browser aufgehen.

## 1.95.0 — 2027-01-01 — Überall Englisch

- **Geändert:** die Galerieseiten (Übersicht, Galerie, Einbettung, Verwaltung)
  sind Englisch wie der Rest, samt Statusmeldungen und Screenreader-Texten.
- **Geändert:** Kommentare ohne Namen heißen `Guest` statt `Gast`, auch in der
  API. Schon gespeicherte behalten ihren Namen.

## 1.94.1 — 2027-01-01 — Der Punkt ist wieder blau

- **Geändert:** der Akzent ist Blau statt Orange: Punkt im Logo und im Icon,
  Fortschritt, Markierungen und Kommentar-Nummern, hell und dunkel.

## 1.94.0 — 2027-01-01 — Neues Aussehen

- **Neu:** alle eigenen Seiten haben dasselbe Aussehen und dieselbe Kopfzeile
  mit Logo, `Public` und `Help`: Schwarz auf Weiß, Orange nur als Akzent,
  Linien statt Kästen, ein gefüllter Hauptbutton pro Seite. Dunkelmodus und
  Handybreite sind mitgezogen.
- **Neu:** Farben, Schrift und Buttons kommen aus `throway/theme.py`. Vorher
  hatte fast jede Seite ihre eigenen Werte.
- **Geändert:** im Ordner lädt `Add files` die gewählten Dateien sofort hoch,
  wie auf der Startseite. Ohne JavaScript bleibt der Upload-Knopf.
- **Geändert:** nach dem Hochladen stehen Link und Kopieren vorn, Größe und
  Ablauf in einer Zeile darunter.
- **Geändert:** Themen, Werkzeuge und Tags sind Text statt Pillen. Das Melden
  aus der Startseitenliste entfällt, in `/browse` und `/report` bleibt es.
- API und JSON sind unverändert.

## 1.93.0 — 2027-01-01 — Neustart mit leerem Speicher

- **Neu:** `python3 -m throway.clean <Speicherordner>` zeigt, was ein
  bewusstes Leeren löschen würde. Mit `--empty` fragt der Befehl nach, hält den
  Dienst an, löscht die Wegwerf-Uploads und startet ihn wieder.
- **Bleibt erhalten:** dauerhafte Objekte, alle Galerien, Konten und alles ohne
  lesbares Manifest. Ein normaler Neustart behält weiterhin alles.
- **Beweise:** `tests/test_clean.py`; `pytest` 694/694, `ruff` 0,
  `validate-matrix` 30/30, `validate-gaps` 37/37.

## 1.92.0 — 2027-01-01 — Öffentliche Listen ohne Pillen

- **Neu:** `/browse` und `/d` sind schlichte Listen. Typ und Sortierung sind je
  ein Auswahlmenü; Art, Tags und „Report“ stehen als Text in einer Zeile.
- Zeiten sind lesbar („expires in 7 days“), die genaue Zeit steht im Tooltip.
- Nach Name sortierte Seiten beginnen bei A, nach Ablauf sortierte mit dem, was
  zuerst endet. `order=` und alle JSON-Antworten verhalten sich wie bisher.
- Startseite: eckige Buttons und Suchleiste, keine Abzeichen in der Liste.
- **Beweise:** `tests/test_public_search.py`; in Chrome hell, dunkel und in
  Handybreite geprüft; `pytest` 691/691, `ruff` 0, `validate-matrix` 30/30,
  `validate-gaps` 37/37.

## 1.91.0 — 2027-01-01 — Optionen nach dem Upload ändern

- **Neu:** Unter dem fertigen Link stehen jetzt die Optionen. „Öffentlich“,
  „nach dem nächsten Download löschen“ und die Laufzeit ändern sich sofort, der
  Link bleibt gleich.
- **Neu:** Linkname und Ordner gehen ebenfalls nachträglich. Dabei entsteht ein
  neuer Link, der alte funktioniert nicht mehr. Ein vergebener Name wird
  abgelehnt, damit nichts in einem fremden Ordner landet.
- **API:** `POST /<id>` und `POST /d/<key>` mit `listed=`, `once=`, `ttl=`,
  `move=`. Schreibschutz, Retention und Laufzeitgrenzen gelten wie bisher.
- Objekte mit Kommentaren behalten ihren Link, nur Ordner lassen sich dann
  umbenennen.
- **Beweise:** `tests/test_options.py`; Ablauf in Chrome geprüft; `pytest`
  689/689, `ruff` 0, `validate-matrix` 30/30, `validate-gaps` 37/37.

## 1.90.0 — 2027-01-01 — Ablegen ist Hochladen

- **Neu:** Im Tab „Files“ gibt es keinen Upload-Button mehr. Auswählen, Ablegen
  oder Einfügen lädt sofort hoch; alles aus einem Schwung ergibt einen Link.
- **Optionen** wirken auf den nächsten Upload, der Hinweis steht jetzt dabei.
- **Neu:** Nach einem Fehler gibt es „Try again“ mit den aktuellen Optionen;
  vorher half nur, die Dateien neu auszuwählen.
- Ist eine Datei zu groß, wird nichts hochgeladen, bis sie entfernt ist.
- Die Fläche ist per Tastatur bedienbar (Enter, Leertaste).
- **Beweise:** `tests/test_index.py`; Ablauf in Chrome geprüft; `tests/test_restart.py`
  hält fest, dass ein Neustart nur Abgelaufenes entfernt; `pytest` 681/681,
  `ruff` 0, `validate-matrix` 30/30, `validate-gaps` 37/37.

## 1.89.0 — 2027-01-01 — Seite wird schon während des Countdowns scharf

- **Neu:** Hinter der Warnseite liegt die Seite von Anfang an unscharf und wird
  mit ablaufender Zeit scharf; der Hinweis steht als Karte davor.
- **Sicher:** Die Vorschau läuft in einem Rahmen ohne Skripte und nimmt keine
  Klicks an. `?preview=1` antwortet nur einem Rahmen der eigenen Warnseite; als
  Link erscheint weiter die Warnung. Aufrufe der Vorschau zählen nicht mit.
- **Entfällt:** Der eingefügte `<style>` aus 1.88.0. Ausgeliefert wird wieder
  immer die gespeicherte Seite.
- **Ohne Vorschau:** `once=1`-Links und sehr alte Browser.
- **Beweise:** `tests/test_warnpage.py`; Ablauf in Chrome geprüft; `pytest` 679/679,
  `ruff` 0, `validate-matrix` 30/30, `validate-gaps` 37/37.

## 1.88.0 — 2027-01-01 — Warnseite schließt sich selbst, Seite blendet ein

- **Neu:** Die Warnseite vor anonymem HTML öffnet die Seite nach 3 Sekunden von
  selbst. Ein Balken und eine Zahl zeigen die Restzeit; „Stop“ hält an, in einem
  Hintergrund-Tab steht die Uhr.
- **Neu:** Der Hinweis verschwimmt, die Seite wird von unscharf zu scharf. Dafür
  bekommen Aufrufe in den ersten 10 Sekunden einen `<style>`-Block, ohne ETag und
  `no-store`; danach kommen wieder die Originalbytes.
  Wer im System weniger Bewegung eingestellt hat, sieht keinen Effekt.
- **Ausnahme:** `once=1`-Links warten auf den Klick, denn Öffnen löscht sie.
- **Beweise:** `tests/test_warnpage.py`; Ablauf in Chrome geprüft; `pytest` 677/677,
  `ruff` 0, `validate-matrix` 30/30, `validate-gaps` 37/37.

## 1.87.12 — 2027-01-01 — Neuer Text auf der Startseite

- **Text:** „Dump it. Link it. Forget it. Dead in 4 hours. No account, no
  regrets.“ ersetzt den bisherigen Satz über dem Upload. Titel und Beschreibung
  für Suchmaschinen und Link-Vorschau bleiben.
- **Beweise:** `tests/test_index.py`; `pytest` 675/675, `ruff` 0,
  `validate-matrix` 30/30, `validate-gaps` 37/37.

## 1.87.11 — 2027-01-01 — Per PUT angelegte Textdateien bleiben editierbar

- **Bugfix:** `curl -X PUT --data-binary` und `curl -T` legten eine Dir-Datei mit
  `201` an, jedes weitere `PUT`/`PATCH` scheiterte mit `400 only text files can
  be edited`. Gespeichert wurde der Standard-Typ des Clients.
- **Fix:** `_new_file_type()` (`throway/dirs.py`): Sagt der gesendete Typ nichts
  aus, zählt der Dateiname, dann der Inhalt. Bewusst gesetzte Typen bleiben.
  Schon angelegte Dateien behalten ihren Typ; löschen und neu anlegen hilft.
- **Beweise:** Regressionstests (`tests/test_edit_contract.py`), ohne den Fix rot;
  `pytest` 674/674, `ruff` 0, `validate-matrix` 30/30, `validate-gaps` 37/37.

## 1.87.10 — 2027-01-01 — Galerien mit reiner Ziffern-ID sind erreichbar

- **Bugfix:** Etwa jede 1845. Galerie ohne Namen (Agents, Hex-ID) bekam eine ID
  nur aus Ziffern. `_valid_gid()` verlangte einen Buchstaben, die Galerie war
  nach dem Anlegen sofort `404`. Aufgefallen als seltener Testfehler.
- **Beweise:** Regressionstest (`tests/test_pics.py`), ohne den Fix rot;
  `pytest` 667/667, `ruff` 0, `validate-matrix` 30/30, `validate-gaps` 37/37.

## 1.87.9 — 2027-01-01 — Idempotenz-Key für Bundles, Startseiten-Cache

- **Bugfix:** Der `Idempotency-Key` wirkte nur bei Einzeldateien; ein
  wiederholter Bundle-Upload legte ein zweites Bundle an.
- **Bugfix:** Die wiederholte Antwort ließ den Body ungelesen im Socket; die
  nächste Anfrage derselben Verbindung scheiterte daran. Sie schließt jetzt.
- **Schneller:** Der View-Zähler verwirft den Cache der Startseiten-Zähler nicht
  mehr bei jedem Aufruf eines öffentlichen Objekts.
- **Beweise:** Regressionstests (`tests/test_store.py`, `tests/test_index_cache.py`),
  ohne den Fix rot; Gesamtlauf 1.87.4–1.87.9: `pytest` 666/666, `ruff` 0,
  `validate-matrix` 30/30, `validate-gaps` 37/37.

## 1.87.8 — 2027-01-01 — Gelöschte Galeriebilder hinterlassen keine Vorschauen

- **Bugfix:** Beim Löschen oder Ablaufen eines Bildes blieben `.thumb160`,
  `.thumb320` und `.thumb640` liegen — verkleinerte Kopien gelöschter Fotos, die
  nicht zum Budget zählten.
- **Fix (`throway/pics.py`):** `remove_pic()` löscht alle Breiten; der Sweep räumt
  Vorschauen ohne Bild weg, auch die alten.
- **Beweise:** Regressionstest (`tests/test_pics.py`), ohne den Fix rot.

## 1.87.7 — 2027-01-01 — Konten: fremdes Passwort, Logout für Tokens

- **Sicherheit:** Wer eine noch unbestätigte Adresse erneut registrierte,
  ersetzte deren Passwort — der Klick auf den eigenen Link aktivierte dann das
  fremde. Jetzt gehört zu jedem Bestätigungslink das Passwort seiner eigenen
  Registrierung, und der erste Klick macht konkurrierende Links ungültig. Nach
  konkurrierenden Registrierungen aktiviert ein erneut angeforderter Link
  (`resend`) kein Passwort; es wird per Reset gesetzt.
- **Bugfix:** `POST /api/auth/logout` meldete `ok`, ließ Sessions aus
  `X-Throway-Session` und `Authorization: Bearer` aber gültig.
- **Beweise:** Regressionstests (`tests/test_authreg.py`), ohne den Fix rot.

## 1.87.6 — 2027-01-01 — Dauerhafte Dateien belegen den Wegwerf-Pool nicht

- **Bugfix:** Retained-Objekte zählten zum 100-MB-Pool, obwohl sie nie verdrängt
  werden. Hätten sie ihn gefüllt, wäre jeder Upload mit `200` beantwortet und in
  derselben Anfrage wieder gelöscht worden.
- **Fix:** `evict()` misst nur noch, was verdrängt werden kann (`store.py`,
  `throway/dirs.py`). Dauerhafte Objekte begrenzt allein das Retain-Token.
- **Beweise:** Regressionstest (`tests/test_index_cache.py`), ohne den Fix rot.

## 1.87.5 — 2027-01-01 — Leere Dateinamen brechen nichts mehr ab

- **Bugfix:** Dateinamen, von denen nach dem Säubern nichts bleibt (`?name=`,
  `/`), brachen die Verbindung ohne Antwort ab. Einzeldateien heißen jetzt wie
  ihre ID, Dir-Uploads ohne brauchbaren Namen bekommen `400`.
- **Bugfix:** Ein neuer Dir mit zu großer Datei meldete `200` und blieb still
  leer — jetzt `413`, und es entsteht kein Dir.
- **Fix:** `_short_name()` (`store.py`); eine Prüfung `_files_rejected()` für alle
  Dir-Uploads statt drei Kopien (`throway/dirs.py`).
- **Beweise:** `tests/test_empty_names.py`, ohne den Fix rot.

## 1.87.4 — 2027-01-01 — `once=1` gilt genau einmal

- **Bugfix:** Drei Wege umgingen burn-after-reading: Parallele GETs lasen die
  Datei alle, bevor der erste sie löschte. Ein `HEAD` (Link-Prüfer) löschte sie
  ungelesen. `?thumb=1` lieferte bei Nicht-Bildern beliebig oft den Inhalt.
- **Fix (`store.py`):** Öffnen und Löschen laufen unter dem `files`-Lock — genau
  ein Leser, alle anderen `404`. `HEAD` antwortet mit den Headern und löscht
  nicht. `?thumb=1` gibt bei `once=1` nur echte Bildvorschauen aus, sonst `404`.
- **Beweise:** `tests/test_once.py`, ohne den Fix rot; `pytest` 648/648, `ruff` 0.

## 1.87.3 — 2027-01-01 — Downloads mit Unicode-Dateinamen

- **Bugfix:** Dateinamen außerhalb von Latin-1 (Gedankenstrich, Emoji,
  japanische Zeichen) ließen sich hochladen, beim Download brach die Verbindung
  ohne Antwort ab — der Name passte nicht in die Header-Zeile. Bei `once=1` war
  die Datei da schon gelöscht, der Inhalt also verloren.
- **Fix (`store.py`):** `_disposition()` schickt solche Namen als
  `filename*=UTF-8''…` plus ASCII-Ersatzname (RFC 6266) — Download, Inline-Medien
  und `once=1`. Header für reine ASCII-Namen bleiben byte-gleich.
- **Beweise:** `tests/test_download_names.py`, ohne den Fix rot;
  `pytest` 643/643, `ruff` 0.

## 1.87.2 — 2026-12-31 — Parallele Dir-Uploads verlieren nichts mehr

- **Bugfix (Datenverlust):** `POST /d/<key>` lud das Manifest vor dem Lock und
  schrieb es veraltet zurück. Bei parallelen Uploads fehlten bestätigte Dateien
  im Manifest (Content-Type), gleichzeitig geschriebene Kommentare gingen
  verloren.
- **Fix (`throway/dirs.py`):** Write-Guard, Laden, Prüfen und Schreiben laufen in
  `_add_named()` unter demselben Lock. Body lesen und zerlegen bleibt davor —
  ein langsamer Upload hält keine anderen Dirs auf.
- **Beweise:** Regressionstest (`tests/test_concurrency.py`), ohne den Fix rot;
  `pytest` 632/632, `ruff` 0.

## 1.87.1 — 2026-12-31 — Aufräumen löscht keine Nutzerkonten mehr

- **Bugfix (Datenverlust):** `.users-auth.json` liegt standardmäßig im
  Speicher-Root und galt dort als Upload ohne Manifest: `sweep()` löschte sie
  4 h nach dem letzten Schreiben, `evict()` bei vollem Pool. Die Konten lebten
  dann nur noch im RAM bis zum Neustart. Ebenso betroffen: `.auth.json`
  (Einladungscodes) und `.idem.json`.
- **Fix (`store.py`):** `_root_entries()` überspringt Punkt-Dateien im Root —
  für Sweep, Eviction, Pool-Größe und Startseiten-Zähler.
- **Beweise:** zwei Regressionstests (`tests/test_index_cache.py`), ohne den Fix
  rot; `pytest` 631/631, `ruff` 0.

## 1.87.0 — 2026-12-31 — Metadaten-Cache, Single-Pass-Eviction & gedrosselter Sweep

- **Leichtgewichtiger Metadaten-Cache (`throway/storage.py`):** `peek_json()` /
  `read_json()` cachen geparste `.meta`-Dateien LRU-gedeckelt (8 192 Einträge)
  gegen `(st_mtime_ns, st_size, st_ino)` und invalidieren bei `atomic_json()` /
  `remove_tree()` sofort. `read_json()` liefert eine isolierte Kopie für
  mutierende Pfade.
- **Single-Pass-Eviction (`store.py`, `throway/dirs.py`):** `evict()` scannt
  und sortiert den Pool in einem Durchlauf (`O(N log N)` statt wiederholter
  Volldurchläufe je gelöschter Einheit); `total_size()`, `_units()`, `sweep()`,
  `media.py` und `browse.py` nutzen `os.scandir` (`storage.scan_entries()`).
  Sidecars (`.thumb`, `.history`) werden gemeinsam mit ihrer Stammdatei gezählt
  und geschützt.
- **Schnellere Startseite (`GET /`):** `maybe_sweep()` drosselt den
  Startseiten-Sweep auf `THROWAWAY_SWEEP_INTERVAL` (Default 30 s); die
  Startseiten-Zähler werden per Generationszähler + `ROOT`-`mtime_ns` gecacht
  und bleiben bei Upload/Löschen sofort aktuell (500 Dateien: `15,6 ms` kalt →
  `0,008 ms` gecacht; Eviction von 250 aus 500 Dateien in `35 ms`).
- **Beweise:** `ruff` 0, `pytest` 629/629, `validate-matrix` 30/30,
  `validate-gaps` 37/37, `release-check.sh` grün.

## 1.86.2 — 2026-12-31 — Repo-Hygiene

- 10 historische Einmal-Patch-Skripte (`scripts/patch_1_53_4.py` … `scripts/patch_1_76_0.py`)
  und `codemode-explainer.html` aus dem Repo entfernt (`scripts/patch.py` als
  wiederverwendbarer Helfer bleibt).
- **Beweise:** `ruff` 0, `release-check.sh` grün.

## 1.86.1 — 2026-12-30 — Lesen während des Schreibens

- Wer eine Datei genau während eines Schreibvorgangs las, konnte sie leer oder
  abgeschnitten bekommen. Dateien werden jetzt in einem Schritt ersetzt; Größe,
  `ETag` und Inhalt einer Antwort stammen immer aus demselben Stand.
- Der `ETag` nach PUT/PATCH und im Editor gehört immer zum eigenen Text. Vorher
  konnte er von einem gleichzeitigen Schreiber stammen, und `If-Match` hätte
  dessen Änderung durchgelassen.

## 1.86.0 — 2026-12-30 — Sicherheit: Login-Bremse, strenge CSP, nichts mehr vom CDN

- **Login-Bremse:** 10 Fehlversuche je Adresse und 50 je Konto in 15 Minuten,
  dann `429` mit `Retry-After` (`THROWAWAY_LOGIN_FAILS_PER_IP`,
  `THROWAWAY_LOGIN_FAILS_PER_ACCOUNT`). Gilt auch für `/admin/login` (je Adresse).
- **Eigene Seiten:** Content-Security-Policy mit Nonce, keine Einbettung in
  fremde Seiten (Ausnahme: Galerien mit `?embed=1`), Referrer-Policy, HSTS.
- **Dropzone und QR-Code** kommen von `/assets/` statt von jsdelivr.
- **URL-Import:** kaputte Adressen antworten `400` statt die Verbindung zu
  beenden; 30 Sekunden Gesamtfrist; NAT64-, Alt-Privat- und Multicast-Adressen
  sind gesperrt.
- Anfragelimit und Meldungen zählen IPv6 je `/64` statt je Adresse.

## 1.85.1 — 2026-12-30 — Sicherheit: HTML immer abgeschottet, keine Blockade durch Uploads

- **HTML in Dirs läuft immer im eigenen Sandbox-Origin**, auch mit Konto oder
  Token. Bisher konnte eine solche Seite mit den Rechten des Besuchers handeln,
  auch mit denen eines angemeldeten Admins. Folge: kein `localStorage`, keine
  Formulare, kein Zurückschreiben aus Dir-Seiten; Kommentare und Lesen gehen.
- **Ein präparierter Upload kann den Dienst nicht mehr anhalten.** Inhaltsfilter,
  Vorschaukarten und Markdown arbeiten in linearer Zeit (`throway/htmlscan.py`).
- **Markdown:** Code in einer Link-Adresse konnte Attribute einschleusen.
  Nebenbei behoben: `_` und `&` in Link-Adressen zerstören den Link nicht mehr.
- Die Angriffe laufen als `tests/test_security.py` mit.

## 1.85.0 — 2026-12-30 — Favicon

- Alle throway-Seiten tragen ein eigenes Icon (SVG, PNG für ältere Browser,
  Apple-Touch-Icon), ausgeliefert unter `/assets/`. Hochgeladenes HTML bleibt
  unangetastet.

## 1.84.0 — 2026-12-30 — Startseite: Aktionen zuerst, Ballast weg

- Der Uploader steht ganz oben; Suche und neueste öffentliche Uploads folgen.
- Seltene Wahlmöglichkeiten (Ordner, einmaliger Download, öffentlich, Dauer,
  Namen) liegen eingeklappt unter „Options“, in ganzen Sätzen benannt.
- Weg: vier Erklärkarten, Statistik-Kacheln (jetzt eine Zeile im Fuß), die
  doppelte Liste „Most accessed“ (jetzt Link „popular“).
- `validate-live.py`: seltener Fehlalarm behoben (Punkt im Zufallsnamen).

## 1.83.0 — 2026-12-30 — Kleine Admin-Statuszeile im Frontend

- Nach dem Login unter `/admin` zeigen Startseite, `/browse`, `/d`, Dirs,
  `/pics` und Galerien „Logged in as admin · currently X items flagged for
  review“, verlinkt auf `/admin`. Ohne Login und auf Uploads: nichts.
- Der Admin-Cookie gilt dafür auf allen Seiten und heißt `ta_admin_session` —
  einmal neu anmelden. Damit kann der Admin auch Kommentare direkt moderieren.

## 1.82.0 — 2026-12-30 — Warnseite vor anonymem HTML, Abschottung, Melden für jeden Link

- **Warnseite:** Ist das Render-Gate aus, sehen Browser vor HTML ohne Identität
  zuerst eine Warnung („anonym hochgeladen, nicht geprüft“). „Continue“ gilt je
  Link 7 Tage (Cookie). Agenten, `fetch()`, Downloads und HTML mit Token oder
  Konto sind nicht betroffen. Antworten: `warning_page`, `/api`:
  `html_warning_page`.
- **Abschottung:** Anonymes HTML in Dirs läuft im eigenen Sandbox-Origin.
  Kommentare und `fetch()` im eigenen Dir gehen per CORS weiter; `localStorage`,
  Cookies, Formulare und Schreiben in den Dir brauchen Identität.
- **Melden:** `/report` und `POST /browse/flag` mit `url=` nehmen jeden lebenden
  Link an, auch ungelistete. `/admin` zeigt sie; Meldungen zu abgelaufenen
  Objekten werden vergessen.
- **Security:** `?thumb=1`, `once=1` und XML lieferten aktiven Inhalt ohne CSP
  aus, auch bei eingeschaltetem Gate. Ein anonym überschriebenes `?link=1`-Dokument
  behält sein Vertrauen nicht mehr.
- **Beweise:** `tests/test_warnpage.py`.

## 1.81.0 — 2026-12-30 — Bedingtes Anlegen und Löschen (`If-None-Match: *`, `If-Match`)

- **Nur anlegen:** `PUT` mit `If-None-Match: *` überschreibt nie — vorhanden →
  `412 precondition_failed` + `current_etag`, fehlend → `201`.
- **Nur löschen, was man gelesen hat:** `DELETE` mit `If-Match` → `412`, wenn
  sich die Datei geändert hat; sie bleibt. Beides wurde bisher still ignoriert.
- Gilt für Dir-Dateien und Einzeldateien; Prüfung und Schreiben laufen unter
  demselben Lock. Dirs/Bundles haben keinen ETag: `If-Match` auf ihr `DELETE`
  → `412` statt stillem Löschen. Ohne die Header bleibt alles wie bisher.
- **Bugfix, parallele Uploads:** Schreiben mehrere gleichzeitig in einen Dir,
  konnte eine Anfrage ohne Antwort abbrechen — die Auflistung stolperte über
  Zwischendateien anderer Schreiber. Auflistungen, Zip, Pool-Rechnung und
  Eviction überspringen sie jetzt (`storage.names/size/mtime`).
- **Beweise:** `tests/test_concurrency.py`, inkl. 16 paralleler Anleger bzw.
  Schreiber gegen Löscher — genau einer gewinnt.

## 1.80.0 — 2026-12-30 — Code = Doku: API-Beschreibung kommt aus dem Code

- **Eine Quelle:** `Handler.api_spec()` speist `GET /api` und die Tabellen in
  `API.md`. `scripts/gen-api-md.py` erzeugt jetzt Limits, Endpunkt-Tabelle
  (Methode, Pfad, Help-Topic) und Topic-Liste; vorher war nur die Limit-Tabelle
  generiert.
- **Automatisch:** `scripts/hooks/pre-commit` aktualisiert `API.md` bei jedem
  Commit; CI schlägt fehl, wenn sie trotzdem veraltet ist.
- **Beispiele geprüft:** `tests/test_docs.py` gleicht jeden `curl`-Aufruf in
  `API.md`, `README.md`, `AGENTS.md` und den HELP-Topics mit der Spec ab
  (Methode, Pfad, Flags) und findet tote interne Links.
- **Dabei gefundene Lücken geschlossen:** `/api` kennt jetzt alle Konto-Routen
  (`auth_verify`, `auth_resend`, `auth_reset_request`, `auth_reset`,
  `auth_logout`, `auth_config`), `pics_admin_json` und `?ns=`;
  `ttl_max_registered` steht in `whoami`, nicht in `config`.

## 1.79.10 — 2026-12-30 — Bugfix: Upload-Beispiele mit `curl -T` scheiterten

- **Doku:** `curl -T` sendet `PUT`, Uploads brauchen aber `POST` — die beiden
  Beispiele in `API.md` (HTML-Rendering) liefen auf `404`. Jetzt
  `--data-binary @datei`.
- **Hint statt Sackgasse:** `PUT` auf ein unbekanntes Ziel nennt im 404 den
  richtigen Upload-Befehl.
- **Betrieb (`CODING_RULES.md`):** Der Dienst läuft auf lubu in einer systemd-
  Sandbox und darf nur `/srv/storage2/throway` und `/var/www/store` schreiben.
- `.links/` (lokale Symlinks) steht in `.gitignore`.
- **Beweise:** `tests/test_edit_contract.py` +2.

## 1.79.9 — 2026-12-30 — Security: Pfad-Angriffe konnten den Speicher löschen und Interna lesen

- **Lücken (alle ohne Token, bis 1.79.8):**
  - `DELETE /`, `DELETE /.`, `GET /.`, `HEAD /.` löschten den ganzen Speicher
    (leere bzw. Punkt-Id ergab `THROWAWAY_ROOT` selbst; bei GET/HEAD über den
    Ablauf-Zweig für Bundles).
  - `GET|HEAD|DELETE /..` löschten sogar den Ordner **über** `THROWAWAY_ROOT`.
  - `GET /.users-auth.json` lieferte die Nutzerdatei aus, `DELETE` entfernte sie;
    `DELETE /<id>.meta` nahm retained Objekten ihren Schutz.
- **Fix, zwei unabhängige Schichten:**
  - `store.py:_path_forbidden` prüft in `parse_request` jede Methode vor dem
    Routing: `.`/`..`-Segmente (auch kodiert), NUL, Ids mit führendem Punkt und
    interne Endungen (`.meta`, `.history`, `.thumb`) → `404 not_found`.
  - `throway/storage.py:remove_tree` ist der einzige Weg, Objekt-Ordner zu
    löschen, und verweigert Root, alles außerhalb davon und `d`/`pics`.
- **Vorfall 2026-12-30, 12:34 Uhr:** Ein `DELETE /` mit leerer Id löschte so den
  Live-Speicher. Der Dienst startet mit leerem Speicher neu.
- **Beweise:** `tests/test_attack.py` (Angriffsmatrix über 6 Methoden mit Köder-
  dateien im, neben und über dem Speicher), `tests/test_hardening.py` +8;
  veralteter Footer-Marker in `test_polish_161` nachgezogen (seit 1.79.7 rot).

## 1.79.8 — 2026-12-30 — Google Search & Web-Findability (Crawler-HTML, JSON-LD, Help-SEO, Sitemap)

- **Bugfix: Search-Crawler bekamen `text/plain` statt HTML (`store.py:_is_agent`):**
  - `Googlebot/2.1`, `Bingbot`, `DuckDuckBot`, `Applebot`, `OAI-SearchBot`,
    `PerplexityBot`, `ClaudeBot` u. a. enthalten kein `"mozilla"` und erhielten
    auf `/`, `/help` und `/help/<topic>` bisher reinen Klartext ohne `<title>`,
    `<meta description>`, Canonical, OG, JSON-LD oder interne Links.
  - Web-, Search- & Social-Crawler erhalten jetzt die vollständige HTML-Seite;
    alle UA-gesplitteten Routen (`/`, `/help`, `/help/<topic>`, `/releases`)
    senden `Vary: User-Agent`. `curl`/Skripte bleiben unverändert Klartext/JSON.
- **Homepage-SEO & Strukturierte Daten (`throway/index.py`, `store.py`):**
  - Dynamisches `<link rel=canonical>` / `og:url` aus `PUBLIC_BASE`,
    geschärftes `<title>` & `<meta name=description>`, `twitter:*` &
    `og:image:alt`, `<link rel=sitemap>` und `<link rel=alternate>` (`/api`,
    `/write_for_agents`).
  - `schema.org` JSON-LD (`WebApplication` + `FAQPage`) für Google Rich
    Results & AI-Overviews.
- **Dokumentations-SEO (`/help` & alle `/help/<topic>`-Seiten, `store.py`):**
  - Jede Topic-Seite trägt jetzt `<h1>`, Summary-Lead, `<meta name=description>`,
    `<link rel=canonical>`, Open Graph / Twitter Cards, Breadcrumb-Navigation,
    interne Querverlinkung zu allen Schwester-Topics sowie `TechArticle` +
    `BreadcrumbList` JSON-LD.
- **Sitemap & Robots (`GET /sitemap.xml`, `GET /robots.txt`, `store.py`):**
  - Dynamische XML-Sitemap listet **ausschließlich** die statischen,
    allowlisteten Produkt- und Doku-Seiten (`/`, `/help`, alle `/help/<topic>`,
    `/write_for_agents`) — **niemals** User-Uploads, Dirs, Bundles oder Pics.
  - `X-Robots-Tag: noindex, nofollow` für alle User-Inhalte bleibt strikt
    erhalten (`tests/test_noindex.py` + `tests/test_seo.py`).
- **Beweise:** `tests/test_seo.py` (+10 Tests), `test_noindex.py`,
  `test_index.py`, `test_og.py`, `test_render_gate.py`, `ruff` 0,
  `release-check.sh` grün; live `Googlebot/2.1`-Check bestätigt.

## 1.79.7 — 2026-12-30 — Homepage-Feinschliff: `.gsearch` & `nav.links`

- **`.gsearch` (`throway/index.py`, `throway/static/index.css`, `index.js`):**
  - `/` Fokus-Shortcut + subtiler `<kbd>/</kbd>`-Hinweis (auf Touch/Mobile &
    bei Fokus automatisch ausgeblendet), `Escape` zum Leeren/Blur, einheitlicher
    Clear-Button (`#homeSearchClear`) statt nativem WebKit-`×`, sauberer
    Leer-Submit direkt auf `/browse`.
  - Kontraststärkerer Fokus-Ring (Light & Dark), Icon-Tint bei Fokus,
    `16px` Eingabegröße auf Mobile (kein iOS-Auto-Zoom).
- **`nav.links` (`throway/index.py`, `throway/static/index.css`):**
  - Fix: `.version`-Badge wurde auf Desktop durch fehlendes `align-items:center`
    auf `44px` Höhe und auf Mobile durch `flex-basis:100%` auf volle Breite
    gezogen — jetzt sauber zentrierte, rechtsbündige Monospace-Pill (`24px`
    hoch, auf Mobile kompakt), dezente obere Trennlinie + GitHub-Link.
- **Beweise:** Headless-Chromium Light/Dark/Mobile-Geometrie & JS-Flow-Test
  (`/` → tippen → Clear), `pytest tests/test_index.py tests/test_public_search.py`
  grün, `node --check` + `ruff` 0 + `release-check.sh` grün.

## 1.79.6 — 2026-12-30 — Open-Source-GitHub-Polish, neue Screenshots, Docker & Community-Docs

- **Neue Screenshots (`docs/screens/`):**
  - `admin.png`: `/admin`-Moderations-Dashboard (Flagged Queue + Live Public
    Items + `Dismiss`/`Unlist`/`Delete`/`Clear comments`).
  - `upload-qr.png`: Upload-Ergebniskarte mit merkbarem Slug-Link,
    Copy/Open/Edit/Delete-Aktionen, QR-Code und Live-Pool-/Medienring-Metern.
- **`README.md` aufgewertet:**
  - Alle 9 kuratierten Screenshots (Light/Dark-Hero, Markdown+Comments,
    Split-Editor, Share+QR, Workspace-Dir, Unified Search, Admin-Moderation,
    Event-Galerien) sauber gegliedert.
  - Mermaid-Architektur- & Storage-Pool-Diagramm, 5-Primitiven-Übersicht,
    Security-&-Privacy-Sektion, Docker-Compose-Quickstart und korrigierte
    Env-Namen (`THROWAWAY_PRIVATE_COMMENTS_DEFAULT` /
    `THROWAWAY_PUBLIC_COMMENTS_DEFAULT` + neue 1.79.5-Härtungs-Envs).
- **Standard-GitHub-Repo-Dateien:**
  - `Dockerfile` (non-root `python:3.12-slim` + `/api`-Healthcheck),
    `docker-compose.yml`, `.dockerignore`, `requirements.txt`,
    `requirements-dev.txt`.
  - `SECURITY.md`, `CONTRIBUTING.md`, `.github/ISSUE_TEMPLATE/` (Bug/Feature),
    `.github/PULL_REQUEST_TEMPLATE.md`, `.gitignore` erweitert.
- **Beweise:** Alle 9 Screenshots visuell geprüft, alle README-Links &
  Bildpfade validiert, `ruff` 0, `release-check.sh` grün.

## 1.79.5 — 2026-12-30 — Security-, Concurrency- & Runtime-Härtung (SOTA-Review P0–P2)

- **P0 (Security & Reliability):**
  - **Markdown-XSS & CSP (`throway/mdrender.py`, `store.py`):** Autolink-Regex
    schließt `"`/`'` aus und escaped `href`-Attribute explizit; `<` im Inline-
    Config-JSON wird als `\u003c` escaped; gerenderte `.md`-Seiten liefern eine
    strikte Nonce-basierte `Content-Security-Policy` plus
    `Referrer-Policy: no-referrer`.
  - **`Content-Length`-Validierung & Ein-Response-Invariante (`store.py`,
    `throway/pics.py`):** `_content_length()` weist negative oder
    nicht-numerische Werte strikt mit genau einer `400`-Antwort und
    `Connection: close` ab; `_responded`-Guard in `_send()` verhindert
    Phantom-Doppelantworten (z. B. `413` + `411` bei übergroßem `PUT`).
  - **SMTP-Transport (`throway/mailer.py`):** Frische `with _open_transport()`-
    Verbindung je Versand statt gecachtem Idle-Socket und permanent gelatchtem
    `_transport_error`; Budget-Zähler per `threading.Lock` geschützt.
- **P1 (HTTP-Runtime & Proxy-Härtung):**
  - **Timeouts & Daemon-Threads (`store.py`):** `Handler.timeout =
    THROWAWAY_SOCKET_TIMEOUT` (Default `30` s) und `StoreServer.daemon_threads
    = True` gegen hängende Clients / belegte Big-Upload-Slots.
  - **Proxy-sichere Client-IP (`store.py`):** `_client_ip()` vertraut
    Forwarded-Headern nur von vertrauenswürdigen Proxy-Peers (Loopback /
    RFC 1918 / ULA / Link-Local / `THROWAWAY_TRUSTED_PROXIES`), bevorzugt
    `X-Real-IP` und liest `X-Forwarded-For` von rechts (optional
    `THROWAWAY_TRUSTED_PROXY_HOPS`), sodass Client-Spoofing weder Rate-Limits
    noch Spam-Flag-Deduplizierung umgeht.
  - **`Secure`-Cookies & begrenzte Maps (`store.py`, `throway/moderation.py`,
    `throway/comments.py`):** `ta_session` und `ta_admin` tragen `; Secure`
    bei HTTPS; `_hits` und `_RECENT` sind gelockt und räumen abgelaufene
    Einträge periodisch auf.
- **P2 (Concurrency, Parser, SSRF & Pics):**
  - **Atomare Writes & Lock-Disziplin (`throway/storage.py`, `throway/comments.py`,
    `throway/authreg.py`, `store.py`):** `atomic_json()` nutzt eindeutige
    `tempfile.mkstemp`-Tempdateien; Kommentare nutzen den Owner-Lock
    (`dirs`/`files`) mit vollständigem RMW unter Lock; `authreg` nutzt `RLock`
    über alle Store-Mutationen; Einzeldatei-Mutationen (`PUT`/`PATCH`/Tags/
    Idempotenz/History) unter `"files"` gelockt, doppelter Decorator auf
    `_list_flip` entfernt.
  - **Multipart & SSRF (`store.py`):** `_parse_multipart()` stellt den
    `Content-Type`-Header vor `BytesParser` (RFC 5987 `filename*=UTF-8''…` +
    Header > 200 B); `_assert_public_host()` prüft `not ip.is_global` (inkl.
    CGNAT `100.64.0.0/10`) und pinnt die Verbindung pro Hop auf die geprüfte IP
    (TLS-SNI & Zertifikat bleiben auf dem Hostnamen — kein DNS-Rebinding).
  - **Pics-Metadaten & Contract (`throway/pics.py`, `throway/contract.py`):**
    Lossless-Stripping auch für PNG (`eXIf`/`tEXt`/`zTXt`/`iTXt`) und WebP
    (`EXIF`/`XMP `); Pixel-Kappe `THROWAWAY_PICS_MAX_PIXELS` (Default 50 MP);
    411-Fehlercode in `contract.py` auf `length_required` abgeglichen;
    import-sicheres `os.makedirs(ROOT)`.
- **Beweise:** `pytest tests/` **512 passed** (inkl. `tests/test_hardening.py` +
  `tests/test_mdrender.py`), `ruff` 0, `validate-matrix` 30/30, `validate-gaps`
  37/37, `validate-live` 54/54, `release-check.sh` grün.

## 1.79.4 — 2026-12-17 — GitHub-README überarbeitet + 7 kuratierte Screenshots (`docs/screens/`)

- **Überarbeitung (`README.md`):**
  - Adaptiver Light-/Dark-Mode-Hero (`<picture>` mit `prefers-color-scheme`)
    aus `docs/screens/home.png` + `docs/screens/home-dark.png`.
  - Feature-Showcase mit kuratierten Screenshots aus einer sauberen
    Demo-Instanz: gerendertes Markdown inkl. Quick-Edit-Bar & angepinntem
    Comments-Dock (`markdown-comments.png`), Split-Markdown-Editor mit
    Live-Preview (`editor.png`), einheitliche Google-Style-Suche
    (`/browse`, `browse.png`), Workspace-Dir (`dir.png`) und Pics-Galerie
    mit 4×2-Grid, Likes & Kommentaren (`pics.png`).
  - Altlasten & Widersprüche bereinigt: „Zero deps / single file“-Widerspruch
    korrigiert (stdlib HTTP + Pillow), defekten `#-live-instance`-Anker
    repariert, Testzahl aktualisiert (`462` statt `34`), anonymes
    `ttl=24h`-Beispiel auf gültige Account-Auth-Syntax korrigiert,
    verwaisten deutschen `SOTA-Agent-Schnitt (1.47.0)`-Anhang entfernt,
    Endpunkt-Referenz in übersichtlichen `<details>`-Block gegliedert und
    Self-Hosting-Env-Tabelle ergänzt.
- **Beweise:** Alle 7 PNGs visuell geprüft, Link-Check grün, `ruff` 0,
  `release-check.sh` grün.

## 1.79.3 — 2026-12-17 — Fix: `/api`-Notes für `upload`/`create_dir` innerhalb der Längen-Kappe (CI grün)

- **Anlass:** GitHub-Actions-CI auf `1.79.2` meldete
  `tests/test_api_ns.py::test_long_notes_are_trimmed_with_topic_pointers`
  (`upload`-Note 493 > 360 Zeichen, `create_dir`-Note > 480 Zeichen).
- **Fix (`store.py`):** Beide `/api`-Notes kompakt formuliert (≤ 360 /
  ≤ 480 Zeichen), behalten den kompletten Agent-Vertrag (`comments=0` zum
  Abschalten der Default-ON-Privatkommentare, `listed=1` default OFF,
  `/help/account`, `Details: /help/files` / `Details: /help/dirs`,
  `/help/comments`).
- **Beweise:** `tests/test_api_ns.py` + `tests/test_default_comments_md_edit.py`
  + `ruff` 0 + `release-check.sh` grün.

## 1.79.2 — 2026-12-17 — Agent-Vertrag: Default-ON-Kommentare + `&comments=0` auf allen Upload-/Create-Pfaden

- **Anlass:** „Der Agent sollte wissen, dass Kommentare default an sind —
  manchmal will der Agent es gewollt aus haben, dann muss er es beim
  Uploaden abschalten (`&comments=0`).“
- **Fixes (zwei echte Lücken gefunden):**
  - `POST /d/<name>?create=1&comments=0` wurde zuvor vom `comments`-Flip-
    Branch abgefangen (`404 not found` statt Dir-Create mit `comments_enabled:
    false`). Jetzt sauber getrennt (`and "create=1" not in query`).
  - `POST /?share=<name>&comments=0` (raw + multipart) reicht
    `comments_enabled` jetzt an `dirs.share_store` durch.
- **Agent-Discovery auf allen Primärflächen (`store.py`, `dirs.py`, `AGENTS.md`, `API.md`):**
  - `/api`: `upload`, `create_dir` und `add_to_dir` nennen jetzt explizit
    `[&comments=0|1]`, `comments_enabled` im Response-Schema und die Regel
    „ON by default on private uploads/dirs — pass `&comments=0` at
    upload/create to disable“.
  - `HELP` (`overview`, `files`, `dirs` — und damit automatisch `GET /`
    für Agents und `GET /write_for_agents`) dokumentieren die Default-ON-
    Regel und `&comments=0` zum Abschalten beim Upload.
- **Beweise:** `tests/test_default_comments_md_edit.py` (+1: `create=1&comments=0`,
  `share=&comments=0`, raw `?comments=0` sowie Agent-Discovery in `/api`,
  `/help/overview`, `/help/files`, `/help/dirs`, `/write_for_agents`);
  Tests + `validate-live` + `ruff` 0 + `release-check.sh` grün.

## 1.79.1 — 2026-12-17 — Fix: eigener Varianten-ETag für `comments.js`-injiziertes Dir-HTML (kein veraltetes `304`)

- **Anlass:** Wer eine private Dir-HTML-Seite (wie
  `/d/firmenabc-sniff/firmenabc-sniff.html`) bereits *vor* `1.79.0` im
  Browser offen hatte, schickte beim Reload `If-None-Match` mit dem rohen
  Datei-ETag — `_serve_file` prüfte gegen den rohen ETag, antwortete
  `304 Not Modified`, und der Browser zeigte weiter die gecachte Version
  *ohne* `Comments`-Button.
- **Fix (`store.py:_serve_file`):** `_inject_cmt` wird vor dem
  `If-None-Match`-Check bestimmt; die browser-injizierte Variante trägt
  einen eigenen Varianten-ETag (`"<raw>-cmt"`, plus `Vary: User-Agent`).
  Alte Caches (und `?comments=0` → `?comments=1`-Flips) erhalten sofort
  `200 OK` mit `comments.js`; Folge-Reloads mit `"-cmt"` liefern weiter
  `304`. Agents, `?raw=1` und `If-Match` auf `PUT`/`PATCH` behalten den
  exakten rohen Datei-ETag.
- **Beweise:** Regressionstest in `tests/test_default_comments_md_edit.py`
  (rohes `If-None-Match` als Browser → `200` + `comments.js`, `-cmt` →
  `304`), `test_og.py`, `test_comments.py`, `test_edit_contract.py` grün;
  `ruff` 0; live gegen `firmenabc-sniff.html` mit altem Raw-ETag → `200`.

## 1.79.0 — 2026-12-17 — Kommentare privat default ON, öffentlich opt-in & limitiert + leichtes `.md`-Editieren

- **Anlass:** „Kommentieren eigentlich immer default on bei privaten Links
  (z. B. `/d/firmenabc-sniff/firmenabc-sniff.html`), öffentliche Links
  kommentieren nur auf Erlaubnis und limitiert — und `.md` editieren
  sehr leicht erreichbar; alles parametrisierbar.“
- **Kommentare privat default ON (`throway/comments.py`, `static/comments.js`, `store.py`, `dirs.py`):**
  - Auf **privaten** (`listed: false`) Dir-HTML-Seiten (`/d/<key>/*.html`,
    `/d/<key>` `index.html`) sowie auf allen gerenderten **Markdown-Seiten**
    (Dirs **und** Einzeldateien) hängt der Server für Browser automatisch
    `assets/comments.js` an (`Vary: User-Agent`, keine Doppel-Injektion).
    Opt-out per `?comments=0` (URL/Create/Flip) oder `<meta name="throway:comments"
    content="off">`. `?raw=1`, `?download=1`, Agents (`curl`) und Crawler
    bleiben 100 % byte-identisch; Single-File-HTML-Sandbox bleibt unberührt.
  - **Einzeldateien (`/<id>/comments`):** voller Kommentar-Vertrag
    (`GET`/`POST`/`PATCH`/`DELETE`, `ETag`/`If-Match`, `PUT` → `405`) auch
    für Einzeldateien & Bundles, gespeichert in `<id>.meta["comments"]`.
    `comments.js` liest `<meta name="throway:comments-api">` und arbeitet
    damit nahtlos auf `/d/<key>/…` wie auf `/<id>`.
- **Öffentliche Links nur auf Erlaubnis & strenger limitiert:**
  - Bei `listed=1` sind Kommentare per Default **AUS** (`POST …/comments`
    → `403`, kein `comments.js`-Inject). Erlaubnis per `?comments=1` beim
    Anlegen oder Flip `POST /d/<key>?comments=1` / `POST /<id>?comments=1`
    (neuer Endpoint `comments_toggle`).
  - Strengere Public-Limits, alle per `THROWAWAY_*` build-/env-parametrisierbar
    und live in `GET /api` → `comments` sichtbar:
    - Privat (`THROWAWAY_PRIVATE_COMMENTS_DEFAULT=1`): `THROWAWAY_COMMENT_MAX_TEXT` (2000), `_MAX_PER_DIR` (200), `_COOLDOWN` (20 s), `_MAX_AUTHOR` (40).
    - Öffentlich (`THROWAWAY_PUBLIC_COMMENTS_DEFAULT=0`): `THROWAWAY_PUBLIC_COMMENT_MAX_TEXT` (500), `_MAX_PER_OBJ` (30), `_COOLDOWN` (60 s).
  - `/admin` zeigt Kommentaranzahl je öffentlichem Objekt und erlaubt
    `action=clear_comments`.
- **Leichtes `.md`-Editieren (`throway/mdrender.py`, `throway/dirs.py`, `store.py`):**
  - Gerenderte `.md`-Seiten (Einzeldatei + Dir) tragen eine kompakte
    Top-Action-Bar (`✎ Edit` + Shortcut **`e`**, `History`, `Raw`,
    `Copy MD`, ausgeblendet bei `@media print`, abschaltbar via
    `THROWAWAY_MD_EDIT_BAR=0`) und Dark-Mode-Support.
  - Im `?edit=1`-Editor: `view`- und `back`-Link für `.md` zeigen wieder
    auf die gerenderte `.md`-Ansicht (nicht `?download=1`), plus neuer
    **`Save & view`**-Button (speichert via `PUT` mit `If-Match` und
    springt direkt zurück zur gerenderten Ansicht).
- **Bewusste Vertrags-Anpassung:** `test_og.py::test_dir_html_file_crawler_card`
  prüft jetzt die neue Regel: privates Dir-HTML bekommt für Browser
  `comments.js` (ohne OG-Card), während `?raw=1`, `?comments=0` und Agents
  byte-identisch bleiben.
- **Beweise:** `tests/test_default_comments_md_edit.py` (5): privates
  Dir-HTML injiziert `comments.js` + `throway:comments-api` + `Vary:
  User-Agent` (ohne Doppel-Inject, Opt-outs `?comments=0`/Meta/`?raw=1`/
  Agents byte-identisch), Einzeldatei-Kommentare `/<id>/comments` CRUD +
  `PUT` 405 + Auto-Inject auf gerendertem `.md`, öffentliche (`listed=1`)
  Objekte standardmäßig ohne Kommentare (`403`, kein JS) → Opt-in
  `?comments=1` (Create & Flip) mit strengeren Public-Limits + Admin
  `clear_comments`, env-Konfigurierbarkeit (`THROWAWAY_*`) + `/api` →
  `comments`, `.md`-Edit-Bar (`mdEditBtn`, `History`, `Raw`, `mdCopyBtn`,
  Dark Mode, `Save & view` + `view`/`back` auf gerenderter `.md`-Ansicht,
  `node --check` auf JS). Browser-Flow (rodney, echtes Chrome): privates
  Dir-HTML ohne `<script>` → `#cmt-toggle` + `#cmt-css` automatisch aktiv;
  Einzeldatei-`.md` → Klick `✎ Edit` → ändern → Klick `Save & view` →
  zurück auf frisch gerenderter `.md`-Ansicht. Suite 461 passed;
  validate-live 54/54; validate-matrix 30/30; validate-gaps 37/37; ruff 0.

## 1.78.0 — 2026-12-16 — Öffentliche Moderation: Spam-Flagging & Admin-Takedown

- **Anlass:** „Spam kann auch raufgeladen worden sein — öffentliche Dinge
  sollen als Spam geflaggt werden können, und ich als Admin soll sie
  runternehmen können.“
- **Neues Modul `throway/moderation.py`:**
  - **Spam-Flagging (`POST /browse/flag`, Web + Agent):** meldet jedes
    lebende `listed=1`-Objekt (`file`, `bundle`, `dir`, `gallery`) optional
    mit `reason` (≤ 200 Zeichen). Unlisted oder fehlende Objekte liefern
    `404` (keine URL-Enumeration). Dedupliziert pro Melder per pseudonymem
    IP-Hash (`sha256`, keine Klartext-IP auf Platte). Atomar gespeichert in
    `.flags.meta` (`.meta`-Suffix → unsichtbar für `sweep`/`_units`/
    `_index`/`GET /<id>`).
  - **Auto-Hide:** ab `THROWAWAY_SPAM_HIDE_THRESHOLD` (Default `3`)
    verschiedenen Meldern verschwindet das Objekt automatisch aus `/`,
    `/browse`, `/d` und `/pics`, bis der Admin entscheidet. Retained-Objekte
    sind vom Auto-Hide ausgenommen (kein Troll-DoS auf gepinnte Doks).
  - **Admin-Dashboard & Takedown (`/admin`, `POST /admin/action`):**
    Auth per `THROWAWAY_ADMIN_TOKEN` oder bestehendem
    `THROWAWAY_RETAIN_TOKEN` (Constant-Time-Vergleich; `Authorization:
    Bearer`, `X-Throway-Admin`, `?token=` oder `HttpOnly; SameSite=Lax`-
    Cookie `ta_admin` nach Login auf `POST /admin/login`, Logout via
    `POST /admin/logout`). Zeigt **Flagged queue** (Anzahl, Gründe,
    `AUTO-HIDDEN`-Badge) **und** alle aktuell öffentlichen Objekte (auch
    ungeflaggte) mit Ein-Klick-Aktionen **`Unlist`** (`listed: false`),
    **`Delete`** (löscht Datei/Bundle/Dir/Galerie inkl. Bildern dauerhaft)
    und **`Dismiss`** (Flags löschen & wieder einblenden). Agents erhalten
    dasselbe als JSON.
- **UI-Integration:** `⚑ flag`-Buttons auf `/browse` und in den
  öffentlichen Karten auf `/` (`throway/static/index.js`, kein Inline-JS
  auf `/`); `X-Robots-Tag: noindex, nofollow` auf `/admin*`; `admin` in
  `dirs.RESERVED_NAMES`.
- **Beweise:** `tests/test_moderation.py` (5): Flaggen nur auf `listed=1`
  (unlisted/fehlend → 404, Traversal → 400), Reporter-Deduplizierung (keine
  Klartext-IP in `.flags.meta`), Auto-Hide ab Schwelle über `/`, `/browse`,
  `/d`, `/pics` + Retained-Ausnahme + `dismiss` stellt wieder her,
  Admin-`unlist` & Admin-`delete` über alle 4 Arten (`file`, `bundle`,
  `dir`, `gallery` inkl. Galerie-Bildern) mit `THROWAWAY_ADMIN_TOKEN` und
  `THROWAWAY_RETAIN_TOKEN`, Browser-Login (`HttpOnly`-Cookie ohne Klartext-
  Token), XSS-Escape auf Namen & Gründen, `X-Robots-Tag: noindex, nofollow`,
  POST-Guard auf `/admin`, `/api` + `/help/moderation` + `node --check`.
  Browser-Flow (rodney, echtes Chrome): auf `/browse` flaggen (`⚑ flagged
  (1)`) → Login auf `/admin` → Grund in `#flaggedQueue` → `Delete` löscht
  das Objekt aus Queue und `/browse`. Suite 456 passed; validate-live 54/54;
  validate-matrix 30/30; validate-gaps 37/37; ruff 0.

## 1.77.0 — 2026-12-16 — Öffentliche Suche wie Google: alle Listen gleichzeitig suchen & filtern (Web + Agent)

- **Anlass:** „Ich will agentisch oder Web die öffentlichen Listen sehen
  und suchen/filtern können — gleichzeitig, wie Google-Suche.“ Nach 1.76.0
  hatte `/browse` nur Typ-Chips ohne Suchfeld/Sortierung/Tag-Klicks, `/d`
  hatte im Browser überhaupt keine Suche, und Dateien, Dirs und Galerien
  lagen auf getrennten Listen.
- **Neues Modul `throway/browse.py`:** `GET /browse` aus `store.py`
  extrahiert und zur **einheitlichen öffentlichen Suche** über **alle**
  lebenden `listed=1`-Objekte ausgebaut — Einzeldateien, Bundles, Dirs und
  Pics-Galerien gleichzeitig. Unlisted-Objekte und versteckte
  Galerie-Bilder bleiben strikt unsichtbar (Privacy-Invariante unverändert,
  `X-Robots-Tag: noindex, nofollow` unverändert).
- **Google-artige Suche (`?q=`):** Multi-Term-AND-Suche (`unquote_plus`,
  Leerzeichen und `+` aus HTML-Formularen), `#tag`-Syntax im Suchfeld,
  sucht über Name, ID, Tags, Content-Type, Typ, Dateinamen innerhalb
  öffentlicher Dirs, Bundles und Galerien (`matched_files`) **sowie**
  begrenzten Volltext in öffentlichen Textdateien (≤ 256 KB, inkl.
  Google-artigem `snippet`). Bei aktiver Suche Default-Sortierung
  `sort=relevance` (exakter Name > Präfix > Name > Tag > innere Datei >
  ID/Typ > Volltext, Tie-Break `created` desc); sonst `created` desc.
  Explizites `sort=relevance|created|name|size|expires&order=asc|desc`
  immer deterministisch.
- **Filter & Facetten:** `?type=all|file|dir|bundle|gallery|image|video|
  audio|text|pdf|other`, wiederholbares `?tag=` (AND). JSON-Antwort
  bleibt 1.76.0-abwärtskompatibel (`files`, `total`) und ergänzt `items`
  (vereint + sortiert mit `kind`), `dirs`, `galleries`, `counts` (Facetten
  vor `type=`-Filter) und `query`.
- **Web-UI auf `/browse`:** Suchleiste (`/`-Shortcut, Auto-Submit bei
  Sortier-Wechsel, funktioniert vollständig ohne JS via `GET`-Form),
  Typ-Chips mit Zählern, aktive & verfügbare `#tags` klickbar,
  Trefferkarten mit Typ-Badge, escape-first `<mark>`-Highlight, URL-Zeile,
  Medien-/Galerie-Cover-Thumb, `matched_files`- & Volltext-Snippet und
  Links zu `/d` und `/pics`.
- **Homepage (`throway/index.py`, `static/index.css`):** Google-artige
  Suchleiste direkt auf `/` (sendet `GET /browse?q=…`) plus zwei
  öffentliche Übersichtskarten **Latest uploads** (neueste `listed=1`-
  Objekte) und **Most accessed docs** (nach Zugriffen sortiert, strikt
  nur `listed=1` — private Uploads erscheinen nie).
- **Zugriffszähler (`views` + `sort=views`):** atomarer Zähler in
  `.views.meta` (`throway/browse.py`, Lock + `storage.atomic_json`);
  zählt echte `GET`-Zugriffe auf öffentliche (`listed=1`) Dateien,
  Bundles, Dirs und Galerien (nie `HEAD`, nie `?thumb=1`, nie private
  IDs). `GET /browse` liefert `views` je Eintrag und unterstützt
  `?sort=views` für Web und Agents.
- **`GET /d` (`throway/dirs.py`):** gemeinsame Quelle `public_entries()`
  für `/d` und `/browse`; `?q=` mit `unquote_plus` + Multi-Term-AND +
  innere Dateinamen; neu `?tag=` (AND); Web-Such-/Sortierformular,
  klickbare Tags und Link zur vereinten Suche `/browse`.
- **Beweise:** `tests/test_public_search.py` (7): alle 4 öffentlichen
  Objektarten vereint + strikte Privacy-Invariante (inkl. versteckter
  Galerie-Bilder und privater Dateiinhalte), Multi-Term-AND + `#tag` +
  innere Dateinamen + Relevanz-Ranking, Facet-Counts + alle `type=`/`tag=`/
  `sort=`-Filter (inkl. `sort=views`), Volltext-Suche + XSS-sicheres
  escape-first `<mark>`-Highlighting + `X-Robots-Tag: noindex, nofollow` +
  `node --check` auf eingebettetem JS, `/d`-Suche & Tag-Filter, `views`-
  Zähler (kein Zählen bei `HEAD`/privat, private IDs nie in `.views.meta`)
  + Homepage-Suche & Latest/Most-accessed-Karten. Browser-Flow (rodney,
  echtes Chrome): Homepage `/` (Suchleiste + 3 Latest uploads + Most
  accessed `docs-hub` 3 views / `RELEASES.md` 1 view, 0 private) → Suche
  ab `/` nach `/browse?q=SafeBrowsingWatchdog` (2 Treffer, `<mark>`-
  Highlights) → `#sortSel`-Auto-Submit (`sort=views` → `docs-hub` #1).
  Suite 451 passed; validate-live 54/54; validate-matrix 30/30;
  validate-gaps 37/37; ruff 0.

## 1.76.0 — Öffentlich nur auf Wunsch: `listed=1` publisht, default bleibt unauffindbar

- **Anlass:** „Per default anonym und nicht findbar; wer öffentlich
  hochlädt, ist findbar und listbar — über Web oder agentisch.“
- **Baseline-Befund:** Dirs hatten das Modell bereits (`listed=1` →
  `GET /d`). **Einzeldateien nicht:** `GET /browse` listete **alle**
  lebenden Einzeldateien — auch anonyme, ohne Filter, als JSON und als
  Seite. Das war das Gegenteil der dokumentierten Regel „Unlisted by
  default“ (die bisher nur für Dirs formuliert war).
- **Default unlisted (jetzt wirklich):** ein Upload ist eine geheime URL,
  nichts enumeriert ihn. `/browse` zeigt **nur** Objekte mit `listed: true`.
- **`?listed=1`** bei der Erzeugung — Einzeldatei (raw, multipart, `?url=`-
  Import) und Bundle; Antworten tragen `listed`. `listed=0` bleibt
  unlisted; jeder andere Wert ist `400 bad_request` und speichert nichts
  (Regel „unbekanntes Flag fällt nie durch“). `listed=1` + `share=` → 400
  (ein Share ist ein Dir: `?dir=1&name=…&listed=1`).
- **`POST /<id>?listed=1|0`** veröffentlicht/entzieht Einzeldatei oder Bundle
  (idempotent, übliche Write-Gates: retained → Token). Neuer Endpoint
  `list_file` im Vertrag.
- **`/browse` als öffentlicher Index:** JSON für Agents, Seite für Browser
  (Thumbs für Bilder, Inline-Player für Audio, Filter-Chips, Verweis auf
  öffentliche Dirs); Filter `tag` (AND), `q`, neu `type=image|video|audio|
  text|pdf|bundle`; Bundles erscheinen mit `bundle: true, files: n`.
- **Homepage:** Checkbox **public** auf Files- und Text-Tab (setzt
  `listed=1`, default aus) und Nav-Link **public**.
- **Bewusste Vertragsänderung:** `/browse` listete vorher alle Dateien —
  Agents, die darauf zählten, müssen `listed=1` anlegen. Für Dirs galt das
  schon immer; die Privacy-Regel geht vor.
- **Missbrauch:** anonymes Publizieren ist konsistent mit anonymen
  `listed=1`-Dirs (bestehendes Modell); anonymer HTML-Content rendert
  ohnehin nicht (Render-Gate 1.71.0). Als Risiko benannt, nicht neu
  eingebaut.
- **Beweise:** `tests/test_public_listing.py` (11): anonymer Upload in
  keinem Listing (JSON + Seite), jeder Upload-Pfad mit `listed=1`, Bundle
  mit Zähler, Flip hin/zurück + Gates (retained 401, 404, `listed=maybe`
  400 ohne Speicherung, `share=` 400 ohne Dir), Filter/Sortierung, Escape
  der Seite, `/d` unverändert, `/api` + HELP + Homepage. Browser-Flow
  (rodney, echtes Chrome): Upload ohne Haken → `/browse` 0, mit Haken → 1,
  Text-Tab → 2; Seite „Public files 2“, Privates nirgends. validate-gaps
  +5 Privacy-Fälle (37/37); `test_tags_and_browse` und der validate-live-
  Escape-Check auf `listed=1` umgestellt (sonst prüften sie ins Leere). Suite
  444 passed; validate-live 54/54; validate-matrix 30/30; validate-gaps
  37/37; ruff 0.

## 1.75.2 — 2026-12-16 — Generierte Ids halten jedes Verbraucher-Regex (CI-Flake aufgeklärt)

- **Anlass:** CI-Run zu 1.75.1 (`ae50b39`, nur VERSION + Doks geändert):
  `test_pics.py::test_url_import_into_gallery` → „gallery not found“, bei
  identischem Code wie der grüne 1.75.0-Run. Lokal 0/18 reproduzierbar —
  also kein Timing, sondern Zufall.
- **Ursache:** `slugid.new_id()` setzt Slugs aus drei Wortlisten (3–11
  Zeichen je Wort) zusammen, **ohne Längengrenze** — Triples werden bis zu
  **35** Zeichen lang. `pics._valid_gid` prüft `_GID` mit **max 32**. 3.477
  von 54.176.640 Triples (0,0064 %) sind zu lang; empirisch 1 von 20.000
  Ziehungen. Trifft es bei `create_gallery`, existiert die Galerie auf
  Platte und ist unerreichbar (404 auf jede Route inkl. Admin) — ein totes
  Objekt bis zum Auslaufen. Dirs nicht betroffen (generierte Keys sind
  pfadbasiert), Bild-Ids nie (`_ID` ≤ 11 je Wort). Live geprüft: 21
  Galerien, längste Id 25 Zeichen — keine toten Objekte.
- **Fix:** `slugid.MAX_LEN = 32` — `new_id` verwirft zu lange Kandidaten
  (neu würfeln, nach MAX_TRIES Hex-Fallback wie bisher; Entropie-Verlust
  0,0064 %). `pics._GID` auf 35 Zeichen erweitert: vor dem Fix erzeugte
  lange Galerien werden erreichbar (länger als 35 konnte kein Slug je sein).
- **Tests** (`tests/test_slugid.py`, +4, deterministisch über erzwungene
  Wortwahl): längstes Triple > 32 belegt den Fall; erzwungen 35-Zeichen-
  Triple → Hex-Fallback, nie ein langer Slug; Triple mit 31 → wird
  zurückgegeben; 5.000 Ziehungen erfüllen `pics._valid_gid`, `pics._ID`,
  `dirs.valid_name`; `_GID` nimmt eine 35-Zeichen-Legacy-Id, keine 36.
  Rot auf dem alten Baum (3 von 3 zielspezifischen), grün danach.
  Suite 433 passed; validate-live 54/54; validate-matrix 30/30;
  validate-gaps 32/32; ruff 0.

## 1.75.1 — 2026-12-16 — Deploy-Ritual: nginx-Grenzen auf allen Proxy-Hops

- **Anlass:** Der Live-Proof zu 1.75.0 — das 6,3-MB-`.m4b` bekam von
  `skale.dev` eine nginx-**HTML**-413, obwohl lubu schon auf 68m stand. Der
  `Server:`-Header nennt nginx/1.28.0, lubu läuft 1.28.3: `skale.dev` ist
  **nicht** lubu. Die Kette ist Client → **amd2** (`skale.dev`) → **amd**
  (`lubo.skale.dev`) → lubu, und `location /throway/` begrenzte auf amd2
  UND amd noch auf 6m — das Deploy-Ritual (CODING_RULES) kannte nur lubu.
- **Fix (Infrastruktur, kein Code-Verhalten):** `client_max_body_size`
  6m → 68m in `/etc/nginx/sites-enabled/skale.dev` (amd2) und
  `/etc/nginx/sites-enabled/lubu.skale.dev` (amd), je mit Backup,
  Eindeutigkeits-Assert, `nginx -t`, Reload. Danach durch die ganze Kette:
  `.m4b` 6,3 MB → `audio/mp4`; ein 30-Minuten-Kapitel (28,8 MB) → 200,
  byte-exakt, `206 bytes 20000000-20000999/28801610`; nginx auf allen
  drei Hops aktiv ohne neue Fehler; Live-Validator `--base` 52/52.
- **Doku:** CODING_RULES Deploy-Abschnitt nennt die Proxy-Kette, die
  Erkennung (HTML-413 + `Server:`-Header = ein Hop, nicht der Store) und
  die Regel „Kappe auf allen Hops“ inkl. Backup-Pfade; README Deploy-
  Tabelle. Kein Server-Verhalten ändert sich.
- **Tests:** unverändert zu 1.75.0 (Suite 429; validate-live 54/54;
  matrix 30/30; gaps 32/32; live `--base` 52/52); ruff 0.

## 1.75.0 — 2026-12-16 — Audio: Hörbücher spielen online (64 MB pro Datei, eigener Ring)

- **Anlass:** „audio auch bitte, für Vorlesebücher“. Das Abspielen war seit
  1.74.0 generisch (inline + Range/206) — der Knackpunkt ist die Größe:
  5 MB sind bei 64 kbps knapp 10 Minuten, ein Vorlesebuch-Kapitel ist
  15–60 Minuten (10–60 MB). Dazu: `.m4b` (DIE Hörbuch-Endung) war auf dem
  Server-Python 3.14 kein Typ (→ octet-stream → Download, kein Ring-Mitglied).
- **`throway/video.py` → `throway/media.py`**, Kinds `video` | `audio`, je Kind
  ein eigener Ring (`THROWAWAY_VIDEO_POOL_BYTES`, `THROWAWAY_AUDIO_POOL_BYTES`,
  Default je 2 GiB) mit Round robin wie 1.73.0 — Hörbücher evicten nie
  Videos und umgekehrt (`/api` → `audio_pool_bytes`).
- **Eigene Datei-Kappe für Audio: 64 MB** (`THROWAWAY_AUDIO_MAX_FILE_BYTES`,
  `/api` → `audio_max_file_bytes`); alles andere bleibt 5 MB. Bodies werden
  ganz in den RAM gelesen (Server ~1,2 GB frei) — deshalb braucht jeder
  Körper über 5 MB einen **Big-Upload-Slot** (Default 2, nicht-blockierend;
  belegt → `429 rate_limited` + `Retry-After`, frei im
  `handle_one_request`-finally). Multipart-Körper werden **vor** dem Lesen
  gegated (zuvor wurde jeder Körper unbegrenzt gelesen).
- **Typen:** `.m4b` + die ogg-Familie per `mimetypes.add_type` registriert; ein
  Browser-Label `application/octet-stream` wird für Medien aus dem
  Dateinamen korrigiert (nur für Medien — alles andere byte-identisch).
- **ETag-Cache** (`_etag_of`, Schlüssel `mtime_ns` + Größe): sha256 über
  64 MiB kostete auf lubu (Celeron J1900) **621 ms pro GET/HEAD/Range-
  Request** — jedes Seeken in einem Hörbuch wäre einer gewesen.
- **Homepage:** Dropzone nimmt Audio bis 64 MB an (`accept`, sonst 5 MB),
  Limit-Zeile aus Live-Werten, `<audio>`/`<video>`-Player direkt im
  Ergebnis, Ring-Zeile je Kind unter dem Pool-Meter.
- **nginx:** `client_max_body_size` 6m → 68m für `/throway/` + `/store/`
  (Server-Kappe 65 MiB bleibt darunter: der Server antwortet mit JSON-413,
  nicht nginx mit HTML).
- **Fund auf dem Weg (behoben):** `_err()` liefert `True` (das
  `_send()`-Ergebnis) — `return self._err(413)` im neuen Multipart-Gate ließ
  den Caller „Payload vorhanden“ lesen und **ein zweites Mal antworten**
  (413 + Phantom-400 „no file part“). Ein zeilenbasierter Statuszeilen-
  Zähler übersah es (die zweite Zeile folgt direkt nach der JSON-`}`);
  Test + validate-matrix-Fall zählen `buf.count(b"HTTP/1.1 ")`; Regel in
  CODING_RULES („Helfer, die antworten, liefern `None`").
- **Beweise:** Byte-Diff gegen 1.74.1 über 90 Antworten: 75 identisch, die
  15 Abweichungen ausschließlich Audio (mp3 attachment → inline, m4b
  octet-stream → `audio/mp4`), außerhalb von Audio keine. Browser-Proof
  (rodney, echtes Chrome, **echt gesprochenes Hörbuch** — macOS `say`,
  12 min, 5,76 MB mp3 + 6,3 MB m4b): Dropzone-Validierung (mp3 10 MB ✓,
  flac 63 MB ✓, m4b 30 MB ohne Browser-Typ ✓, mp3 70 MB ✗, mp4 10 MB ✗),
  Upload durch die UI → `<audio>` im Ergebnis, Link öffnet den nativen
  Player, Duration 720 s, Seek auf Minute 10 in 52 ms, `play()` ok, Media-
  Request `206` (518 KB Range statt ganzer Datei); `.m4b` → `audio/mp4`.
- **Bewusst nicht dabei:** mehrere Kapitel in einem Upload (2+ Dateien =
  Bundle, Parts bleiben 5 MB — 413 mit Hint „einzeln hochladen“),
  „Buch = Ordner“ als eigenes Konzept, Lebenszeiten (4 h / 14 d mit Konto /
  Retain-Token wie bisher), Video-Kappe (bleibt 5 MB).
- **Tests:** `tests/test_audio.py` (21): Kappe je Typ als Tabelle (9 Fälle),
  `.m4b` raw + multipart, Ring round robin unabhängig vom Video-Ring (beide
  Richtungen), Retained, > Ring → 413, Big-Body-Slot 429 → 200, Multipart-
  Gate genau eine Antwort, Bundle-Part mit Hint, `/api`/HELP/Homepage,
  ETag-Cache; validate-matrix +1 (30/30), validate-gaps +4 (32/32);
  `validate-live` antwortet fail-loud (`!`-Zeile mit Exception statt
  stillem `None`). Suite 429 passed; validate-live 54/54 (Spawner; ein
  Pane-Lauf am 16.12. 14:58 brach ohne Server-Log ab — 0/4 reproduzierbar,
  3× direkt nach der Suite grün — als Einzelereignis notiert);
  validate-matrix 30/30; validate-gaps 32/32; ruff 0.

## 1.74.1 — 2026-12-16 — Client-Abbruch mid-Stream ist kein Server-Fehler

- **Anlass:** Retro zum 1.74.0-Deploy — drei Sekunden nach dem Restart
  setzte ein Client (Browser/nginx) einen Video-Transfer mitten im Body
  zurück; der Handler-Thread druckte einen ~20-zeiligen Traceback
  (`ConnectionResetError` in `_serve_file`) ins Journal. Dasselbe Journal
  ist das Health-Signal („0 Fehlerzeilen seit dem Restart“). Vor 1.74.0
  derselbe Fund 1× in der 1.73.0-Ära, 13 Tage davor 0× — Inline-Video
  macht Abbrüche zur Routine (Seek, Tab zu, Download abgebrochen).
- **Fix:** `StoreServer.handle_error` bleibt bei `ConnectionError` (genau
  `ConnectionResetError`, `BrokenPipeError`, `ConnectionAbortedError`)
  still; alles andere bleibt laut. Zentral statt pro Stream-Loop — deckt
  Files, Zip, Pics und HTML-Card mit einem Griff. Kein für Clients
  sichtbares Verhalten ändert sich, nur das Log.
- **Beweis (Test zuerst, rot auf 1.74.0):** `tests/test_client_abort.py` —
  echter Server, RST mitten im Body (SO_LINGER 0, 5-MB-Clip, kleiner
  Receive-Buffer), Server-Log-Delta als Orakel, danach GET 200.
- **Tests:** Suite 408 passed; validate-live 54/54; validate-matrix 29/29;
  validate-gaps 28/28; ruff 0.

## 1.74.0 — 2026-12-16 — Video spielt online: inline im nativen Player + Range/206

- **Anlass:** User-Test mit einem echten Clip (`rechnungen-sortieren-v6-
  loop.mp4`, 0,5 MB, 1080p) direkt nach 1.73.0: „its download / no
  preview … i wanna typically play it online, and only download when i
  want it“. Ursache: `INLINE_TYPES` kannte kein `video/` (also
  `attachment`) und `_serve_file` kannte kein `Range` — kein Seeken, und
  Safari spielt ohne 206 gar nicht an.
- **Inline statt Download:** `video/` in `INLINE_TYPES`. Der Browser öffnet
  die URL in seinem **nativen Player** (Play/Pause/Seek/Fullscreen/PiP) —
  dasselbe Prinzip wie bei Bildern und PDF (native Dokument-Ansicht, keine
  eigene Wrapper-Seite, kein eigenes JS). `Content-Disposition: inline;
  filename=…` behält den Namen fürs Sichern; `?download=1` bleibt der
  Download auf Wunsch (wie der Download-Menüpunkt des Players). Direkte
  mp4-Bytes halten auch Messengers (iMessage, Telegram, Discord) zum
  Inline-Abspielen fähig.
- **Range/206 auf jedem File-Serve** (Single, Bundle-Datei, Dir-Datei — ein
  Pfad): `_parse_range` (rein, eigengetestet) liest die EINE `bytes=`-Range →
  `206` + `Content-Range` + `Accept-Ranges: bytes`; `If-Range` mit
  veraltetem ETag, malformed, mehrere Ranges, fremde Unit, Start jenseits
  der Datei, Suffix 0 → der volle `200` (RFC 7233: ein Server MAY ignore
  Range — bewusst kein `416`, der 10-Code-Vertrag bleibt unangetastet).
  `If-None-Match` → `304` gewinnt; `HEAD` liefert die Header ohne Body.
- **Beweis der Verhaltensidentität** für alles Nicht-Video: Byte-Diff gegen
  HEAD (1.73.0) über 72 Antworten — png/txt/json/pdf/svg/octet-stream/
  anonymes HTML, Bundle-Datei/-Root, Dir-Datei/-Listing, Agent- und
  Browser-UA, plain/`?download=1`/`?raw=1`/HEAD, normalisiert um `Date` und
  zufällige Ids: **65 identisch, die 7 Abweichungen sind ausschließlich
  das Video und dort nur `attachment → inline`** (Body-Hash und Länge
  identisch); einzige Addition sonst die Zeile `Accept-Ranges: bytes`
  (68/72 — die vier ohne sind Zip-/Listing-Pfade ohne `_serve_file`).
- **Browser-Proof (rodney, echtes Chrome, lokaler Server, echter Clip):**
  Media-Document `video/mp4`, `<video controls>`, 1920×1080, Duration
  14,5 s, `readyState 4`, Seek auf 10 s landet (10,04), `play()` ok, der
  Media-Request geht als `206` heraus.
- **Vertrag + Doku:** HELP `videos` (Playback-/Download-Bullets) und `view`,
  `/api`-Notes (`download`, `download_bundle_file`, `get_dir_file`),
  gen:limits-Zeile + Videos-Abschnitt in API.md, README, AGENTS.md.
- **Bewusst nicht dabei:** eine eigene Player-Seite mit Titel/QR/Download-
  Button (eigene HTML/JS-Fläche — Folgerelease, wenn der native Player nicht
  reicht), Audio (eine Zeile in `INLINE_TYPES`, analog), Transcoding und
  Poster-Thumbnails; das 5-MB-Limit bleibt (siehe 1.73.0).
- **Tests:** `tests/test_video_play.py` (21): Range-Tabelle mit 12 Fällen als
  Daten, inline/attachment je UA, If-Range frisch/veraltet, If-None-Match
  vor Range, HEAD, Bundle- und Dir-Datei, andere Typen unverändert,
  Leerdatei; `tests/test_video_ring.py` auf `inline` nachgezogen;
  `validate-gaps` +10 Range-Fälle (28/28). Suite 407 passed; validate-live
  54/54; validate-matrix 29/29; validate-gaps 28/28; ruff 0.

## 1.73.0 — 2026-12-16 — Video-Ring: eigener GB-Puffer für Videos, Round-Robin-Eviction

- **Anlass:** „does throway support (small) videos?“ — ja, als opaque
  Datei, aber `video/*` Einzeldateien liefen durch den 100-MB-Wegwerf-
  Pool: ein 5-MB-Clip frisst 5 % des Pools und drückt Textdateien heraus.
  Gewünscht: ein eigener GB-Puffer mit Round Robin.
- **Neues Querschnitts-Modul `throway/video.py`** (keine Route, wie retain
  und guard): `video/*` Einzeldateien haben ein eigenes Byte-Budget
  (`THROWAWAY_VIDEO_POOL_BYTES`, Default 2 GiB; `/api` → `video_pool_bytes`).
- **Round robin = Ring:** über Budget fliegt der **älteste Upload** zuerst
  (Manifest `created`, Ties nach Id) — Reads und Downloads frischen
  nichts auf, Beliebtheit schützt nichts. Der Wegwerf-Pool behält seine
  mtime-Ordnung.
- **Retained Videos werden nie evicted** (Retention-Invariante); sie zählen
  zum Budget — ein Ring, der nur durch retained Videos über Budget ist,
  bleibt darüber (wie der Wegwerf-Pool heute). Lifetimes unverändert
  (Sweep/TTL) — der Ring begrenzt Bytes, nicht Zeit.
- **Gegenpfad live geprüft:** DELETE gibt den Slot sofort frei; ein Clip,
  der größer ist als der ganze Ring, wird **vor** dem Speichern abgewiesen
  (413 `too_large`) — nie aufnehmen und im selben Atemzug evicten.
- **Isolation in beide Richtungen:** `total_size()` zählt Video-Bytes
  weiter mit, `evict()` zieht `video.total_bytes()` ab (Fast Path ohne
  Manifest-Reads, wenn der Pool inkl. Videos passt) und `_units()` nimmt
  Video-Singles nie als Kandidaten. Bundle-Parts und Dir-Dateien bleiben
  im Wegwerf-Pool (ein Bundle ist eine Einheit, ein Dir ein Namespace).
- **Bewusst unverändert:** das 5-MB-File-Limit. Uploads liegen komplett im
  RAM (`rfile.read`), der Server hat ~1,2 GB frei, nginx steht auf
  `client_max_body_size 6m` — ein höheres Video-Limit ist ein eigener
  Release (Streaming auf Platte + Proxy-Grenze), kein Beifang.
- **Homepage:** Videos zählen in die eigene Zeile „video ring X / Y“ unter
  dem Pool-Meter statt in den 100-MB-Meter (`throway/index.py`).
- **Vertrag + Doku:** HELP-Topic `videos`, `limits`-Zeile, `/api`,
  `contract.limits` (`VIDEO_POOL_BYTES`, `VIDEO_POOL_H`), gen:limits-Zeile
  in API.md, API.md-Abschnitt, README, AGENTS.md (Semantik), CONTEXT.md
  (Begriff **Video-Ring**), CODING_RULES (Pools-Invariante).
- **Tests:** `tests/test_video_ring.py` (10): Isolation beide Richtungen,
  Round Robin (Reads frischen nichts auf), DELETE gibt Slot frei, großer
  Clip nimmt mehrere kleine, Retained überlebt jede Eviction, > Ring → 413
  ohne Speichern, Bundle-Video-Part im Wegwerf-Pool, Homepage-Zähler.
  Suite 386 passed; validate-live 54/54; validate-matrix 29/29;
  validate-gaps 18/18; ruff 0.

## 1.72.1 — 2026-12-11 — CI wieder grün: Lint, validate-matrix, validate-gaps

- **Anlass:** Die CI war seit 1.49.0 bei jedem Push rot (letzter grüner Run
  `d91a046`, 1.45.7): `lint`, `validate-matrix` und `validate-gaps`, drei
  Jobs, deren Scheitern niemandem mehr auffiel. Kein Server-Verhalten ändert
  sich in diesem Release.
- **Lint (ruff, E9+F): 17 → 0.** Unbenutzte Importe (unter anderem `secrets`,
  `threading`, `hmac` in `store.py`), leere f-Strings, zwei ungenutzte
  Variablen. `gen-api-md.py` behält den Seiteneffekt-Import von `store`
  (`# noqa: F401`).
- **validate-matrix (27 → 29):** Dir-Namen nach der 5–32-Zeichen-Regel
  (`matrix-anon`, `matrix-ret`); Roh-Body an einen bestehenden Dir bleibt
  400 („dir add requires multipart“), Roh-Body an `?create=1` ist der
  1.58.1-Fall (200) — beides jetzt je eine Zeile.
- **validate-gaps (16 → 18):** `ttl=` über der anonymen Kappe ist seit den
  Accounts eine 403 mit `hint` statt der stillen Klemmung; die Klemmungen
  (14 d File, Dir-Maximum aus `/api`) werden mit einer Account-Session
  geprüft. Dir-Namen nachgezogen.
- **Test-Hygiene:** `tests/test_assets.py` startete vier Server pro
  Suite-Lauf, ohne sie zu stoppen (Generator statt Fixture) — jetzt ein
  pytest-Fixture; nach der Suite laufen 0 Server-Prozesse.
- **Tests:** Suite 376 passed; validate-live 54/54; validate-matrix 29/29;
  validate-gaps 18/18; ruff 0 (0.1.3 lokal und die aktuelle Version).

## 1.72.0 — 2026-12-11 — Safe-Browsing-Watchdog + ADR 0003 (User-HTML auf eigenem Host)

- **Anlass:** Die Listung von `skale.dev/throway/` am 11.12. (siehe 1.71.0)
  blieb unbemerkt, bis ein Browser rot zeigte. Es gab keinen Signalweg
  für „mein Host steht auf Googles Liste“.
- **Neues Querschnitts-Modul `throway/safebrowse.py`:** ein Daemon-Thread
  prüft den eigenen Host (erster Lauf 120 s nach dem Start, dann alle 6 h;
  `THROWAWAY_SB_INITIAL` / `_INTERVAL`, `THROWAWAY_SB_WATCH=0` schaltet aus).
  Quelle ist die offizielle Lookup API v4 (`THROWAWAY_SB_API_KEY`), sonst
  der Transparency Report (undokumentiert; steht als „unofficial“ in
  `/api`). `GET /api` → `safe_browsing` mit `status` (`clear` | `listed` |
  `unknown`), `source`, `checked_at`, `detail`. Ein fehlgeschlagener Lookup
  ist `unknown`, nie `clear`. Beim Wechsel auf `listed` genau eine Mail an
  `THROWAWAY_OPERATOR_EMAIL` (sofern SMTP konfiguriert); ein Fehler beim
  Mailen steht als `alert_error` im Block. Help-Topic `safebrowsing`.
- **ADR 0003** (`docs/adr/0003-user-content-auf-eigenem-host.md`): User-HTML
  auf eigenem Host — Status quo, Subdomain oder Zweitdomain, Empfehlung
  Zweitdomain; Entscheidung offen (Issue `user-content-hostname`).
- **Doku:** AGENTS.md, API.md, README, CONTEXT.
- **Tests:** 376 passed (`test_safebrowse.py` +7: Antwortformate beider
  Quellen, Lookup-Fehler → unknown, Mail nur am Wechsel, Mailfehler
  sichtbar, Fake-Endpunkt im echten Server, standardmäßig stumm). Der Test
  mit dem echten Antwortformat fand einen Indexfehler im Parser, der auf
  Live dauerhaft `clear` gemeldet hätte. conftest startet den Watchdog in
  Tests nicht. validate-live 54/54.

## 1.71.0 — 2026-12-11 — HTML rendert nur mit Identität (anonymes HTML ist ein Download)

- **Anlass:** Safe-Browsing-Listung von `skale.dev/throway/` am 11.12. nach
  einem fremden Quishing-Upload (siehe 1.69.2, 1.70.0). Der Guard von 1.70.0
  erkennt Formulare, Passwortfelder und Redirects — eine reine QR-Seite
  nicht. Die Liste hängt am Auslieferungsort, nicht am Muster: Darum
  rendert HTML ab jetzt nur noch mit Identität.
- **Konzept `renderable`** (Manifest-Flag, `throway/guard.py`): jede Erzeugung
  und jeder Write mit Retain-Token oder Account-Session setzt das Flag
  („identity implies renderable“, das Gegenstück zu „write implies
  retention“) — bei Dirs am Dir, für alle seine Dateien. Anonyme
  Schreibweisen entfernen es nie. Servergenerierte Dokumente (`?link=1`)
  tragen es immer.
- **Auslieferung:** ohne Flag ist HTML ein Download
  (`Content-Disposition: attachment`): Einzeldatei, Bundle-`index.html`
  (nicht renderbarer Bundle-Root = Zip für alle), Dir-Datei und
  Dir-`index.html` (nicht renderbarer Dir-Root = Listing). Crawler bekommen
  dann keine OG-Card. Non-HTML bleibt inline.
- **Flip:** `POST /<id>?render=1` (File, Bundle) und `POST /d/<key>?render=1`
  (Dir) mit Token oder Session, idempotent; ohne Identität 401.
- **Vertrag:** Antworten tragen `renderable` (effektiv: was die URL jetzt
  tut); anonymes HTML zusätzlich `render_hint`. `/api` nennt
  `html_render_auth` und den Endpunkt `render_flip`; neues Help-Topic
  `rendering`.
- **Operator-Schalter:** `THROWAWAY_HTML_RENDER_AUTH=0` stellt das alte
  Verhalten wieder her (Header, Guard und Interstitial bleiben aktiv). Auf
  lubu ist das Gate mit dem Deploy von 1.71.0 **aus**, bis visualize den
  Token beim Share mitschickt (Issue html-render-identitaet) — bestehende
  geteilte Seiten rendern weiter. Aktivieren: Drop-in `render-gate.conf`
  entfernen, Restart.
- **Doku:** AGENTS.md, API.md, README, CONTEXT (Begriff Renderable).
- **Tests:** 369 passed (`test_render_gate.py` +14: anonym, Token, Session,
  Write-implies, Flip, Bundle, Dir, Share, Link-Doc, Crawler, Gate aus,
  `/api` + Help). Fünf Alttests luden anonym HTML als Seite hoch und
  laden jetzt mit Token: `test_guard` (CSP), `test_og` ×3 (OG-Card),
  `test_store::test_dir_index_landing`. validate-live 54/54 (+4, kennt den
  Schalter).

## 1.70.0 — 2026-12-11 — security-guard: CSP-Sandbox, nosniff, Phishing-HTML-Guard & Link-Interstitial

- **Anlass:** Quishing-Missbrauch über `skale.dev/throway/` (Google-Safe-
  Browsing-Meldung) + fehlende Origin-Isolation zwischen User-HTML und
  `skale.dev`.
- **Neues Modul `throway/guard.py`:**
  - **`X-Content-Type-Options: nosniff`** auf jeder Antwort (`Handler.end_headers`),
    **`Referrer-Policy: no-referrer`** auf allen User-Dateien.
  - **`Content-Security-Policy`:**
    - Einzel-HTML & Bundles (`/<id>`): `sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox; form-action 'none'; frame-ancestors 'none'` — opake `null`-Origin (kein Zugriff auf `skale.dev`-Cookies/`localStorage`), keine Form-Submits, kein Framing; interaktive Seiten (`visualize`) funktionieren weiter.
    - Dir-HTML (`/d/<key>/<file>`): `form-action 'self'; frame-ancestors 'self'` (hält `comments.js` funktionsfähig, blockt externe Phishing-Forms).
    - SVG (`image/svg+xml`, `application/svg+xml`): `default-src 'none'; style-src 'unsafe-inline'; sandbox` (kein SVG-XSS).
  - **Anonymer HTML-Phishing-Guard (`check_html_abuse`, `THROWAWAY_HTML_GUARD=1`):**
    blockt anonyme HTML-Uploads/Edits (Single, Bundle, Dir, PUT/PATCH) mit
    `403 forbidden` bei eindeutigen Phishing-/Quishing-Mustern (`type=password`,
    externe `<form action="https?://">`, externes `<meta http-equiv="refresh">`,
    obfuskierte `atob`/`unescape`-Redirects/Eval, winzige JS-Redirects ≤4 KB).
    Angemeldete Accounts & Retain-Token bleiben frei.
  - **`?link=1` Click-Through-Interstitial (`link_doc`):** kein automatisches
    `<meta http-equiv="refresh">` (Open Redirector beseitigt), stattdessen
    explizite Zielvorschau mit Bestätigungs-Link (`rel="noopener noreferrer"`).
- **Tests:** 355 passed (`test_guard.py` +10: Header je Scope, SVG-Sandbox,
  Phishing-Payloads via POST/PUT/PATCH/Dir, Clean-HTML/Plain-Text erlaubt,
  Auth-Bypass, Link-Interstitial).

## 1.69.2 — 2026-12-11 — noindex: User-Seiten niemals indexieren (X-Robots-Tag)

- **Anlass:** Google-Safe-Browsing-Meldung auf einem extern hochgeladenen
  Einzel-Objekt (`/throway/7b7408c0cdc96b37`, inzwischen abgelaufen/404).
  Hauptseiten (`/`, `/help`, `/api`, `/write_for_agents`, `/assets/*`)
  bleiben indexierbar; Nutzer-Inhalte dürfen niemals im Suchindex landen.
- **Änderung:** `Handler` sendet zentral in `end_headers()` auf jeder
  Antwort außerhalb der expliziten Hauptseiten-Allowlist (`_is_indexable()`)
  `X-Robots-Tag: noindex, nofollow` — deckt Einzeldateien (Browser,
  Agenten und Crawler-Variante), Bundles, Dirs + Dir-Dateien, Pics-
  Galerien/Bilder, Query-Varianten und alle Nicht-200-Antworten (404 etc.)
  lückenlos ab.
- **Tests:** 345 passed (`test_noindex.py` +3: Hauptseiten bleiben
  indexierbar, Uploads/Bundles/Dirs/Pics/Queries/404 tragen
  `X-Robots-Tag: noindex, nofollow`; `test_index.py` sichert ab, dass die
  Homepage kein `noindex` trägt).

## 1.69.1 — 2026-12-11 — validate-live: der Hammer-Check prüft wieder (zwei Monate hohl)

- **Befund:** `check_parallel_hammer` las `d.get("dir")` auf dem Rückgabe-
  wert von `req` — das sind bytes, kein JSON. Alle 8 Threads warfen
  `AttributeError`, `dirflags` blieb leer, `all([])` ist `True`: „alle 200
  UND dir-Antwort“ prüfte seit `de11b20` (2.10.) nur „alle 200“ — bei exit 0
  und 8 Tracebacks auf stderr. Jedes „validate-live 50/50“ seit Oktober war
  an dieser Stelle ungeprüft. Gefunden beim `--base`-Lauf nach dem
  1.69.0-Deploy (Server-Seite dort: 8× 200, 8/8 Files — passt).
- **Fix:** `jreq` statt `req`, strikt `len(dirflags) == 8`, FAIL-Detail mit
  `codes`/`dirflags`. Kein Server-Code angefasst.
- **CODING_RULES:** „Vakuum-Checks in Threads“ (Tests) + Gate-Zeile „green +
  stderr leer“.
- **Tests:** Suite 342 passed; validate-live 50/50, stderr 0 Zeilen.
- Hinweis: `--base` ist erst nach dem Deploy von 1.69.1 wieder ganz grün
  (erster Check vergleicht die live-Version).

## 1.69.0 — 2026-12-10 — Comments: der Client als Modul (ein `<script>`-Tag)

1.66.0 brachte den Datenvertrag; der Client lebte inline in jeder
visualize-Seite (45 KB pro Upload, in ein Skill eingebaut). Jetzt liefert
throway ihn selbst aus — Kommentieren ist eine Zeile:

```html
<script src="/throway/assets/comments.js" defer></script>
```

- **`/assets/comments.js` + `/assets/comments.css`** (`throway/static/`,
  Whitelist wie die Homepage-Assets, `Cache-Control: max-age=300`). Das
  Script leitet den Endpunkt aus der Seitenadresse ab (`/d/<key>/…`), lädt
  sein Stylesheet selbst und baut die UI erst, wenn es da ist (kein
  ungestylter Blitz). Außerhalb eines Dirs tut es nichts; ein Tag im
  `<head>` ohne `defer` wartet auf `DOMContentLoaded`; ein zweites Tag ist
  ein No-op.
- **UX vereinfacht** (Nutzer-Feedback, Muster Figma / Vercel Comments): der
  **Cursor ist der Marker** (Pin, Spitze = Ort — kein mitlaufendes Plus
  neben dem Zeiger), **Klick = Pin + kleiner Composer direkt am Pin**,
  **Enter sendet** (Shift+Enter = Umbruch, Esc verwirft), **kein
  Namensfeld** — ein Name ist Opt-in hinter einem Knopf im Listenkopf. Das
  Dock ist nur noch die Liste. Ziehen = Rahmen bleibt.
- **Stabile Block-Ids:** Blöcke ohne `data-cmt` bekamen ihre Id erst beim
  Klick — nach einem Reload fand der Pin seinen Block nicht mehr (drei von
  vier Kommentaren im ersten Nutzertest). Die Id wird jetzt allein aus der
  Seite abgeleitet (Element-Id → Überschrift des Blocks → Tag + Position,
  nummeriert in Dokumentreihenfolge); `page` löst wieder auf. Die Zahl auf
  einem Pin ist immer die Listennummer (mehrere am selben Ziel: `2+`).
- **Doku:** `/help/comments` (Abschnitt THE CLIENT), API.md, README.
- **Tests:** 342 passed (`test_assets.py` +2: Auslieferung, Hilfe nennt das
  Tag); validate-live 50/50; Browser-Flow (rodney, echtes Chrome gegen den
  echten `store.py`, 26 Schritte: Klick → Popover → Enter → Pin, Rahmen,
  Zitat, Done, Esc, unmarkierter Block übersteht den Reload).

## 1.68.0 — 2026-12-10 — Slug-IDs: kuratiert (adjektiv-ort-tier) und Opt-in für Agents

SOTA-Check zu 1.67.0 (ADR 0002): Docker, Netlify, Glitch friendly-words,
Ubuntu/petname, magic-wormhole, hrid — drei Takeaways: (1) kuratierte
Listen mit grammatischem Sinn statt Wörterbuch, (2) drei Wörter ohne
Suffix reichen bei kurzlebigen Objekten, Kollision → neu würfeln,
(3) lesbar = wenig Entropie → Rate-Limit als Wächter und **Opt-in für
die API**. 1.67.0 erfüllte nur (2) — und produzierte `stock-uni-cuts`
und `levitra`.

- **Kuratiert statt Wörterbuch:** `throway/slugid.py` hält drei
  Hand-Listen im Code — ADJECTIVES (417) × SCENES (280: Orte, Gewächse,
  Tageszeit, Wetter) × ANIMALS (464) → `luminous-steppe-ostrich`,
  `breezy-garden-quokka`. Kopf immer Tier, Mitte immer Natur, Adjektiv
  positiv/neutral; Pairings sind kindersicher von Konstruktion her
  (Denylist + Self-Check beim Import nur als Wächter). Kein Datenfile
  mehr — `slugwords.txt` und `gen-slugwords.py` sind raus; neu
  `scripts/check-slugwords.py` (Format, Disjunktheit, Denylist,
  optionales Wörterbuch, Entropie-Bericht).
- **Opt-in für Agents:** Browser-Uploads (UA-Heuristik) bekommen Slugs
  per Default, Agents hex-16 — `?slug=1` schaltet um, `?slug=0` zurück,
  ungültiger Wert → 400. Gilt für Files, Bundles, unbenannte Dirs,
  unbenannte Galleries und Pic-IDs; benannte Dirs/Galleries bleiben
  Namen (`generated=` am Aufrufer — ein Name wie „swift-river-otter"
  bleibt Name, Listing-Titel und create-or-get).
- **Entropie, ehrlich:** 54 M ≈ 2^25,7 (petname ≈ 2^26). Wächter ist
  das Rate-Limit an allen Methoden (100 req/min/IP): ein Scanner an der
  Grenze rät 6000 IDs/h, Treffer ≈ Live-Objekte/54 M × 6000 — bei 1000
  Live-Objekten ~0,1 pro Stunde und IP. Wer Schutz meint, nimmt
  `?write=1` oder Retention, nicht eine URL.
- **Erkennung über alle Generationen:** `is_slug` = jedes
  wort-wort-wort (3–11 Buchstaben) — hex-16, 1.67.0-Wörterbuch-Slugs
  und 1.68.0-Slugs bleiben addressierbar, bis die Objekte ablaufen
  (≤ 14 d). pics `_ID` auf 3–11 nachgezogen (der Test fing die Naht:
  `hummingbird` wäre durchs Gate gefallen).
- **Doku:** ADR 0002 (SOTA-Tabelle, Optionen, Konsequenzen), /api
  (`[&slug=1]` an upload/upload_bundle/create_dir, ID-Regel in den
  Notes), `/help/files`, `/help/dirs`, `/help/pics`, API.md, README,
  AGENTS.md (Semantik-Regel), CONTEXT.md, PRD.md.

Tests: 17 (tests/test_slugid.py, neu geschrieben) — Listen-Invarianten
und Denylist, Adressraum, beide Generatoren, Kollision/Fallback,
Erkennung über drei ID-Generationen, HTTP für alle fünf Objektarten in
beiden Modi, Override, 400, name-first. Suite 340 passed; validate-live
50/50.

---

## 1.67.0 — 2026-12-10 — Slug-IDs: sprechende URLs (slug-slug-slug statt hex)

Öffentliche Objekt-IDs sind jetzt drei verschiedene Wörter aus einer
kuratierten 4096-Wortliste, `-`-gejoined („sight-marco-rugby") — lesbare,
teilbare URLs wie in SOTA-Apps (Heroku, GitHub-Vorschläge, Vercel). Vorher:
16-stelliges Hex (`secrets.token_hex(8)`).

- **Neu:** `throway/slugid.py` (reine Mechanik: Wordlist + Generator +
  Muster-Erkennung; importiert nichts aus dem Paket) + `slugwords.txt`
  (versioniert; deterministisch generiert via
  `scripts/gen-slugwords.py`: google-10000-english no-swears, Filter
  `^[a-z]{3,7}$`, eigene Profanity-Denylist, Seed 42).
- **Umgestellt:** Single-Files, Bundles, unbenannte Dirs, unbenannte
  Pics-Galleries und Pic-IDs. Unverändert (Geheimnisse bzw. keine URL-
  Objekte): write-/gallery-admin-/retain-/session-token, ETag,
  comment-cids, benannte Dir-/Gallery-Namen (User-Wahl).
- **Kollisionen:** `new_id(exists=)` prüft gegen den jeweiligen Storage-
  Namespace und retryt; nach 64 Versuchen Fallback auf hex — die
  Generierung scheitert nie hart. 3 distinct Wörter (~36 bit statt 64) —
  derselbe Trade-off wie alle Slug-Apps, dokumentiert im Modul.
- **Legacy:** hex-16-IDs bleiben gültig (`is_opaque_id` = hex-16 ODER
  slug); Bestandsobjekte laufen regulär ab (bis 14 d).
- **Name-first (`dirs.create`):** create-or-get entscheidet der Aufrufer
  (`generated=`), nicht das Muster — ein *benannter* Dir wie
  „swift-river-otter" behält Namens-Semantik, Listing-Titel und
  create-or-get; ein generierter Key greift nie auf einen fremden Dir zu.
- **pics:** `_HEX` → `_ID` (slug | legacy hex) an allen pid-Stellen
  (serve, like, moderate, listing, stars, warmup) — Pfad-Safety bleibt
  (nur `[a-z-]`/`[0-9a-f]`, kein Traversal); comment-cids bleiben hex.

Tests: 13 neue (tests/test_slugid.py) — Wordlist-Invarianten,
Format/Uniqueness/Retry/Fallback, HTTP für alle 5 Objektarten, name-first,
Legacy-Hex-Akzeptanz. Suite 336 passed.

---

## 1.66.0 — 2026-12-10 — Comments: element-gebundene Kommentare pro Dir

Eine geteilte Seite auf throway (Review-Doc, Spec, visualize-Seite) lässt
sich im Browser kommentieren — gepinnt an einen Block — und ein Agent liest
die Kommentare als Daten zurück und baut die Seite an Ort und Stelle um.
Jeder Kommentar trägt ein `target` (CSS-Selector „#kpi-uptime" oder freier
Anker), das der Client zu einem Pin auflöst. Vorher blieb dafür nur
Fließtext (giscus/utterances) oder ein zweiter Server + DB (Waline/Isso) —
kein Weg, ein `target` als Datenfeld agent-lesbar abzulegen.

- **Routen:** `GET`/`POST /d/<key>/comments`,
  `PATCH`/`DELETE /d/<key>/comments/<id>` (`status: open|done` = ack /
  reopen). `PUT …/comments` → 405 (Kommentare entstehen per POST).
- **Storage:** Kommentare leben im Dir-Manifest, nicht als Datei — nie im
  Listing, reisen mit dem Dir (Expiry, Retention, Delete), in
  `GET /d/<key>` als `comments_total` / `comments_open` gezählt; ein
  Kommentar schiebt die Dir-Lebenszeit wie ein Edit und wird in der Dir-
  History geloggt (`action: comment`).
- **Wer darf schreiben:** `POST` offen für jeden mit der URL — auch auf
  Write-Token-Dirs (das Token schützt die Dateien, nicht die Kommentare;
  retained ohne `open` braucht das Retain-Token). `PATCH`/`DELETE` folgen
  den Write-Token-Regeln des Dirs.
- **Concurrency:** starker `ETag` über die Liste; `If-None-Match` → 304;
  `POST` mit `If-Match` → 412 + `current_etag`, wenn zwischendurch jemand
  kommentiert hat.
- **Limits** (`THROWAWAY_COMMENT_*`): Text ≤ 2000 Zeichen, Author ≤ 40,
  ≤ 200 pro Dir, 20 s Cooldown pro IP + Dir (429 + `Retry-After`; 0 = aus).
- **Text ist unveränderlich** — ändern heißt löschen und neu kommentieren.
- **Neu:** `throway/comments.py` (Querschnitts-Modul nach der retain.py-
  Regel: Dispatcher-Touchpoints in store.py, Konzeptlogik im Modul; kein
  eigener Namespace, kein eigener Pool), `/help/comments`, `/api`-Einträge
  (`ns: core`), `protos/comments/demo.html`.
- **Client** (visualize-Skill: Pin-Dock, `visualize comments <file>`)
  folgt als zweites Issue.

Tests: 24 neue (tests/test_comments.py) — CRUD über HTTP, Limits (400),
404 auf fehlendem Dir, Write-Token-Semantik, ETag-412, Cooldown-429,
Delete-Pfad im selben Commit.

---

## 1.65.0 — 2026-12-09 — Der Editor: Toolbar, Zeilen, Draft, Preview, Konflikt-Vergleich, Create & Rename

Editor-Review (Screenshots + Vision): „Textarea mit Save" — Mobile-Buttons
unter der Tastatur, kein Draft (Reload = Verlust), Tab sprang raus, keine
Preview, 412 nur als Text. Dazu der User-Befund „immer ein Leave-site-
Fenster": der beforeunload-Wächter ist entfernt — der Draft-Autosave macht
ihn überflüssig.

- **Layout:** sticky Toolbar oben (mobile erreichbar), Textarea füllt den
  Viewport (`100dvh`) mit innerem Scroll, Zeilennummern-Gutter, Statuszeile
  (L/C · Wörter · Bytes · unsaved/draft restored/saved).
- **Draft-Autosave** (localStorage, pro URL): Reload/Absturz verliert nichts;
  „draft restored — Save to keep it, or discard"; nach Save weg. Keine
  beforeunload-/confirm-Dialogs mehr.
- **Tasten:** Tab = 2 Leerzeichen (Shift+Tab verlässt), ⌘/Ctrl+S dokumentweit.
- **Markdown-Preview** (nur .md): Pane rechts, `POST /render` (gedebounced
  1,5 s — Rate-Limit schonen), Split-View.
- **Konflikt (412):** die aktuelle Server-Version erscheint read-only zum
  Vergleichen — „Overwrite anyway" ( gezielt mit `current_etag`) oder
  „Reload". Save lässt dich im Editor (kein Redirect mehr).
- **Format-Buttons** (Desktop): B/I/Liste/Code/Link umwickeln die Auswahl;
  Fullscreen, A−/A+.
- **Dir-Seite:** „new file" (Editor im Create-Modus — `?edit=1` auf eine
  fehlende Datei; der erste Save ist ein create-on-PUT 201) und „rename"
  je Datei (`POST ?rename=`).
- Tests: `test_editor_ui.py` (4). Suite 299. Browser-Flows: 13/13 neu
  (Draft, Tab, Preview, Konflikt, Create, Rename, Mobile) + 34/34 Regression.

## 1.64.0 — 2026-12-09 — Edit-Vertrag: create-on-PUT, prepend, rename, Single-File-History, POST /render

Editor-Review (live gegen 1.63.0): der Schreib-Vertrag hatte drei Löcher —
`PUT /d/<key>/new.txt` → 404 (neue Datei nur per Multipart), kein Rename,
keine History für Einzeldateien (`GET /<id>/history` lieferte die Datei
selbst); `?mode=prepend` wurde still ignoriert; kein Render-Endpunkt.

- **Create-on-PUT:** PUT auf eine fehlende Dir-Datei legt sie an → 201 +
  Location + ETag (Typ aus Content-Type oder Name); If-Match auf eine
  fehlende Datei → 412; PATCH auf eine fehlende → 404 (RFC 9110).
- **Prepend:** `PATCH …?mode=prepend` stellt den Text oben an (Default
  append) — Dir-Dateien wie Einzeldateien.
- **Rename:** `POST /d/<key>/<file>?rename=<new>` (Meta, Disk, History;
  Kollision → 400, Name-Guard) und `POST /<id>?name=<new>`.
- **History für Einzeldateien:** jede PUT/PATCH-Änderung wird geloggt
  (`<id>.history`, Sidecar fällt mit DELETE); `GET /<id>/history` als JSON
  (Agents) und HTML (Browser).
- **`POST /render`:** Markdown → HTML-Fragment mit dem Renderer der .md-
  Seiten (escaped, scheme-guarded), max 256 KB, speichert nichts —
  Editor-Preview und Pipelines.
- **Fail-loud Flags:** unbekannte Query-Flags auf PUT/PATCH → 400 (vorher
  still ignoriert).
- `/api`: `render`, `rename_file`, `rename_dir_file` + Notes; HELP
  `edit`/`dirs` dokumentieren den Vertrag.
- Tests: `test_edit_contract.py` (10, mit Tabellen für Create-Edge-Cases
  und Render-Fälle). Suite 295.

## 1.63.0 — 2026-12-09 — Dark Mode + QR-Code; Deploy-Ritual synchronisiert die Doku

- **Dark Mode** (`prefers-color-scheme: dark`) auf Homepage, Dir-Seite,
  Editor, 404 und Releases: Hartfarben durch Variablen ersetzt
  (`--danger`, `--tab-active`, `--okbg/--okline`; 10× `background:#fff`
  und 4× `#dc2626` in dirs.py/index.css), dunkles `color-scheme` für
  native Controls, Checkboxen per `accent-color` sichtbar. Bewiesen per
  CDP-Media-Emulation (Screenshots Dark/Light, computed styles).
- **QR-Code** im Upload-Ergebnis (Desktop → Handy): qrcodejs vom selben
  CDN wie Dropzone, progressive enhancement; QR rechts, Share-Button links
  in einer Zeile.
- **Gefunden beim Review:** die Anker-Buttons „open"/„edit" im Ergebnis
  waren unsichtbar (`#result a{color:var(--accent)}` schlug `.btn`) — jetzt
  weiß; „delete" dort jetzt als Danger. Das QR-Div war doppelt im DOM.
- **Deploy-Ritual:** `RELEASES.md`, `CODING_RULES.md`, `CONTEXT.md` jetzt
  im rsync (die lubu-`AGENTS.md` verweist auf beide; vorher Wochen alt).
- Housekeeping lubu: stale `.git` (1.15.0, 1,3 MB) + 23 `store.py.bak-*`
  (1,6 MB) aus `/var/www/store` entfernt.
- Tests: `test_dark_and_qr_163` (+1). Suite 285. Regression-Flows 34/34.

## 1.62.0 — 2026-12-09 — Agent-Härte: ETag/If-Match, Account-Token für Scripts, `/api` geschichtet

- **Kein stilles Überschreiben mehr:** jede Datei (`GET`/`HEAD`, Einzeldatei
  wie Dir-Datei) trägt einen starken `ETag` (sha256, 20 hex). `PUT`/`PATCH`
  mit `If-Match: "<etag>"` schreibt nur, wenn der Tag noch stimmt — sonst
  **412 `precondition_failed`** mit `current_etag` im Body (neu lesen,
  mergen, wiederholen). Ohne `If-Match` bleibt last-write-wins (kompatibel);
  `If-Match: *` = existiert; `If-None-Match` auf `GET` → **304**. Der
  Browser-Editor lädt den ETag, schickt `If-Match` und sagt bei 412, dass
  jemand anders die Datei geändert hat. 412 ist im Fehler-Vertrag
  (`/help/errors`, `/api.errors`, zehn Codes).
- **Account-Session-Token für Scripts:** `login`/`verify`/`reset` liefern
  `token` im JSON; Scripts schicken es als `X-Throway-Session` oder
  `Authorization: Bearer` — 14d ohne Cookie-Jar. Ein Session-Token im
  Bearer wird nicht mehr als Retain-Token missverstanden (vorher 401
  „invalid retain token"); `?retain=1` bleibt der übliche 401.
- **A6 — `/api` geschichtet:** jede Route trägt `ns` (`core|pics|account|
  meta`) + `help`-Pointer auf ihr Topic; `namespaces` mit Zählern;
  `GET /api?ns=pics|account|…` filtert (Default weiter: alle). Die zwei
  Wand-Notes (`create_dir` 1024 → 469 Zeichen, `upload` 568 → ~330) tragen
  jetzt `Details: /help/<topic>`.
- Tooling: `validate-live.py` pausiert gegen `--base` bei ~88 Requests/60 s
  (Produktions-Rate-Limit) — der Live-Gegencheck wird deterministisch
  (heute zwei Schein-FAILs durch zwei Läufe in einer Minute).
- Tests: `test_concurrency.py` (8), `test_account_token.py` (5),
  `test_api_ns.py` (7), Contract-Suite auf zehn Codes. Suite: 284 grün.

## 1.61.0 — 2026-12-09 — Polish: Homepage-Taxonomie, Dir-Seite, Editor, 404 (Vision-Review)

Eval „ist das SOTA?" mit Live-Screenshots (Desktop + 390 px) durch den
Vision-Review: Agent-Seite A, Menschen-UX B−. Diese Release schließt die
konkreten Polituren:

- **Homepage:** Tab „Gallery" heißt jetzt „Pics" wie Karte und Nav; Karten
  in Menschensprache (kein „ttl=", „index.html renders inline"); Lede neu;
  Limits-Zeile auf „5 MB · 4 h · free account: 14 d"; Versions-Pill aus dem
  Header in den Footer; „browse galleries" als Block-Link; Dropzone-Copy
  mobil-tauglich („Choose files — or drop them here", Paste-Hint ≤560 px
  ausgeblendet).
- **Dir-Seite:** „edit" brach zu „edi/t" (`li a{overflow-wrap:anywhere}`
  traf die Action-Links) → nowrap; natives File-Input hinter einem „choose
  files"-Button (+ Zähler „2 files chosen"); Delete (Datei + Dir) rot;
  Datei-Icon für Nicht-Bilder.
- **Editor:** „Save" (ersetzt) / „Append to file", ⌘S/Ctrl+S, „unsaved
  changes"-Status, beforeunload-Warnung + Confirm auf „back", Textarea
  wächst mit (`field-sizing: content`).
- **404:** „Link expired or not found" + „how throway works"; der
  technische Hint steht eingeklappt im Agent-Block statt im Menschen-Text.
  Agent-Hint-Zusammenfassung: „For scripts & AI agents — curl commands for
  this page".
- Tests: `test_polish_161` (+1, inkl. node --check), `test_index`-Copy
  angepasst. Suite 264. Browser-Flows: 11/11 neu + 18/18 Regression.

## 1.60.1 — 2026-12-09 — Write-Token im Browser per Header (nicht in der URL); `browser-probe emulate` repariert

- Dir-Seite + Editor: bei write-geschützten Dirs geht das Token mit
  aktivem JS als `X-Throway-Write`-Header (fetch/FormData für Add,
  PUT/PATCH, DELETE) — vorher `?write=` in der URL (Query-Strings landen
  in Logs). `?write=` bleibt der dokumentierte Weg für curl/No-JS; offene
  Dirs nutzen weiter das native Formular (PRG). Der Editor zeigt das
  Token-Feld nur bei geschützten Dirs.
- Tooling: `browser-probe.py emulate` schickte leere Params (metrics nur
  aus `open --emulate` gelesen); außerdem sind Device-Overrides
  session-scoped und über Aufrufgrenzen wirkungslos — jetzt
  `eval/marker --emulate W H` (Override + Auswertung in einer Session).
  Damit ist der offene 1.60.0-Punkt geschlossen: Mobile 390px für
  Dir-Seite, Editor und Homepage (kein Überlauf, 44-px-Ziele).
- Tests: `test_workspace.py` +2 (Header statt URL; Token-Feld nur bei
  geschützten Dirs). Suite 263. Browser-Flows: 8/8 (geschützter Dir) +
  10/10 (Regression 1.60.0).

## 1.60.0 — 2026-12-09 — Workspace: Browser-Flächen zeigen, was die API kann (+ Multipart-Datenverlust-Fix)

Review-Fund B1–B8 (UX-Pass): die Dir-Seite war read-only (0 Buttons),
Textdateien liefen roh, der Browser-404 war 43 Bytes JSON, die History
zeigte „added ? bytes", die Homepage hatte kein No-JS-Fallback, Copy
ohne Feedback, Galerie-Strings deutsch/englisch gemischt.

- **Kritischer Fund beim Bauen — Multipart-Datenverlust:**
  `_parse_multipart` lief immer durch den Fallback (email-Parser ohne
  Content-Type); `rstrip(b"\r\n--")` ist eine ZeichenMENGE und fraß jedes
  `\n`/`\r`/`-` am Dateiende — `hello\n` kam als `hello` an. Bei JEDEM
  Multipart-Upload (Dropzone, curl -F, Bundle, Dir). Unentdeckt, weil die
  Suite-Fixtures nie mit Newline endeten. Fix: exakt ein CRLF vor der
  Boundary entfernen. Beweis: `tests/test_multipart_bytes.py` (11 Fälle,
  single/bundle/dir byte-genau).
- **Dir-Seite = Workspace:** Add-Form als Plain-HTML (funktioniert ohne JS;
  write-geschützte Dirs: Token-Feld → `?write=`), je Datei edit/raw/delete,
  zip/history/copy-link/delete-dir, Ablauf in Ortszeit, „read-only"-
  Erklärung. **PRG:** Browser-Formular (Accept: text/html) → 303 zurück zur
  Dir-Seite; fetch (*/*) und Agenten weiter JSON.
- **`?edit=1`:** Editor-Seite für Text (Browser) — Dir-Dateien und
  Einzeldateien; save = PUT, append = PATCH; Binär → erklaerende Seite;
  Agenten weiterhin roh.
- **HTML-404** für Browser-Navigationen (unbekannt + expiret, über `_gone`);
  fetch und Agenten weiter JSON/Text.
- **Homepage:** No-JS-Fallback-Formular (html.js), Result-Box mit
  open/edit/delete + Ortszeit, Copy-Feedback „copied ✓", Galerie-Strings
  einheitlich englisch.
- **History:** `added_bytes` beim Add loggen (vorher „added ? bytes").
- Tests: `test_workspace.py` (10) + `test_multipart_bytes.py` (11) +
  node --check aller Inline-Scripts. Suite: 262 grün. Browser-Flows:
  `scripts/browser-probe.py` gegen Chrome: **10/10** (Formular-Submit per
  echter Navigation → PRG listet die Datei · Browser-Upload byte-genau (cmp) ·
  Editor save → PUT ersetzt (cmp) · delete-Button → Datei weg · HTML-404 ·
  Homepage No-JS-Fallback). **Offen:** Mobile-390px-Nachweis — die
  Emulation toolingseitig defekt (`browser-probe emulate` fehlt
  deviceScaleFactor, `rodney viewport` wirkungslos); das CSS trägt die
  ≤560px-Regeln (.acts 100 %, btnrow-Spalte).

## 1.59.0 — 2026-12-09 — Affordances: Verträge wahr machen, Account sichtbar, kein Schein-Erfolg, `hint` überall

Review „UX · Agentic · Progressive Discovery" (live gegen 1.58.1, 29
Verläufe): die Discovery-Kette Card → `/api` → `/help` trägt, aber ein
Feature, das die beworbene Nutzung gate-t (Account), war auf jeder
strukturellen Ebene unsichtbar, und Fehler nannten den nächsten Schritt
nur an einer einzigen Stelle.

- **TTL-Wahrheit (A1):** Card, `/api` (upload + create_dir), `/help/files`,
  `/help/dirs`, README, AGENTS.md, Homepage-Text-Tab — anonym ≤4h (Dirs
  7d), registriert ≤14d. Vorher stand „clamped [4h, 14d]" / „max 14d" auf
  den Primärflächen, während anonym `ttl=24h` mit 403 quittiert wird.
- **Account sichtbar (A2):** `auth_register` / `auth_login` / `auth_whoami`
  im `/api`-Spec (vorher 0 Endpunkte), Topic `help/account` (vorher 0
  Treffer im Index), `hint` am TTL-403; `/api` bekommt neben
  `retention_token` einen klaren `retention`-Block.
- **Kein Schein-Erfolg (A3):** nicht-Wurzel-POST ohne Route → 404 + `hint`.
  Vorher fielen `POST /d`, `/api`, `/help`, `/browse`, `/releases`,
  `/write_for_agents`, `/copy_for_agents`, `/assets` in den Raw-Upload
  (200 + Junk-Datei; mit Token: Retained-Orphan). Retro 2026-10-02 hatte
  nur `/d?retain=1` + `/pics` geschlossen.
- **`hint` überall (A4):** Default-Hinweise je Fehlerart (404 „expiriert?",
  401 „Token kam genau einmal", 413 → /help/limits, 507 → Retry-After),
  explizit an Binär-PUT/PATCH, Bundle-403, Write-Token-401; PUT/PATCH auf
  den Dir-Container → **400** statt 404 „not found" (der Dir existiert).
- **Topic-Links (A5):** `Link: rel=help` zeigt auf das Topic des Objekts
  (`/help/files`, `/help/bundles`, `/help/dirs`, `/help/errors`); `/api`
  bleibt an Fehlern als `rel=describedby`.
- Tests: `tests/test_affordances.py` (+14: POST-Guard über alle 8 Namen mit
  Dateibestands-Beweis, TTL-403-Hint, /api-Auth + retention, /help/account,
  Card, Container-400, Write-Token-401, Binär/Bundle, Default-Hints 404/413
  (413 per Roh-Socket), Hint-Tabelle, topic-spezifische Links). Suite: 241 grün.

## 1.58.1 — 2026-12-09 — `?create=1` mit Raw-Body ehrt `?name=` + Content-Type

Review des 1.57.0-Pfads (Live-Probe): ein Raw-Body-Upload über
`POST /d/<dir>?create=1` speicherte die Datei immer unter dem Dir-Namen
und pauschal als `application/octet-stream` — `?name=readme.txt` und
`Content-Type: text/plain` wurden ignoriert, das Ergebnis war
`editable:false`, obwohl der Payload Text war. Jeder andere Upload-Pfad
ehrt `?name=`; ausgerechnet der für Skript-Flows beworbene Pfad nicht.
(`_write_files` rät den Typ aus dem Namen — mit dem endungslosen
Dir-Namen fiel es auf den hart kodierten octet-stream zurück.)

- **Fix** (`store.py`, create=1-Raw-Body): Dateiname = `?name=`
  (Rückfall: Dir-Name, kompatibel), Content-Type wie beim normalen
  Raw-Upload — aus dem Namen geraten bzw. von der Request (Params
  gestrippt, Multipart-artige Typen neutralisiert).
- `/api` (`add_to_dir`), `/help/dirs` (404-TRAP), API.md, README synchron.
- Housekeeping: `scripts/release-check.sh` + `scripts/bumppush-check.sh`
  wieder ausführbar (1.57.0 hatte das Exec-Bit verloren); `.handoff`-
  Symlink entfernt (Ziel `~/code/handoffs` existiert nicht mehr —
  Nachfolger ist `.work` → skaleshare/works/throway).
- Test-Harness: `conftest._free_port()` wählt Ports unterhalb des
  Ephemeral-Bereichs (20000–32000). `bind(:0)` lieferte immer einen
  Ephemeral-Port, den die OS zwischen `close()` und Server-Bind als
  Client-Port einer ausgehenden Verbindung vergibt — EADDRINUSE-Flake
  im 1.58.1-Suite-Lauf (Port 64523, kein zweiter Test-Server darauf).
- Tests: `tests/test_dir404.py` +2 (Raw-Body mit/ohne `?name=`;
  `create=1` auf write-geschütztem Dir ohne Token → 401). Suite: 227 grün.

## 1.58.0 — 2026-10-21 — `writable`-Feld: editable vs writable entwirrt

Agenten-Feedback (Smoke-Test smoke-edit-1792613509): `editable: false` auf
dem Dir-Container lasen Agenten als „Schreibzugriff verweigert" — dabei
sind offene Dirs ohne Token schreibbar (PUT 200, Multipart-Add funktioniert).
`editable` ist eine Content-Frage (Text-Payload → PUT/PATCH), nie eine
Berechtigungsfrage.

- Jede Objekt-Response (File, Bundle, Dir) trägt jetzt `writable`:
  `true` = Writes ohne Token möglich (offene Dirs, Show-Dirs, Files);
  `false` = Write-/Retain-Token nötig bzw. Bundle (immutable).
  `writable: false` heißt nie read-only — Reads sind immer offen.
- HELP `/help/edit` + `/help/dirs` erklären die Trennung explizit
  („FIELDS editable vs writable").
- `/api`-Schemas: `editable`/`writable` mit Bedeutung annotiert.
- API.md + AGENTS.md: Semantik-Abschnitt ergänzt.
- Tests: `tests/test_editable_writable.py` (8 Tests: offener Dir mit
  Schreib-Beweis, write-gate 401, Show-Dir, retained, File, Bundle,
  Help-Texte). Suite: 225 grün.

## 1.57.0 — 2026-10-21 — Fail-louter Dir-404 (hint) + `?create=1` am Dir-Upload

Issue dir-404-hint (ubugrill@klark0): `POST /d/<unbekannt>` quittierte
still mit `404 {"error":"dir not found"}` — ohne Hinweis, wie der Dir
entsteht. Skripte (curl in CI/Agent-Flows) bauten sich daraus Schein-
Erfolgsketten: Fehler-JSON geparst, leere Felder → bogus URL, „geteilt“,
erst der Verifikations-GET zeigte 404.

- **`hint`-Feld im Fehler-Body** (neu an `_err`): der 404 nennt den
  Create-Endpoint (`POST /?dir=1&name=<name>&write=1`), die create=1-
  Alternative und `/help/dirs`.
- **`?create=1` am Upload-POST** (`POST /d/<name>?create=1`): create-or-
  get für Skripte — fehlender benannter Dir wird angelegt, die Dateien
  landen im selben Call. Namensvalidierung wie beim Create-Call;
  Kombination mit `dir=1`, `share=`, `once=1`, `retain=1`, `show=1`
  → 400 (Retro hard-validate: neue Pfad-Flags werden abgewiesen).
- `/help/dirs`: „404 TRAP“-Abschnitt (WRITE PROTECTION) dokumentiert die
  Falle + `?create=1`. API.md + README synchron.
- Tests: `tests/test_dir404.py` (6) — Repro aus dem Issue, create-or-get
  (neu + bestehend), Namens-/Flag-Abweisung, Help-Check. Suite 217 grün.

## 1.56.3 — 2026-10-18 — Popover-Felder füllen die Box (Alignment-Fix)

DOM-Messung (rodney): Popover 320 px, Button 286 px — aber Email-/Pass-
Felder blieben bei intrinsischer Input-Breite (185 px), kein width:100%
im Popover-CSS. Felder füllen jetzt die Box (.pop input width:100%,
.popform als Flex-Spalte mit einheitlichem Gap). Batterie 211.

## 1.56.2 — 2026-10-18 — Popover öffnete von selbst: [hidden]-Guard

Author-`display:flex` auf .pop/.hrow/.popmenu überstimmt das
`hidden`-Attribut (UA-`display:none` verliert gegen Author-Styles) — der
Login-Popover stand dadurch beim Laden immer offen. Global-Fix:
`[hidden]{display:none !important}` in index.css. Batterie 211.

## 1.56.1 — 2026-10-18 — Register/Login als Header-Pill (SOTA-Muster), JS/CSS in Dateien

Konto-UI nach Vercel/Linear/GitHub-Muster: rechts oben ghost „Log in" +
Primary-Pill „Register" → Popover (Email+Passphrase, Modus-Wechsel,
Enter-Bedingienung, ESC/Outside-Close); angemeldet ein Avatar-Chip →
Account-Menü (Mail, 14d-Hinweis, Logout). Die Body-Konto-Box ist weg.
Homepage-JS/CSS nicht mehr inline in index.py, sondern echte Dateien
unter throway/static/, ausgeliefert über /assets/ (Whitelist, Cache-
Control 5 min, ?v=-Busting); MAX_MB reist als data-Attribut. Tests: +2
(Assets), 4 angepasst (Batterie 211).

## 1.56.0 — 2026-10-18 — Email-Registrierung: Lifetime-Stufen 4h/7d → 14d

Blueprint-Anwendung (LOGIN-FLOW.md, Python-Port von aiuis email-reg):
`throway/authreg.py` + `throway/mailer.py` (stdlib, zero-dep bleibt).
Anonym bleibt alles wie vorher — außer `ttl=` über dem Default (4h
Dateien / 7d Dirs) ist jetzt 403 mit Register-Hinweis statt still erlaubt.
Mit kostenloser Email-Registrierung (Verify-Link, 30 min single-use,
Enumeration-safe, Day-Cap 20, Mail-Budget 100/10) : `ttl=` bis 14d und
`PUT /<id>?ttl=` (leerer Body) verlängert Dateien jederzeit. Session als
HttpOnly-Cookie (SHA-256 im Store, 7d). Reset tötet alle Sessions. SMTP
über den Fleet-Hub mail@skale.dev (Drop-in auf lubu); ohne SMTP-Creds
läuft der Mailer dry-run, `/api/auth/config` zeigt `mail_configured`.
Registrierung default **open** — Kill-Switch: `REGISTER_DAILY_MAX=0` /
`REGISTRATION_MODE=closed`. Tests: +14 (Batterie 209).

---

## 1.54.1 — 2026-10-07 — raw=1 beats the card injection

Live-Adversarial-Pass (22 Checks) fand einen echten Bug: `?raw=1` — der
dokumentierte Byte-exact-Escape — bekam als text/html trotzdem die
og:-Injektion. Raw-Semantik gewinnt jetzt immer; Crawler + raw=1
bekommen die Upload-Bytes unverändert. (Zwei weitere Livetest-FAILs
waren Test-Artefakte: Vary wird gesendet — nginx senkt Header auf
kleinbuchstaben, der Test griff nur die erste vary-Zeile — und der
Dir-File-Upload brauchte Multipart statt Raw-Body.)

- `_serve_file`: Crawler-Branch übersprungen bei `raw=1`.
- Test: `test_html_raw_escape_beats_crawler` (Twitterbot + raw=1 →
  byte-identisch, keine og:-Tags).

---

## 1.54.0 — 2026-10-07 — Social preview cards (og/twitter)

Geteilte throway-Links zeigten auf X/Twitter nur einen kahlen Link: nur
die Homepage trug og:-Tags, die tatsächlich geteilten Objekte (HTML-
Dateien, gerenderte Markdown-Docs, Dirs, Bundle-Index) keine — live
verifiziert mit Twitterbot-UA gegen eine Dir-HTML (0 og:-Tags).

- `throway/og.py` (neu): escaped og:*/twitter:*-Snippet, Crawler-UA-
  Erkennung (Twitterbot, facebookexternalhit, Slackbot, Discordbot,
  WhatsApp, Telegram, LinkedIn), has_card/inject, page_title/
  page_description-Extraktion, md_brief (Erstabsatz-Beschreibung für
  Docs), canonical-URL-Helper. og:image = Brand-Karte 1200×630
  (THROWAWAY_OG_IMAGE überschreibbar), twitter:card summary_large_image.
- `_serve_file`: text/html + Crawler-UA → Meta in `<head>` injiziert;
  og:title/og:description aus eigenem `<title>`/`<meta description>`
  des Uploads; eigene og:/twitter:-Tags im Upload gewinnen. Browser/
  Agents byte-identisch (cmp-Beweis im Test). Crawler-Variante sendet
  `Vary: User-Agent`.
- `_serve_bundle_index`: gleiche Crawler-Injektion neben dem bestehenden
  `<base>`-Injekt; Vary: User-Agent jetzt immer (Agents bekommen zip).
- `mdrender.render(og=…)`: Doc-Seiten tragen og:title (erste H1 oder
  Dateiname) + og:description (erster Prosa-Absatz via md_brief).
- `dirs.listing`: Dir-Seiten tragen og:title „Dir <name>“, File-Count-
  Beschreibung, og:url.
- Pics-Galerien bewusst zurückgestellt (eigener Namespace, eigener
  Follow-up).
- Tests: `tests/test_og.py` — Unit (Escaping, Injektion, Extraktion,
  md_brief, canonical) + Verhalten (Byte-Identität Browser, Crawler-
  Karte, Own-Card-Präzedenz, MD-Karte, Bundle-Index, Dir-Seite +
  Dir-Datei).

---

## 1.53.5 — 2026-10-05

### Retro 1.53.4: Guardrail gegen rohe Error-Sends + Rest-Konvertierung

Der 1.53.4-Fix inventarisierte mit `kit.send(...)` — und ließ 7
`self._send(...)`-Varianten in store.py + 1 err-Tupel in pics.py liegen
(live bewiesen ohne `code`: no-file-part, url-must-start-with,
blocked-host, no-valid-parts, comment-errors). Jetzt konvertiert — und
die Bugklasse mechanisch gesperrt:

- **`test_no_raw_error_sends_anywhere`** (tests/test_error_codes.py):
  scannt store.py + throway/*.py auf `json.dumps({"error"` außerhalb
  von `_err`/`kit.err` — rohe Sends fallen beim Commit, nicht erst im
  adversarialen Live-Pass. Der Test hätte alle 36 Original-Stellen
  UND die 7 Reste gefangen.
- **`patch.py apply()` ist idempotent**: ist `new` bereits im Source
  (Mid-Lauf-Abbruch), wird das Edit übersprungen statt mit „Anker
  kommt 0x vor" zu scheitern — Re-Runs setzen fort.
- CODING_RULES.md: Multi-Site-Renames in Tests ebenfalls über
  `patch.py` (`str.replace` kollidiert still bei Präfix-Ankern —
  `name=ovr` traf `name=ovrx`).

Suite 177 grün (13 in test_error_codes).

## 1.53.4 — 2026-10-05

### Error-Code-Disziplin: jede Fehler-JSON trägt `code`

Live-Validierung der progressive discoverability (adversarialer Pass)
fand drei Verletzungen des eigenen Vertrags („Every error response is
JSON with an `error` message and a stable `code`" — /help/errors):

1. **~35 rohe Fehler-Sends ohne `code`-Feld** in dirs.py, pics.py,
   retain.py und store.py (Tupel-Übergaben, rohe `kit.send` statt
   `kit.err`). Live bewiesen: `400 invalid share name`, `401 retain
   token required` — beides ohne `code`. Alle auf `kit.err()`/`_err()`
   umgestellt bzw. um das `code`-Feld ergänzt.
2. **PUT/PATCH auf ein existierendes Bundle → 404 statt 403**: das
   Bundle existiert (GET → 200), nur der Edit ist nicht erlaubt. Ein
   Agent hätte auf eine falsche ID geschlossen. Jetzt 403 `forbidden`,
   „bundles are immutable snapshots".
3. **Stille Akzeptanz invalider Inputs**: `?dir=1&name=ab` (2 statt
   dokumentierte 5–32 Zeichen) erstellte anstandslos einen Dir;
   `?ttl=xyz` wurde still ignoriert. Jetzt 400 `bad_request` mit
   `code` — die dokumentierten Validierungsregeln gelten wirklich.

Dazu: pics-404s (gallery not found, unbekannte Pfade) und der
unknown-help-topic-404 sind jetzt JSON mit `code` statt text/plain
bzw. naked error. Test-Fix: fünf Test-Dir-Namen waren selbst
zu kurz (norm, okd, ckd, ovr, ovrx) und bauten auf dem stillen
Durchwinken auf — jetzt ≥5 Zeichen. 12 neue Tests
(tests/test_error_codes.py), Suite 176 grün.

## 1.53.3 — 2026-10-04

### 413-Meldungen aus der Konfiguration statt hartkodiert

„too large (max 5MB)" stand an **sieben Stellen** hartkodiert in store.py
(5× Früh-/Spätcheck im Upload/Edit-Pfad, 1× Import-Fehlermeldung, 1×
„bundle too large (pool max 100MB)") — dieselbe Drift-Klasse, die 1.53.0
für die /api-Notes fixte, in den Response-Bodies übersehen. Fund bei der
Issue-#1-Verifikation. Steigt `THROWAWAY_MAX_FILE_BYTES` per Env, logten
die Meldungen falsch. Jetzt: aus `MAX_FILE` bzw. `THROW_POOL_SIZE`
berechnet. (pics.py war bereits korrekt: `_fmt(PICS_MAX_FILE)`.)

Neu: `tests/test_413_message.py` (3 Tests) — Env-Max 2MB vs Default 5MB,
beide Wege gedeckt: Frühcheck per Raw-Socket (der Server antwortet 413,
ohne den Body zu lesen — dokumentiert nebenbei das Nicht-Drain-Verhalten
des Files-Pfads, das pics seit 1.20 beherrscht) und Post-read via PATCH.

Tests: **164 passed** (161 unverändert + 3 neue) · validate 28/16/50 PASS.

---

## 1.53.2 — 2026-10-04

### Doc-Wahrheit: Whole-Dir-Delete auf offenen Dirs ist offen

AGENTS.md behauptete „Whole-dir **delete always** needs the dir's token —
even on open dirs". Der Code (`dirs.py delete`) gatest nur `write=1`-Dirs
(`_write_guard`) und retained Dirs (Retain-Token) — offene Dirs sind per
`DELETE /d/<key>` frei löschbar, `rmtree` ohne jedes Token. Bewiesen durch
Session 01a0fc8a (Token-loser DELETE auf Produktion → 200) beim Aufräumen
ihres `throway-version-drift`-Dirs.

Kein Verhaltenschange — die Doku auf die Code-Wahrheit gebracht:

- **AGENTS.md**: Satz korrigiert — Token-Pflicht gilt für write-geschützte
  und retained Dirs; offene Dirs sind offen löschbar („use &write=1 to
  protect"). Die AGENTS.md-Kopie liegt auch im Deploy-Root als
  Agent-Kontext — ein Agent, der der alten Aussage glaubte, verließ sich
  auf einen Schutz, der nicht existierte.
- **/help/dirs** (dirs.py-Topic): Warnzeile an der DELETE-Zeile —
  „open dirs: anyone with the URL can do this — protect with &write=1;
  retained dirs need the retain token".

Tests: 161 passed unverändert · validate 28/16/50 PASS.

---

## 1.53.1 — 2026-10-04

### Retro-Guards: die Session-Lehren der Review-Woche als Checks

Kein Verhaltenschange — fünf Fundgebungen aus den Releases 1.49.0–1.53.0,
jede verifiziert, jede jetzt mechanisch bewacht oder aufgeschrieben:

- **Atomic-Write-Guard verschärft**: die alte Regex sah die with-Block-Form
  (`with open(..) as f: json.dump(..)`) nicht — genau so blieben pics
  `save_meta`/`save_gallery` monatelang nicht-atomar unentdeckt (1.52.0-
  Fund). Seit 1.52.0 gehen ALLE JSON-Writes durch `throway/storage.py`,
  also die enge Regel: `json.dump` existiert nur noch dort. Negativ getestet
  (die with-Block-Form failt jetzt rot).
- **conftest-Session-Root**: In-process-Importe von store.py crashen ohne
  `THROWAWAY_ROOT` auf Dev-Maschinen (OSError read-only /srv, passiert im
  1.53.0-Fidelity-Loop) — conftest setzt jetzt einen Tempdir-Default;
  Subprocess-Tests überschreiben explizit.
- **CONTEXT.md-Pointer in AGENTS.md**: die Architektur-Karte (Namespace/Kit/
  storage/Homepage-Begriffe) war über kein Steering-Dokument erreichbar.
- **CJK-Glitch-Guard**: LLM-Glitch-Klasse in deutscher Agent-Prosa
  („ Leser“ statt „Leser“, 1.52.0 von Hand gefangen) — release-check fängt
  CJK/Hangul in CONTEXT/RELEASES/AGENTS/API jetzt deterministisch. Negativ
  getestet.
- **Beweis-Pflicht je Änderungsklasse** in CODING_RULES.md (Review-Standard):
  verhaltensidentisch → Byte-Diff · Renn-Fix → Konkurrenz-Test N×M exakt ·
  Extraktion → Suite unverändert (+ Naht-Alarm) · Renderer → Fidelitäts-
  Beweis. Die Protokolle aus 1.49–1.53, einmal aufgeschrieben.

---

## 1.53.0 — 2026-10-04

### Contract als Daten — der Slice (Architektur-Review, Kandidat 5)

`throway/contract.py`: die dünnen Wahrheiten haben jetzt ein Home und
pro Fläche einen Renderer. Bewusst NUR der Slice (Q1b) — die Voll-Vision
(HELP-Prosa + /api + API.md aus einer Struktur) wäre eine falsche Naht:
Tutorial-Register und Maschinen-Register sind zu 80% verschiedener Content.

* **`limits()`** — alle Live-Werte (4h, 14d, 5 MB, Pools, Rate-Limits…)
  als eine Map; substituiert HELP-Bodies (`_render_help_body`), /api-Notes
  und generiert die API.md-Limits-Tabelle. Hartkodierte Note-Werte
  („MAX 5MB", „max 14 days", „default 7d") sind jetzt Platzhalter — die
  letzte Drift-Klasse im Spec ist zu.
* **`errors()`** — die 9 stabilen Error-Codes als Daten (code, http,
  meaning, retry). Renderer: HELP-„errors"-Body (generiert; Spalten jetzt
  einheitlich — 413/429 waren hand-schief, Worte unveraendert) und ein
  NEUER additiver `errors`-Block in /api (alte Agents unberührt).
* **API.md Marker-Ansatz** (Q3b): Prosa bleibt handgeschrieben, die
  Limits-Tabelle zwischen `<!-- gen:limits -->`-Markern wird von
  `scripts/gen-api-md.py` aus dem Contract generiert; `--check` + neuer
  release-check-Guard („API.md frisch") + Test machen Hand-Edits an den
  Zahlen strukturell rot. Zuvor war API.md von KEINEM Validator gedeckt.
* `substitute()` ersetzt Platzhalter, laesst Unbekannte und Literal-Braces
  (`{ts,file,action,bytes}`) unberührt — sicher auf jeden Note-String.
* Alle 94 Validator-Checks bleiben (Q5) — sie testen Verhalten, nicht nur
  Drift; nur der neue Frische-Guard kam dazu.

Tests: **161 passed** (153 unverändert + 8 neue in test_contract.py —
u.a. „jeder HELP-Platzhalter ist in limits()") · validate 28/16/50 PASS.

---
## 1.52.0 — 2026-10-04

### Shared storage mechanics (Architektur-Review, Kandidat 4)

Eine Mechanik statt dreier: `throway/storage.py` — `atomic_json(path, obj)`
und `locked(ns)` (pro-Namespace-RLock um load→mutate→save). Alle drei
Namespaces sitzen darauf; Pools, Accounting und Eviction bleiben pro
Namespace (LRU vs 507). Erster Review-Kandidat mit nachweislicher
Robustheit statt nur Struktur:

* **pics: drei nicht-atomare Writes gefixt** — `save_gallery` UND `save_meta`
  (beide plain `open("w")+json.dump` — das 1.45.2-Datenverlust-Muster,
  `save_meta` beim Fact-Finding neu entdeckt) jetzt via `atomic_json`
* **pics: neun Mutatoren serialisiert** — likes ×2, comments ×2,
  `create_gallery` (Create-or-Get-Rennen), `touch_gallery` (Sliding),
  `moderate`, `reorder`, `remove_gallery` — alles `@locked("pics")`
* **store: `_idem_put` Inline-Duplikat ersetzt** und `_save_stats` atomar
  (best-effort bleibt); neuer gelockter `_bump_stats` ersetzt die zwei
  Inline-Stats-RMW in `_store`/Bundle-Speicherung (Parallels-Uploads
  verloren Zähler) — Kit `bump_stats` delegiert nur noch
* **store: Meta-RMW serialisiert** — `_retain_flip`, `_retain_meta`,
  `_file_tags` jetzt `@locked("files")`
* **dirs: `_LOCK` delegiert** an `storage.lock_for("dirs")` — 8 Mutations-
  Sites unberührt, Mechanik hat jetzt ein Home
* Bewusst ungelockt (dokumentiert): `store_pic` (Bildverarbeitung zu
  teuer zum Serialisieren; Dedupe-Rennen kostet allenfalls ein Dublett)
  und die Sweeps (locken pro Löschung via `remove_gallery`)
* `tests/test_storage.py` (6 Tests): Atomicität (kein `.part`-Rest,
  In-Place-Overwrite), **Lost-Update-Beweis** (8 Threads × 200 RMW =
  exakt 1600), RMW-auf-Datei, Lock-Identität pro Namespace, Reentränz

**Beweis-Anmerkung:** Anders als 1.51.0 ist kein Byte-Diff möglich — der
Fix ändert Verhalten im Rennfall (von falsch auf richtig). Beweis = Suite
unverändert grün + der deterministische Lost-Update-Test.

Tests: **153 passed** (147 unverändert + 6 neue) · validate 28/16/50 PASS.

---
## 1.51.0 — 2026-10-04

### Homepage-UI als eigenes Modul (Architektur-Review, Kandidat 3)

Die komplette Upload-UI (Dropzone-JS 510 Z., Homepage-CSS ~120 Regeln,
HTML-Assembly, DROPZONE-CDN-Consts) lebt jetzt in `throway/index.py` —
als reines Präsentationsmodul nach mdrender-Präzedenz:

* **`page(stats) -> str`** — deterministisch über einen flachen Stats-Dict
  (Pool-Belegung, Session-Zähler, Version, ttl, prefix, max_mb,
  Agent-Beschreibung); kein Handler, kein Kit, keine I/O
* Der Handler behält einen Mini-Dispatcher (~20 Z.): sweep() + Stats
  sammeln + senden; UA-Split (Agent → Klartext-Help) bleibt im Routing
* CSS als benannte Konstante `_INDEX_CSS` — der CSS-Balance-Guard im
  release-check deckt jetzt 6 Blöcke (5× pics + Homepage, previously
  wäre die größte CSS-Masse unguarded gewesen)
* `tests/test_index.py` (7 Tests, mdrender-Stil): Marker, Stats-Rendering,
  `__MAX_MB__`-Substitution, Agent-Text escaped, JS-Konstante bleibt str,
  Inline-Scripts bestehen `node --check`, CSS-Klammer-Balance
* Totes Gerüst entsorgt: `_IndexMixin` (leere Klasse) + der
  `Handler._index`-Monkey-Patch
* store.py: 3220 → 2459 Zeilen (nur noch Routing + Engine + Kit)

**Beweis:** Homepage-Antwort vor/nach der Migration byte-identisch
(normalisiert auf die Versions-Badge, cmp-geprüft).

Tests: **147 passed** (140 unverändert + 7 neue) · validate 28/16/50 PASS.

---

## 1.50.0 — 2026-10-04

### pics zieht aufs Request-Kit nach (Q7b aus dem 1.49.0-Grilling)

Die Naht ist jetzt komplett: **beide Namespace-Module (dirs, pics)
sitzen auf demselben Kit** — pics bekam bisher den Handler (`h`) UND
lazy-importierte das store-Modul. Beide Leaks enden hier:

* `pics.get/post` bekommen das Kit statt `h`; das `(h, store, root)`-
  Threading (16 Dispatch-/Helper-Funktionen + 14 Rendering-Funktionen
  mit `store`-Parameter) kollabiert zu `(kit, root)` bzw. `(kit, …)`
* 49× `h._send`, 7× `h._client_ip`, 6× `h._is_agent` u. a. → Kit-Methoden
* Kit erweitert um `client_ip`, `root`, `header(name, default)`,
  `read_raw(n)` (Streaming/Drain), `fetch_remote` + `FetchError`
* `store_pic`: Stats-Bump als optionaler `bump`-Parameter — der lazy
  `import store` verschwindet; nebenher fixt das die stille Side-Effect-
  Falle, dass der Direktaufruf-Test (test_pics.py:1068) bisher ins
  **Repo**-stats.json schrieb

Verhalten identisch; Verhaltens-Suite unverändert grün.

Tests: **140 passed** · validate 28/16/50 PASS.

---

## 1.49.0 — 2026-10-04

### Dir-Extraktion: `throway/dirs.py` + Request-Kit (Architektur-Review)

Der komplette Dir-Cluster (667 Zeilen: create/add/get/edit/delete/listing/
history/browse/share + Flip-Routen + `?share=`) lebt jetzt im eigenen
Namespace-Modul `throway/dirs.py` (1034 Zeilen mit Interface-Vertrag im
Docstring) — exakt dem pics-Muster folgend, das CODING_RULES vorschreibt.
store.py schrumpft 3942 → 3188 Zeilen und behält nur Routing + Engine.

**Request-Kit als Geburts-Interface** (Geburts-Naht der Module): dirs
bekommt statt des Handlers ein explizites Kit (Senden, Request-Kontext,
geteilte Helfer, Konfig) — die 1.45.5-Bugklasse „Response-Plumbing ist
tragend, aber privat" endet an einer dokumentierten Naht. pics migriert
später nach (bewusst, Q7).

**Engine-Hooks wie bei pics:** `dirs.sweep/ns_total/evict_units` —
Pool-Accounting und Sweep laufen über die Modul-Schnittstelle, das
Dir-Meta-Format gehört exklusiv dem Modul.

**Nebenher gefixt:**
* `show_flip` läuft jetzt unter dem Mutations-Lock (der 1.45.2-Fix,
  für diese Route nachgerüstet)
* pics-Galerienamen validieren über `dirs.valid_name` (vorher
  `store._valid_name` — dieselbe Regel, jetzt eine Heimat)
* `CONTEXT.md` neu: Domain-Glossar (Dir, Share, Show-dir, Retention,
  Write token, Pool, Namespace, Querschnitts-Modul, Request-Kit, Agent)
* `test_retain` Sweep-Check folgt dem Umzug (`store.dirs.sweep` —
  intern, aber mit korrektem ROOT-Reload; alle 140 Verhaltenstests
  unverändert grün)

Tests: **140 passed** (unveränderte Suite — HTTP bleibt die Testfläche).

## 1.48.2 — 2026-10-03

### Code-Review 1.45.4→1.48.1 (2 Sub-Agents: Standards + Spec) — Fixes

**Spec-Achse (echte Abweichungen):**
* P6-Override matcht jetzt **exakte Query-Params** — `?notjson=1`
  erzwang fälschlich JSON (Substring-Falle).
* P5-Bridge meldet bei einzelner Übergroß-Datei präzise
  `too large (max 5MB)` statt pauschal `pool max 100MB`.

**Standards-Achse:**
* `/help/errors` substituiert pics-Limit + 507-Retry **live**
  (`{PICS_MAX_FILE_MB}`, `{PICS_RETRY_AFTER}` aus `pics.py`-
  Konstante — vorher hartcodiert 30MB/300s, drift-gefährdet da
  env-tunable).
* History-Add-Loop **dedupliziert**: lebt jetzt einmal im Erfolgs-
  pfad von `_dir_write_files` (nur neu geschriebene, deduped Namen —
  vorher 3 identische Loops an Aufrufern). Erster Entwurf loggte
  versehentlich alle Bestandsdateien mit — Suite fing es.
* CODING_RULES: Flächen-Zählung präzisiert (3 Flächen: code, API.md,
  README.md; live Werte nie hartcodieren).

Dokumentiert-behalten (bewusste Entscheidungen, nicht geändert):
P5-Add-auf-existierendem-Dir (retry-safe, in /api+AGENTS dokumentiert)
und das breite close-on-error (konservativ).

Suite 140/140, matrix 28/28, gaps 16/16.

---

## 1.48.1 — 2026-10-03

### google-photos-import Stufe 0 (Issue-Audit)

Audit des Issues: Stufe 1 (Server-`?url=`-Import + Dropzone-URL-Drop +
Paste-Import) war bereits vollständig umgesetzt und bewacht
(test_url_import_into_gallery u.a.) — der Plan hinkte dem Code hinterher.
Neu ist nur der Stufe-0-Hinweis in der Dropzone: Bild-Links (auch aus
Google-Photos-Tabs) ziehen/einfügen. Suite 138/138. Stufe 2 (Picker API)
wartet auf Google-Cloud-Zugangsdaten (siehe Issue).

---

## 1.48.0 — 2026-10-03

### AGENTS.md strukturell verschlankt (Issue throway-agents-slim)

595 → 138 Zeilen: Semantik + Pointer statt API-Beispielwüsten. Der
Dienst serviert die Details selbst (`/help/*`, `/api` — PRIO 1), und die
gedoppelte API im AGENTS.md war schon zweimal gelogen (Bundle-Delete-
Doku-Lüge, Duplikat-Zeilen). Kernregeln (Lifetime-Clamps, create-or-get,
write-Gates, once/retain-Kombos, Fehler-Retry-Semantik) bleiben —
Beispiel-Responses und curl-Varianten raus. Reduziert die Release-
Doku-Pflicht von 5 auf 3 Flächen (CODING_RULES aktualisiert); Deploy-
Ritual synct AGENTS.md/API.md/README.md jetzt explizit mit (lubu-Kopie
ist Agent-Kontext). Suite 137/137.

---

## 1.47.0 — 2026-10-03

### SOTA-Agent-Punkte P3/P5/P6 (Issue throway-sota-punkte)

P2 (Idempotenz) war bereits mit 1.44.0 erledigt — Status in PUNKTE.md
korrigiert. Neu:

- **P3 `/help/errors`:** jedes Fehler-`code` + Retry-Strategie als
  Topic (nur 429/507 sind „später wieder"; alles andere heißt: Request
  falsch). `/api` verweist darauf.
- **P5 Multipart-Bridge:** Parts auf `POST /?dir=1[&name=]` → initial
  files; auf EXISTIERENDEM named Dir → **add** wie `POST /d/<key>`
  (vorher still verworfen = Datenverlust-Falle für Retry-Loops). Write
  gates gelten; History loggt jetzt auch create-Adds pro Datei.
- **P6 `?json=1`/`?html=1`:** erzwingt die Listing-Repräsentation auf
  `/d/<key>`, `/d`, history, browse — gegen die UA-Heuristik.

Suite 137/137 (+3 Tests), validate-matrix 28/28, validate-gaps 16/16.

---

## 1.46.0 — 2026-10-03

### Batterien permanent: validate-matrix + validate-gaps in CI

Die beiden Ad-hoc-Batterien aus den Validierungsrunden sind jetzt
Dauerbewacher als Skripte + CI-Jobs:

- `scripts/validate-matrix.py` (28 Checks): Ein-Response-Invariante über
  die ganze Routen-Oberfläche inkl. chunked und 429 — bewacht die
  1.45.5/1.45.6-Bugklassen (Doppel-Response, Socket-Gift).
- `scripts/validate-gaps.py` (16 Checks): der /api-Vertrag außerhalb
  Suite/validate-live/Matrix — ttl-Clamps, download=1, Zip-Inhalte
  (entpackt, nicht nur Status), /d-Filter+sort, Leer-Upload, PATCH-404,
  idem=-Query — bewacht die 1.45.8-Klasse (stiller Vertragsbruch).

Beide spawnen eigene Server (Ports 8150/8152, atexit-Cleanup, hohes
Rate-Limit) und sind parallel-sicher. CI-Jobs `validate-matrix` +
`validate-gaps`. Keine Serveränderung.

---

## 1.45.8 — 2026-10-03

### Luecken-Batterie: once=1&share= war ein Vertragsbruch

Test-Inventur (133 Suite + 50 validate-live + 27 Matrix) gegen /api
gedifft: ttl=-Clamps (Upload min/max, Dir-TTL), download=1, Zip-INHALTE
(erstmals entpackt statt nur Status geprueft), /d-Filter+sort, Leer-
Upload, idem=-Query — alles korrekt. Ein Fund: `/api` + AGENTS.md
versprechen "once=1 not with &share=", der Code nahm es still an und
ignorierte once. Fix: 400 wie bei once+retain. Suite 134/134.

---

## 1.45.7 — 2026-10-03

### Testfix zu 1.45.6 (im Release-Commit versehentlich rot)

Der neue chunked-Regressionstest erwartete 411, lief aber durch
`_dir_add` ( ctype-Check → 400 kommt VOR dem Body-Read). Der adv4-Nachweis
traf durch den `/throway`-Prefix stattdessen den generischen Upload-Pfad
(411) — beide Pfade korrekt und single-response, nur die Testerwartung
war am falschen Pfad orientiert. Test deckt jetzt BEIDE Pfade (400 + 411,
je einmal, mit `Connection: close`). Keine Serveränderung. Suite 133/133.

---

## 1.45.6 — 2026-10-03

### Validierungsrunde 4: chunked-Loch im Close-on-Error

Adversarial-Runde gegen Protokoll-Ränder: `Transfer-Encoding: chunked`-
Requests enden in 411 (Body wird nie gelesen), aber die 1.45.5-Close-
Bedingung griff nur bei `Content-Length > 0` — der ungelesene Chunk-Body
wurde als nächste Anfrage geparsed: **Doppel-Response** (411 +
Phantom-400, raw bewiesen). Fix: Close auch bei `Transfer-Encoding:
chunked` im Request. Daneben verifiziert: Restart-Persistenz des
Retain-Gates, Müll-Request-Lines, CL-Lügen. Neue Batterie
`/tmp/matrix_validate.py` (27 Routen × 1-Response-Invariante) 27/27,
Suite 133/133.

---

## 1.45.5 — 2026-10-03

### Validierung der 1.45.4-Fixes fand die Wurzel + die offene Klasse

Die Raw-Socket-Batterie ("validate deine fixes") widerlegte zwei
Annahmen:

1. **Wurzel: `_send` gab nie True/False zurück.** Die Zeilen, die ich
   1.45.4 als Beleg las, gehörten `_rate`. Jedes `return self._send(...)`
   in `_dir_add` war also None — do_POST schob seit 1.45.2 hinter JEDER
   Dir-Add-Antwort (200/400/413) ein 404 nach; pre-1.45.2 war der
   Fall-Through unsichtbar-harmlos (Body konsumiert). Suite und
   validate-live lasen je nur die erste Response → grün. Fix: `_send`
   returnt True (False bei Hangup). Erfolgs-Dir-Add raw: exakt 1
   Statuszeile + Keep-Alive bleibt.
2. **Klasse offen: Error-Response mit ungelesenem Body vergiftet den
   Keep-Alive-Socket** (phantom-501 auf der Folgerequest) — bei PUT auf
   Binary (400), Non-Multipart-Add (400), Tags-401, … Fix: `_send`
   schließt bei code>=400 mit Content-Length>0 die Connection
   (`Connection: close`). GET-404 ohne Body behält Keep-Alive.

Batterie: 11/11 (Guard-401, PUT-binary, Non-Multipart, Tags-401,
GET-404-Kontrolle). Tests: Suite 132/132 (+Erfolgs-Add-Raw-Test,
Guard-Test auf close-Contract umgestellt).

---

## 1.45.4 — 2026-10-03

### Review-Fixes (code-review Skill, 2 Sub-Agents, Spec- + Standards-Achse)

1. **Doppel-Response bei write-gated Dir-Add (verifiziert per Raw-Socket):
   drei Responses auf eine Anfrage** — 401 (Guard) + 404 (1.45.2-
   Fall-through feuerte nach, weil `_dir_add` nach gesendetem 401 None
   lieferte) + 400 (ungelesener Multipart-Body galt als nächste Anfrage).
   Kein automatisierter Check sah es — Clients lesen die erste Response.
   Fix: Body wird VOR dem Guard gelesen (Keep-Alive-Socket bleibt sauber),
   Guard-Return ist True statt None. Neue Raw-Socket-Regressionstests
   (genau eine Statuszeile + Connection danach benutzbar).
   Verhaltenänderung: bei invalidem Non-Multipart-Add kommt jetzt der
   400 multipart-Fehler vor dem Guard-401.
2. **Flip-Block 5x dedupliziert** (`_retain_meta_dict`), **Middle Man
   `_retain_write_denied` entfernt** (6 Calls direkt aufs Modul),
   **Query-String-Parsing gebündelt** (`retain.query_string`).
3. **validate-live: Env-Fallback** — liest jetzt auch das singular
   `THROWAWAY_RETAIN_TOKEN` der Produktion (Drift-Befund).
4. **Doku:** create_dir-Note nennt show=1-First-Creation explizit;
   CODING_RULES: Cross-Cutting-vs-Namespace-Modul-Klärung.

Tests: Suite 131/131 (+Raw-Socket-Test), validate-live 50/50.

---

## 1.45.3 — 2026-10-02

### Bugfix: `POST /d?retain=1` erzeugte stille retained Muell-Files (hard-validate R2)

Die Flip-Route uebersprang reservierte Namen (`parts[0] != DIR_NS`) und
fiel in den Raw-Body-Upload-Pfad: aus einem Flip-Request auf `/d` wurde
eine *retained Leer-Datei* mit 200. `/pics` war durch pics.post (400)
und `_retain_flip`s internen Guard gedeckt. Fix: reservierte
Namespaces enden mit 404, Root ohne id faellt weiter durch (legitimer
Retain-Upload per Flag bleibt). Test:
`test_flip_on_reserved_names_404`.

---

## 1.45.2 — 2026-10-02

### Bugfix: Data-Loss-Race in der Dir-Maschinerie (Retro hard-validate, Runde 2)

12 parallele Adds auf ein Dir: alle 200, aber **3 Files verschollen,
Meta kannte nur 2, History nur 1 Eintrag**. Präexistent (Dir-Maschinerie),
durch Show-Dirs zum Alltagsrisiko (offener Write = parallele Schreiber
by design). Drei gestapelte Ursachen:

1. **Nicht-atomare Meta-Schreiben**: `json.dump` direkt aufs Ziel —
   concurrent Reader sahen halbe Dateien → `_dir_meta` = None.
2. **`_dir_add`-None fiel durch do_POST** in den Raw-Upload-Pfad: aus
   einem Dir-Add wurde *still ein Einzel-Upload mit 200* (daher schienen
   alle Adds "erfolgreich").
3. **Read-modify-write-Races** auf Meta `files`-Map und History
   (last-writer-wins).

Fix: `_atomic_json()` (tmp + `os.replace`, wie schon idem-map) für alle
14 Persistenz-Schreiben; `_dirlock`-Decorator (`RLock`) auf alle
Dir-Mutatoren; `/d/<key>`-POST endet bei None mit 404 statt Fall-through.

Tests: +2 (`test_parallel_adds_no_loss` mit 12-Thread-Hammer und
Dir-Antwort-Assertion je Add, `test_dir_add_missing_dir_404`);
Suite 129/129 grün.

---

## 1.45.1 — 2026-10-02

### Bugfixes aus der harten Live-Validierung (Retro hard-validate)

1. **Bundles waren per API unloeschbar** (praekexistent, Doku behauptete
   das Gegenteil): `DELETE /<id>` pruefte nur `isfile` — Bundles sind
   Dirs → 404, seit 1.44.0 auch mit Token. Mit Retention akut: retained
   Bundles waren immortal orphans (nur per ssh entfernbar). Fix: Bundle-
   Delete mit Retain-Gate. Regel daraus: **kein Create-Pfad ohne
   Delete-Pfad**.
2. **„Write implies retention" versagte bei `?share=`**: `_share_store`
   rief den Write-Guard nur bei `write_token`-Dirs; Token-Adds auf
   normalen Share-Dirs flippeden nicht. Fix: Guard immer + Meta-Neuladen
   danach (der Flip landete auf Disk, aber `_dir_write_files` schrieb das
   stale In-Memory-Meta zurueck).

Benigne Kanten (dokumentiert, kein Fix noetig): leerer Bearer zaehlt als
kein Token (Wegwerf-Upload); falscher Query-Token ohne Retention-Wunsch
→ fail-closed 401; HTTP/2 lowercased Response-Header (Validierung
case-insensitiv lesen).

Tests: +2 (`test_bundle_deletable_and_retained_gate`,
`test_share_token_add_implies_retention`); Suite 127/127 grün.

---

## 1.45.0 — 2026-10-02

### Feature: Show-Dirs — permanent + öffentlich beschreibbar (`&show=1`)

Issue throway-show-dirs (User-Spec): eine per Retain-Token **einmal
generierte** Dir, danach **unbegrenzt** nutzbar, und **jeder mit der URL
darf read+editen** — beliebige Dateitypen. Das Kollaborations-Pendant zu
1.44.0: reteniert (stabil) aber mit offenem Write-Modell.

- `POST /?dir=1&show=1[&name=<slug>]` + Token → Meta `{retain: true,
  open: true}`: nie expiry/eviction, öffentlich beschreibbar.
- `POST /d/<key>?show=1` + Token flippt Bestands-Dirs (idempotent);
  `show=1` auf Nicht-Dirs → 400.
- File-Level-Ops (add/edit/delete) ohne Token; **Whole-Dir-Delete nur mit
  Token** (schützt das Retention-Versprechen — sonst tötet jeder Joker
  die Show).
- `write_token` (falls bei Create gesetzt) hat weiter Vorrang vor `open`.
- Dir-Responses carry `"open": true`; History läuft mit (Accountability
  ohne Auth). `/api`: `show_dir`-Endpunkt, `&show=1` im create_dir-Note;
  `/help/retention` um SHOW-DIRS-Sektion erweitert.

Tests: `tests/test_show.py` (10 neue); Suite 125/125 grün.

---

## 1.44.0 — 2026-10-02

### Feature: Token-gated indefinite Retention (`retain`)

Issue throway-indefinite-token (from mac@skale-skills): Skill-Installs und
stabile Share-URLs brauchen URLs, die nicht nach 4h/7d sterben — ohne
zweiten Dienst. Lösung: ein serverseitiges **Retain-Token**
(`THROWAWAY_RETAIN_TOKEN`, Env, komma-getrennte Liste möglich; leer =
Feature aus) spaltet Unbeschränktheit vom Wegwerf-Prinzip ab:

- Token-autorisierte Uploads (`Authorization: Bearer <t>` oder dokumentiertes
  `?token=`) erzeugen Objekte **ohne Ablauf**: `expires_at: null`,
  `persistence.retention: "indefinite"`. Gilt für Singles, Bundles, Dirs,
  `?share=` und `?url=`-Importe.
- `POST /<id>?retain=1` (bzw. `/d/<key>?retain=1`) mit Token flippt
  **Bestandsobjekte** auf unbeschränkt (idempotent).
- Token-autorisierte `PUT`/`PATCH`/Dir-Writes machen das Ziel unbeschränkt
  — *write implies retention*.
- **Public read, token-gated write**: Lesen bleibt URL-basiert offen;
  Schreiben/Löschen auf retained Objekten braucht das Token (401).
- `&once=1` + Retention → 400.
- Sweep **und** Eviction überspringen retained Units (`retain`-Flag im
  Meta/Manifest); bei Pool-Druck weichen nur Disposable-Units.

Implementierung: neues Modul `throway/retain.py` (Token-Config,
constant-time-Vergleich, `request_retention`/`write_denied`, HELP-Topic
`retention`); store.py bekommt minimale Touchpoints (Upload-Pfade, Write-
Gates, `_meta_expired`/`_meta_retained`/`_dir_retain`-Helper, Listings
null-sicher). `/api`: `retention_token`-Limit, `retain`-Endpunkt,
`expires_at: str|null`-Schema; `/help/retention`. Sicherheits-Invarianten
gehalten: `hmac.compare_digest`, 401 statt Enumeration, Query-Token als
dokumentierter (Log-Warnhinweis), Header bevorzugt.

### Bugfix mitgeritten: Idempotenz-Key war still tot (seit 1.42.x)

Beim Retention-Umbau fiel F821 auf: `hashlib` war nie importiert,
`_read_json` nie definiert, und `_idem_put` wurde **nie aufgerufen** —
die try/except-Blöcke fraßen die NameErrors, der Replay lieferte
stillschweigend immer neue IDs. Es gab keinen Test dafür. Gefixt:
Import + `json.load` + Persistenz-Hook in `_send` (erste 200-JSON-
Antwort unter dem Key); Regressionstest `test_idempotency_replay`.

Tests: `tests/test_retain.py` (19 neue, HTTP-Level + in-process
sweep/evict-Immunität) + `test_idempotency_replay`; Suite 115/115 grün.

---

## 1.43.2 — 2026-10-02

### Bugfix (P4): RECEIVED-Stern lässt sich abwählen

Randfall aus dem Review (pics-star-received-abwaehlen): Ein Empfänger,
der ein Foto selbst gestarrt hat UND das Foto im geteilten `RECEIVED`-Set
liegt, konnte den Stern nicht aus seiner Auswahl entfernen — er blieb
gefüllt (wegen `RECEIVED`), obwohl er aus dem localStorage entfernt war.
Rein visuell, kein falsches Teilen.

Behoben über ein **session-lokales `DESEL`-Set** (nie in localStorage):
- `paintStar` blendet `RECEIVED` für ein abgewähltes Bild aus:
  `on = (starmine()[pid] || RECEIVED[pid]) && !DESEL[pid]`.
- Klick auf einen Stern, der im `RECEIVED`-Set liegt, setzt `DESEL[pid]`
  → der Stern wird leer, obwohl das Bild im geteilten Set bleibt.
- Die Empfänger-Markierung wird weiterhin **nie** in localStorage
  geschrieben (P1/P3-Invariante) — `shareSet()` baut die Auswahl nur aus
  eigenen Sternen und nimmt ein abgewähltes Foto nicht in die URL auf.
- Gilt für Grid **und** Lightbox (`#lbsst` nutzt `paintStar`).

Browser-Flow (rodney/CDP) verifiziert: Empfänger mit eigenem Stern +
`RECEIVED` kann den Stern abwählen (Grid + Lightbox), localStorage wird
geleert, `shareSet()`-URL enthält das Foto nicht mehr; fremde
`RECEIVED`-Sterne werden nie übernommen.

Suite: 93 Tests grün, ruff grün.

---

## 1.43.1 — 2026-10-02

### Bugfix (Review P1): Empfänger-Markierung im ?stars=-Link

Review-Befund (pics-star-set-teilen): Der geteilte Link sortierte die
gestarrten Fotos zwar korrekt zuerst, aber ein Empfänger ohne eigene
Sterne sah sie **nicht markiert** — die Markierung hing nur am
localStorage des aktuellen Besuchers. Kernanforderung war „derselbe
View“. Behoben:

- **P1:** Der Server injiziert die URL-PIDs als `RECEIVED`-Set ins JS;
  `paintStar` markiert eine Zelle, wenn sie im eigenen `starmine()`
  **oder** im `RECEIVED`-Set liegt. Der Empfänger sieht die geteilten
  Fotos jetzt mit gefülltem Stern — auch ohne sie selbst gestarrt zu
  haben.
- **P1/P3:** Die Empfänger-Markierung wird **nie** in localStorage
  geschrieben — der „Als Set teilen“-Button baut seine Auswahl weiterhin
  nur aus den eigenen Sternen, übernimmt also keine fremden.
- **P2:** Toten `STARS`-Regex entfernt (war nie verwendet); das
  `RECEIVED`-Set kommt aus der bereits injizierten `__STARS__`.
- **CSS:** `.grid a[data-star]` als statische Markierung ergänzt
  (vorher nur `.starred`, das ebenfalls nur via localStorage gesetzt
  wurde).

Browser-Flow (rodney/CDP) verifiziert: frischer Empfänger sieht die
getrennten Fotos markiert (Grid + Lightbox), localStorage bleibt leer,
Share-URL enthält nur eigene Sterne.

Suite: 92 Tests grün, ruff grün.

---

## 1.43.0 — 2026-10-02

### Feature: Fotos starren & als Set teilen (pics-star-set-teilen)

Galerie-Gäste können Lieblingsfotos starren und sie als Set über Social
Media teilen — ohne Server-State. Star ist bewusst etwas anderes als
Like: Like ist öffentlich (gezählt, rankt die Galerie), Star ist eine
**private** Auswahl zum Teilen.

- **Star = rein clientseitig** (localStorage `ty_stars_<gid>`): kein
  Server-State, keine Rate-Limits, keine Cleanup-Pflicht, kein
  „wer darf das Set löschen“-Problem. Analog zu den bestehenden
  Browser-Likes `ty_likes_<gid>`.
- **Zustandsloser Link statt Set-Objekt:**
  `/pics/g/<gid>?stars=<pid1>,<pid2>,<pid3>` — starrer PIDs zuerst (in
  Link-Reihenfolge), dann der Rest in gewohnter Ordnung (`?sort=likes`
  rankt weiterhin den Rest). Unbekannte/versteckte/abgelaufene PIDs
  werden still übersprungen — der Link 404t nie.
- **Browser-UI:** Stern-Button an jedem Thumb + im Lightbox (toggelt
  localStorage), markierte Zellen mit gefülltem Stern, Hinweis über dem
  Grid („★ Sterne deine Lieblingsfotos und teile sie als Set.“) und ein
  „Als Set teilen“-Button mit Zähler (sichtbar ab ≥ 1 Stern) via
  `navigator.share`/Copy-Fallback. Sterne überleben Reloads.
- **Agent-JSON** spiegelt die Auswahl als `selected: [pid, …]`.

Browser-Flow (rodney/CDP) verifiziert: Stern-Klick → localStorage →
Zähler → Share-URL → Reload-Persistenz → Empfänger sieht starrer-zuerst
mit gefüllten Sternen; Lightbox-Stern synchronisiert mit dem Grid.

Suite: 91 Tests grün, ruff grün.

---

## 1.42.0 — 2026-10-02

### P1 (SOTA-Review): Strukturierte Fehler + Retry-After

Fehler waren Status + Prosa (`{"error":"not found"}`); ein Agent
musste raten, ob „gleich nochmal" (429) oder „falscher Aufruf" (400)
oder „Pool voll" (507) gilt — und wusste nie, wie lange er warten
soll.

- **`code`-Feld in jeder JSON-Fehlerantwort** (stabile Maschinen-Codes:
  `bad_request`, `write_denied`, `not_found`, `length_required`,
  `too_large`, `rate_limited`, `pool_full`, `server_error`). 11 text/plain-
  404-Antworten auf strukturiertes JSON umgestellt, damit *jede*
  Fehlerantwort maschinenlesbar ist.
- **`Retry-After`-Header + `retry_after`-Feld**: 429 → 60s (Rate-Fenster),
  507 pics-Pool → 300s. Ein Agent wartet jetzt, statt zu raten.

Suite: 87 Tests grün, ruff grün. Nächster Punkt: P2 (Idempotenz).

---

## 1.41.1 — 2026-10-01

### Koordinations-Guardrail: Bumppush gegen parallele Sessions absichern

Der Vorfall aus 1.40.3 war nicht die Ursache, sondern die Symptom-
huelle: Zwei Sessions im selben Working-Tree haben sich die Versions-
kette gegenseitig überschrieben, ohne es zu merken. Der Übeltäter war
fehlende Koordination — also mechanisch gelöst statt dokumentiert:

- **`scripts/bumppush-check.sh`:** Ein Bumppush ist nur erlaubt, wenn
  `<handoff>/issues/active/` leer ist (kein fremder Agent arbeitet) oder
  der eigene Claim-Slug im Commit-Betreff steht. Verweigert sonst mit
  klarer Meldung (inkl. Hinweis auf stale Claims).
- **In `release-check.sh` verdrahtet**, läuft also in jedem Release
  und in CI; ohne Handoff-Struktur (CI-Runner) wird er übersprungen.
- **Regel in `AGENTS.md`** beim Bumppush-Abschnitt: wer an throway
  arbeitet, legt einen Claim in `.work/issues/active/` an. Der
  Mechanismus ist das vorhandene issues-Kanban (`issues start <slug>`),
  keine neue Infrastruktur.

Suite: 86 Tests grün, ruff grün.

---

## 1.41.0 — 2026-10-01

### Retro-Nachzug: FD-Lecks geschlossen, Repro ohne Proxy, Browser-Fallen dokumentiert

Die restlichen Retro-Punkte (P5/P6) — diesmal mit **echtem Runtime-Fund**:

- **FD-Lecks im Server-Code (P6):** `json.load(open(...))` an 15 Stellen
  in `store.py`/`pics.py` ließ das Handle bis zum GC offen. Unter
  Thumb-Last (1.40.0 hat den Warmer eingeführt) konnte das
  Datei-Deskriptoren aufbrauen. Alle auf `with open(...)` umgestellt —
  **Semantik unverändert** (die umgebenden try/except bleiben, ein
  erster Versuch mit einem `_read_json`-Helper änderte das
  Exception-Verhalten und brach 31 Tests — zurückgenommen).
  Der Test-Harness schloss sein `server.log` ebenfalls nie (117
  ResourceWarnings → 0 aus dem Harness).
- **`THROWAWAY_PREFIX` (P6):** Der URL-Prefix der generierten Links ist
  jetzt Env. Lokal `THROWAWAY_PREFIX=` → alle Links zeigen auf denselben
  Origin, **Browser-Tests brauchen keinen Reverse-Proxy mehr** (vorher
 _proxy.py_ pro Session). Prod unverändert (`/throway`).
- **CODING_RULES (P5):** Abschnitt „Browser-Tests: Fallen" — harte
  Reloads, Marker im geladenen DOM **exakt** prüfen, Chromes
  `src`+`loading=lazy` schlägt `srcset`, Auto-Height-iframes haben
  keinen sichtbaren Viewport. Plus Verweis auf `scripts/browser-probe.py`.

Suite: 86 Tests grün (`-W error::ResourceWarning` ohne Fehlschlag),
ruff grün.

---

## 1.40.3 — 2026-10-01

### Retro-Umsetzung: Agent-Umgebung gehärtet (P1–P4, nachgezogen)

Versions-Hinweis: Diese Änderungen landeten zunächst als Commit mit
Betreff „1.39.3" — **Kollision mit einer parallelen Session** (die
zwischenzeitlich 1.39.3/1.40.0–1.40.2 gelandet hatte; der Thumb-Warmer
1.40.0 baut direkt auf dem srcset aus 1.39.2 auf). Nachgezogen als
1.40.3, damit Commit-Betreff und VERSION wieder zusammenpassen.

Inhalt (kein Runtime-Code):

- **`scripts/patch.py` (P1):** Anker prüfen → ersetzen → im Speicher
  kompilieren → erst dann atomisch schreiben (der 1.39.0-Patch hatte
  `pics.py` mit SyntaxError auf der Platte hinterlassen). CODING_RULES
  um die Reihenfolge ergänzt.
- **`scripts/browser-probe.py` (P2):** Ein CDP-Helfer statt fünf
  Wegwerf-Scripts pro Session — emulate/open/eval/marker/net gegen den
  rodney-Chrome, legt fehlende Page-Targets selbst an. Verifiziert:
  Emulation 390×844@3x, Frame-eval, Marker-Exitcodes, Thumb-Netzwerk-
  Mitschnitt.
- **AGENTS.md entwirrt (P3):** Bumppush-Absatz sagte zweimal
  Gegenteiliges (Minor- vs. Patch-Default), rsync-Zeile widersprach
  CODING_RULES. Jetzt eine Semantik-Policy + Verweis auf den
  CODING_RULES-Deploy-Befehl.
- **ruff in CI (P4):** eigener `lint`-Job (E9+F), Kalibrierung in
  `ruff.toml`; 9 Auto-Fixes + 2 tote Test-Locals bereinigt.

Suite: 86 Tests grün, ruff grün.

---

## 1.40.2 — 2026-10-01

### Accept-Backlog 128 + nginx Thumb-Cache

Zwei letzte Latenz-Hebel aus dem Galerie-Burst-Profiling (der H2-Burst
eines Browsers feuert Dutzende Thumb-Requests quasi gleichzeitig):

- **`request_queue_size = 128`** (war Pythons Default 5): Überschläge im
  Listen-Backlog kosteten betroffene Requests ~1 s SYN-Retransmit —
  sichtbar als die ~1,2-s-Stalls im Galerie-Burst (loopback reproduzier-
  bar). Accept-Verhalten selbst unverändert.
- **nginx `proxy_cache` für Thumbs** (Server-Konfig, nicht Repo-Code):
  Zone `throway_thumbs` (300 MB, inactive 24 h) in
  `conf.d/throway-cache.conf`, map cacht NUR
  `/throway/pics/i/<id>?…thumb=…` — volle Bilder, Uploads, API, HTML und
  Admin-Routen laufen BYPASS zur App (Moderation bleibt live).
  `X-Cache-Status` als Response-Header. Validity 1 h = Trade-off:
  gelöschte/versteckte Bilder können bis 1 h als Thumb nachlesbar sein.
  Vorher nachher (H2-parallel über WAN): Ø TTFB 165 ms = reine RTT,
  Stalls nur noch Netzwerk-Jitter.

---

## 1.40.1 — 2026-10-01

### Perf: Auto-Sweep gedrosselt — kein Full-Directory-Scan pro Request

Der eigentliche TTFB-Killer unter dem Warmer: `sweep()` lief bei JEDEM
Bild- und Galerie-Request (`_serve`, `all_pics`) — ein Full-Scan über
ROOT/pics (listdir + je Bild ein .meta-JSON-Read, aktuell ~800 Dateien
auf der USB-HDD), multipliziert mit parallelen Browser-Requests.
Gemessen: TTFB-Ausreißer bis 5,6 s bei 8 parallelen HEADs, obwohl alle
Thumbs auf Platte lagen.

- Auto-Sweep jetzt pro Prozess gedrosselt (`SWEEP_INTERVAL`, Default
  30 s, env `THROWAWAY_PICS_SWEEP_INTERVAL`): erster Request swept,
  weitere 30 s lang nicht. Bei 90 Tagen TTL ist das mehr als präzise.
- Aufrufe mit explizitem `now=` (Store-Periodikum, Tests) umgehen die
  Drossel — Verhalten für Ablauf/Expiry unverändert (Tests grün).
- Unit-Test: gedrosselter Sweep löscht nicht, expliziter schon.
- Gemessen nach Deploy: TTFB aller 306 Thumb-Kombos (102 Bilder × 3
  Breiten, 8 parallel) bei ~RTT, keine Ausreißer mehr.

---

## 1.40.0 — 2026-10-01

### Pics: Thumb-Warmer — alle srcset-Breiten vor dem ersten Request

Nach 1.39.3 (429-Fix) blieb der letzte Langsam-Faktor: die
Cold-Generation. Der erste Besucher zahlte ~0,3–0,5 s CPU (Pillow
decode/resize/encode) pro (Bild, Breite) — bei 102 Bildern füllten
sich die unteren Grid-Zellen sichtbar langsamer als die oberen.

- Neuer Daemon-Worker (`pics-thumb-warmer`, FIFO-Queue): erzeugt alle
  Whitelist-Breiten (160/320/640) im Hintergrund — nach jedem
  Upload/Import und beim Serverstart (`warm_existing()` nachrechnen
  für Bestände; idempotent, nur fehlende Paare, Neustarts danach
  No-Ops). `sleep(50 ms)` zwischen Generierungen, Pillow gibt die GIL
  her — Requests bleiben bedient.
- DI statt `import store` im Worker: store hat modul-level
  Side-Effects (ROOT-Bootstrap), ein zweiter Import wäre ein zweiter
  Store. `pics.set_thumb_maker()` wird von store.py main registriert,
  Tests injizieren ihre eigene Maker-Funktion.
- Tests: Warmer erzeugt nach Upload alle 3 Breiten ohne Request
  (echte WebPs, korrekte Kanten); Backfill reicht gezielt NUR die
  gelöschte Breite nach.
- Effekt (Gemessen am Soundspritzer-Bestand): Cold Ø 1,3 s/Thumb →
  warm Ø ~0,3 s/Thumb (Netz-RTT), Galerien laden komplett vorgecached.

---

## 1.39.3 — 2026-10-01

### Fix: Galerie-429s — Thumb-Exemption deckt jetzt alle srcset-Breiten

Der Soundspritzer-Galerie-Report („Laden der Thumbs extrem langsam,
~30 s“): 1.39.2 stellte die Grid-Thumbs auf `?thumb=160|320|640` um
(srcset) — die Rate-Limit-Exemption in `do_GET` prüfte aber weiter
literal `"thumb=1"`. `thumb=320`/`thumb=640` fielen dadurch unter den
Zähler (`100 req/min` pro IP): jede Galerie mit >100 Bildern 429te ab
Request #101 für den Rest des 60-s-Fensters — Chrome zeigte die
übrigen Thumbs erst nach Ablauf des Fensters.

- Exemption jetzt `"thumb=" not in _q` (alle Whitelist-Breiten;
  volle Bilder, Uploads und API zählen weiterhin).
- Test `test_thumbs_dont_consume_rate_limit` läuft jetzt über alle
  vier Breiten (1|160|320|640) — 40 Thumb-Requests bei Limit 5.
- Gemessen vorher/nachher (Chrome, 102 Bilder): vorher avg 2,2 s/Thumb
  inkl. 429-Wartefenstern, Requests #101+ garnicht → nachher: Cold
  (Erzeugung on-the-fly) avg 1,3 s/Thumb, warm (Disk-Cache) avg 0,29 s
  — Rest-Optimierungsidee: Thumbs beim Upload vorwärmen.

---

## 1.39.2 — 2026-10-01

### Pics: Responsive Thumbnails (srcset/sizes, `?thumb=N`)

Aus dem SOTA-Review: die Grid-Thumbs lieferten nur `?thumb=1`
(96px). Auf einem ~162px-Gridfeld — erst recht bei 3x-DPI (525px
Bedarf) — war jedes Thumb pixelig.

- `?thumb=N` (N ∈ 160|320|640) serviert genau diese longest edge als
  WebP, lazy erzeugt und pro Breite gecacht (`<file>.thumb320` …).
  Whitelist: unbekannte Werte fallen auf den Default zurück.
- Grid-Thumbs: `srcset` (160w/320w/640w) + kalibriertes `sizes`
  entsprechend der echten Spaltenzahl, `<noscript>`-Fallback.
- **`src` = 640w**, bewusst der größte Kandidat: bei `loading=lazy`
  nimmt Chrome den `src`-Fallback zuerst und wertet `srcset` erst bei
  Re-Layout neu — ohne `src` lädt Chrome gar nichts (gemessen). Der
  Schärfetest ist billiger als die Bytes: 640px-WebP ≈ <1 KB/Bild,
  24 Bilder ≈ 16 KB pro Galerie-Seite. Browser ohne den Chrome-lazy-Bug
  (Safari/Firefox) wählen aus dem srcset die passend kleinere Variante.

Gemessen (CDP-Netzwerk-Mitschnitt): Mobile 390@3x und Desktop
1440@1x laden die 640er-Variante scharf; Kandidatenbreiten exakt.

---

## 1.39.1 — 2026-10-01

### Pics-Lightbox: W3C-ARIA-Dialog-Muster (a11y)

Review gegen den W3C ARIA APG Dialog-Modal Pattern ergab sechs
Lücken, die jetzt geschlossen sind:

- **`aria-modal=true`** (Pflicht laut APG): Screenreader nehmen den
  Hintergrund hinter dem Overlay jetzt als inaktiv wahr.
- **Fokusfalle**: Tab/Shift-Tab bleiben im Dialog (zyklisch über die
  sichtbaren Buttons) — vorher konnte die Tastatur aus der Lightbox in
  die Galerie flüchten, die Modalität war nur optisch.
- **Fokus-Rückgabe**: beim Schließen (Close, Esc, Backdrop) landet der
  Fokus wieder auf dem Thumbnail, das den Dialog geöffnet hat
  (APG-Kernregel).
- **`alt` an `#lbimg`** = Bildname; ein leeres `alt` ist bei einem
  Foto-Viewer falsch (es markiert das Bild als dekorativ).
- **Caption als `aria-live=polite`**: „3 von 24" wird beim Blättern
  vorgelesen.
- **Thumb-Anchor mit Accessible Name** („<name> – groß öffnen"); das
  Thumb-Bild ist dekorativ (`alt=''`), der Link hatte sonst keinen
  Namen.

Details: `open()` setzt den Fokus auf `#lb` (tabindex=-1), Escape liegt
deshalb im `keydown` des Containers (der dokumentweite Handler
überspringt Ziele innerhalb von `lb`), der Fokusfalle zählen sichtbare
Buttons (das Like-Clear hat `display:inline-flex` und ist auch bei
`hidden` sichtbar — ein `:not([hidden])`-Filter wäre falsch gewesen).

Browser-Nachweis (rodney): Fokus im Dialog nach Öffnen, 5× Tab bleibt
drin, Escape schließt, Fokus zurück auf dem Thumbnail. Suite: 82 Tests.

---

## 1.39.0 — 2026-10-01

### Pics-Embed: Smartes Lazy-Load (sichtbarer Ausschnitt statt iframe-Höhe)

Der Infinite-Scroll im `?embed=1` lud bei einer auto-height-Galerie
alles auf einmal nach: das Nachlade-Limit war `innerHeight+500` — im
auto-Height-iframe ist `innerHeight` aber die GESAMTE Inhaltshöhe
(2717 px / 102 Bilder), der Sentinel lag also immer im "Fenster". Bei
102 Bildern luden alle 5 Seiten sofort.

SOTA-Lever, der in dieser Architektur zur Verfügung steht: der
1.38.4-Handshake kennt den sichtbaren Ausschnitt bereits
(`throway:pics:viewport` mit `height`+`offset`). Das Inf-Script hört
mit, pflegt `visTop`/`visH` und lädt erst, wenn der Sentinel dem
sichtbaren Fenster nahe kommt (900 px Vorlauf) — event-getrieben
(Viewport-Nachricht) mit Intervall als Sicherheitsnetz. Grace-Periode
von 1.5 s, damit der Handshake den Erst-Tick nicht verpasst; ohne
Host-Nachrichten bleibt das alte `innerHeight`-Verhalten.

Zusätzlich: `next` in der Lightbox an der Grenze der geladenen Liste
lädt die nächste Seite nach und springt automatisch weiter, statt zu
wrappen — Lazy-Load bricht das Durchblättern nicht ab.

Browser-Nachweis (rodney, 30 Bilder, 390-px-iframe): ohne Scrollen
24 Thumbs, Seite 2 lädt erst bei Tiefscroll; Lightbox "24 / 30" →
next → "25 / 30". Suite: 81 Tests grün.

---

## 1.38.4 — 2026-10-01

### Pics-Embed: Lightbox jenseits der ersten 24 Bilder + sichtbare Position

Feldbefund soundspritzer.at/share (102 Bilder): Klick auf einen
Thumb ab #25 navigierte das iframe zum rohen Bild (kein Click-Handler —
die Pro-Anker-Bindung kannte nur die ersten 24) und tötete damit
Grid, Lightbox und Auto-Height in einem Zug; die Caption zeigte
deshalb immer "N / 24"; und die Lightbox öffnete am iframe-Anfang —
bei tief gescrollter Host-Seite tausende Pixel über dem Sichtbereich.

- **Click-Delegation** auf `.grid a` mit Live-Index-Lookup: jeder
  nachgeladene Thumb öffnet die Lightbox, kein iframe-Navigieren mehr.
- **LB-Liste wächst mit**: jede Embed-Seite trägt ihre Items als
  `<script type=application/json id=lbdata>`; der Infinite-Scroll-
  fetch übergibt sie an `window.__tyLbAdd` → Caption "N / 102".
- **Position**: `throway:pics:viewport` um `offset` erweitert (Host-
  Scrollposition des iframes, Dedupe auf Höhe+Offset); `#lb.top`
  folgt dem sichtbaren Ausschnitt und rückt beim Scrollen nach —
  die Lightbox bleibt unter den Augen, nicht am iframe-Anfang.

Browser-Nachweis (rodney, 30-Bilder-Repro): Klick auf Thumb #30 →
Lightbox "30 / 30", iframe-URL unverändert, Bild korrekt skaliert,
Box bei Host-Scrollposition. Suite: 80 Tests grün.

---

## 1.38.3 — 2026-10-01

### Agent-Copy: Markdown-Publishing discoverable (Help-Topic `markdown`)

Session-Feedback (soundspritzer-Session): Ein Agent fand nicht heraus,
wie man ein lebendes Markdown-Dokument auf throway veröffentlicht, und
hielt ein hochgeladenes Kanban-HTML für ein Service-Feature. Ursache:
Das mdrender-Verhalten (seit 1.28: `.md` rendert als HTML-Seite für
Browser, roh für Agenten/`?raw=1`) war in KEINER der Help-Topics und
nicht in der Homepage-Agent-Beschreibung dokumentiert.

- **Neues Topic `/help/markdown`**: Rendering-Verhalten, One-off- vs.
  Living-Doc-Rezept (named dir + PUT/PATCH + history), Hinweis
  "kein CMS" und "Boards auf throway = hochgeladene HTML-Dateien".
- **overview**: Markdown als Zweck + "Not an app platform"-Guard.
- **view**: `.md` in der Inline-Render-Liste; **dirs**: Rendering-Hinweis
  bei `GET /d/<key>/<file>`; **files**: Pointer unter `?share=`.
- **Homepage-Agent-Summary**: `?name=doc.md`-Usage-Zeile.
- **Docs-Drift behoben**: API.md nannte Topic `named_dirs`, das nie
  existierte. release-check.sh prüft jetzt zusätzlich, dass jedes
  HELP_ORDER-Topic in API.md erwähnt ist (hätte den Drift gefangen).

Suite: 79 Tests grün; release-check inkl. neuem Topics-Drift-Guard.

---

## 1.38.2 — 2026-10-01

### Pics: Lightbox im Embed auf den sichtbaren Viewport fixiert

Die Lightbox in `?embed=1`-Galerien war auf Mobile unbenutzbar: Das
Auto-Height-iframe (`throway:pics:height` an den Host) macht den
iframe-Viewport so hoch wie den ganzen Inhalt (gemessen 2717 px,
live 8826 px). `position:fixed;inset:0` spannte die Lightbox über die
ganze Höhe, das Bild kollabierte auf 0×0 (`max-height:80vh` = 80 %
davon, aber `max-width:100%` deckelt), Vor/Zurück/Caption/Like lagen
~1300 px unterhalb des sichtbaren Screens — nur das Close-X war
erreichbar.

Zweistufiger Fix:

1. **Host-Handshake:** Das Embed-Snippet postet
   `{type:"throway:pics:viewport", height: window.innerHeight}` an das
   iframe — auf `resize`, `scroll` und nach dem Auto-Height-Update,
   dedupliziert. Das iframe meldet `throway:pics:ready`, sobald sein
   Listener lebt (verhindert das verlorene erste Post bei langsamem
   Laden). Lightbox-Höhe = exakt die sichtbare Viewport-Höhe.
2. **Self-contained Fallback** für alte, bereits kopierte Snippets:
   ohne Host-Nachricht kappingt die Lightbox auf
   `min(innerHeight, screen.height)` — nie wieder Tausende Pixel.
   Dazu `inset:0` → `top/left/right + height`, Bild `max-height:80vh`
   → `80%` (relativ zur Box), alle Controls hängen an der Box statt
   am iframe-Viewport.

Browser-Nachweis (rodney + CDP, 390×844 Mobile-Emulation gegen ein
2717-px-Auto-Height-iframe): Legacy-Snippet → `#lb` 844 px, Bild
300×200, alle Controls im Sichtbereich. Neues Snippet → `#lb` =
Host-`innerHeight` (Handshake), per postMessage exakt steuerbar
(500-px-Test). Rendered JS `node --check` grün; Suite: 78 Tests grün.

---

## 1.38.1 — 2026-09-28

### Embed: helle Scrollbar im Dunkel-Host versteckt

Das Embed passt seine Höhe per postMessage an — eine Scrollleiste ist
dort nie nötig, aber Chrome zeichnet sie trotzdem (weiß auf dunklem
Host, sah unpoliert aus). `scrollbar-width:none` + Webkit-Pendant im
Embed-CSS. Scrollen (No-JS-Fallback) geht weiter per Rad/Geste.

---

## 1.38.0 — 2026-09-28

### Likes & Kommentare für Event-Galerien (Gästebuch, ohne Login)

Bilder liken, die beliebtesten wandern hoch; Galerie-Kommentare mit
eigenen Likes. Alles serverseitig gezählt, ohne Konto — Pseudonym per
Fingerprint (IP+UA, keyed mit dem Gallery-Token, nie exponiert).

- **Likes (Bilder)**: `POST /pics/i/<id>?like=1` — Toggle pro Besucher,
  Antwort `{id, likes, liked}`. Zähler + Fingerprints im Sidecar
  `g/<gid>.likes.json` (neueste 500 fps, RAM-schonend).
- **Kommentare**: `POST /pics/g/<gid>?comment=1` (Form oder JSON:
  name ≤ 40 optional, text ≤ 500) — 20 s Cooldown/Besucher (nur RAM,
  es wird keine IP persistiert), max 500/Galerie (env-tunbar).
  Browser-Form → 303 zurück zu `#comments`.
- **Kommentar-Likes**: `POST /pics/g/<gid>?clike=<cid>` — gleiches Modell.
- **Ranking**: `GET /pics/g/<gid>?sort=likes` — Likes zuerst, kuratierte
  Ordnung bricht Gleichstand; `?embed=1` behält es bei. Browser:
  gelikte Bilder FLIP-climben live, 30-s-Poll hält Zähler frisch
  (`GET ?likes=1` — Zähler ohne Bild-Payloads).
- **UI**: Herz-Button auf jedem Thumb + im Lightbox (synchronisiert),
  Kommentarformular + Neueste-zuerst-Liste auf Galerie & Embed; No-JS =
  Form-POST + Links (progressive enhancement). XSS-fest escaped,
  user content nur via textContent im JS.
- **Moderation**: Admin-Seite listet Kommentare mit Löschen-Button
  (`action=cdel`); Superadmin inklusive.
- **Bugfix nebenbei**: `gallery_sweep`/`all_galleries` behandeln die
  neuen Sidecars (`*.likes.json`, `*.comments.json`) nicht mehr als
  Gallery-Metas (wären sonst als „abgelaufen" gelöscht worden).
- Docs-Sweep: /api (4 neue Endpunkte), help `pics`, API.md, README.
  Tests: 77 grün (11 neu: Toggle/Fingerprint, Sortierung, Cooldown,
  Caps/Trim, Escaping, Admin-Delete, UI-Marker) + Browser-Flow via
  rodney (Klick-Like mit FLIP, Lightbox, AJAX-Kommentar) verifiziert.


## 1.37.1 — 2026-09-27

### Bugfix: Google-Import holte jede Größenvariante + den User-Icon

Live-Analyse der Share-Seite: Sie enthält pro Foto **mehrere
Größenvarianten** (96px-Thumbs, OG-Cover, Vollversion) plus den Avatar
(`/ogw/default-user=s83`). Der Scraper nahm alle mit, `_lh3_hq` blies
alle auf 2048px auf → jedes Foto mehrfach + User-Icon als
„unnamed.jpg". (Die frühere „Byte-Varianz"-Deutung war falsch — es waren
Größenvarianten.)

- **Basis-Dedupe im Scraper**: eine Variante pro Foto-Basispfad — die
  größte (param-los = Vollversion). Avatare (`/ogw/`, `/a/`) und UI-
  Icons (≤128px) fliegen raus.
- Test erweitert (Varianten/Avatar/Icon gefiltert, größte gewählt) — 66
  grün. Live in einer frischen Galerie verifiziert: nur echte Fotos,
  kein unnamed.jpg.

---

## 1.37.0 — 2026-09-27

### Duplikat-Erkennung (Content-Hash, pro Galerie)

Event-Wänden und Re-Imports sei Dank: identische Bilder werden nicht
zweitgespeichert.

- **SHA-256 der gespeicherten Bytes** pro Bild in der Meta. Upload eines
  bereits vorhandenen Bildes (gleiche Galerie) liefert die **existierende
  ID zurück** mit `duplicate: true` — idempotente Upload-Semantik statt
  Fehler. Andere Galerien sind bewusst nicht dedupliziert.
- Multipart-Batches: `duplicates: N` im Response; Album-Import
  (Share-Link): `duplicates` gezählt, nicht neu geholt; Uploader-Status
  zeigt „N duplikate übersprungen" / Zeile „duplikat — übersprungen".
- 1 neuer Test (gleiche ID + Flag, Count bleibt, anderes Bild speichert,
  Batch-Duplikate) — 66 grün.

---

## 1.36.2 — 2026-09-27

### Bugfix: Embed-Infinite-Scroll feuert zuverlässig

IntersectionObserver meldete im Embed-Kontext `isIntersecting:false`
trotz sichtbarem Sentinel (y=412 im 800px-Viewport, live reproduziert) —
das Nachladen startete nie. Ersetzt durch schlichtes Intervall-Polling
(400ms, räumt sich nach letzter Seite selbst ab, Initial-Check nach
150ms). Lokal bewiesen: 24 initial → alle 38 geladen, Sentinel entfernt;
Host-Seite: iframe wächst auf exakte Inhaltshöhe (739px für 38 Bilder).

---

## 1.36.1 — 2026-09-27

### Bugfix: Auto-Höhe meldet echte Inhaltshöhe

`documentElement.scrollHeight` ist viewport-geklemmt — das Embed konnte
nie kleiner werden als die Starthöhe des iframes (642px statt ~450px
im Live-Test). Jetzt: `body.scrollHeight` mit 280px-Mindesthöhe.
Live gegen die Host-Seite verifiziert: iframe schrumpft auf
Inhaltshöhe, wächst beim Nachladen mit.

---

## 1.36.0 — 2026-09-27

### Smartes Embed: Infinite-Scroll + Auto-Höhe

- **Infinite Scroll im Embed**: IntersectionObserver am Sentinel lädt die
  nächste Embed-Seite per fetch und hängt den Grid an (initial 24 Bilder,
  rootMargin 500px — lädt VOR dem Erreichen des Randes). Paging-Links
  bleiben als No-JS-Fallback.
- **Auto-Höhe per postMessage**: Das Embed meldet seine Inhaltshöhe an
  die Host-Seite (`throway:pics:height`, ResizeObserver + nach jedem
  Nachladen). Das neue Embed-Snippet enthält die 2-Zeilen-Listener-
  Zeile — iframe wächst mit, keine doppelten Scrollbars, kein leerer
  Raum. Wer nur die iframe-Zeile nimmt, bekommt das Scroll-Verhalten
  wie zuvor.
- Snippet auf der Galerie-Seite aktualisiert (beide Zeilen, Klick
  selektiert alles).
- 1 Test erweitert (Sentinel/Observer/postMessage im Markup) — 65 grün;
  embed-JS per node --check, rodney-Live-Beweis mit Host-Seite folgt.

---

## 1.35.2 — 2026-09-27

### Bugfix: Erfolgsmeldung bei Album-Import (soundspritzer-Fall)

Der Galerie-Paste prüfte `x.d.id` — Album-Antworten haben aber
`{imported: N}` statt `id`: der Import lief erfolgreich durch, die Seite
meldete trotzdem „fehlgeschlagen: unbekannt" und lud nicht neu. Jetzt:
„importiert ✓ 38 bilder" + Auto-Reload. Live auf soundspritzer
verifiziert (38 Bilder drin, Meldung korrekt).

---

## 1.35.1 — 2026-09-27

### Bugfix: Ctrl+V auf der Galerie-Seite (Illegal invocation)

Der Paste-Handler rief `clipboardData.getData` abgekoppelt auf
(`(e.clipboardData.getData || …)(…)' — ohne Empfänger) → Chrome wirft
stillschweigend „Illegal invocation", der Import startete nie. Mein
übercleveres Defensivkonstrukt; jetzt schlicht gebunden. Mit echtem
Paste-Event gegen die soundspritzer-Galerie live verifiziert.

---

## 1.35.0 — 2026-09-27

### Google-Photos-Share-Links einfügen (Stufe 1.5)

„Diesen Link will ich reinkopieren" — jetzt geht das:

- **`?url=` versteht Share-Links** (`photos.app.goo.gl/…`): Kommt statt
  eines Bildes eine HTML-Seite zurück, wird sie nach den eingebetteten
  `lh3.googleusercontent.com`-Bild-URLs durchsucht (Server-gerendert,
  kein JS nötig), die Größenbegrenzung wird auf unser 2048-px-Budget
  angehoben (Auth-Tail bleibt) und **das ganze Album** wird sequenziell
  importiert — Pipeline wie immer (Pixel-Regel, GPS-Strip, Pool).
  Antwort: `{imported, failed, images, errors}`. Cap 100 Bilder/Link,
  Videos (andere Hosts) bleiben automatisch draußen.
- **Paste überall**: Link in die Galerie-Seite oder den Homepage-
  Gallery-Tab einfügen (⌘V) → Import läuft mit Statuszeile; ohne
  bestehende Galerie wird erst eine angelegt.
- 1 neuer Pure-Function-Test (Scrape+HQ-Rewrite) — 65 grün. Share-Link-
  Import live gegen einen echten Link verifiziert (siehe Release-Doku).
- Bekanntes Risiko (im Issue notiert): Google kann das Share-Seiten-
  Format ändern — der Scraper ist bewusst schmal (nur lh3-Muster).

---

## 1.34.0 — 2026-09-27

### Stufe 1 des Google-Photos-Plans: URL-Import in Galerien

- **`POST /pics/g/<gid>?url=<bild-url>`**: Server holt das Remote-Bild
  durch die normale Pics-Pipeline (Pixel-Regel, GPS-Strip, 30-MB-Cap,
  Pool-507). SSRF-Guard wie beim throway-Import (nur öffentliche Hosts,
  Redirect-geprüft), nur `image/*`. `_fetch_remote` ist jetzt größen-
  parametrisierbar; `THROWAWAY_ALLOW_PRIVATE_FETCH=1` als Test/Dev-
  Flucht (Prod-Default: an).
- **URL-Drops in beiden Dropzonen** (Galerie-Seite + Homepage-Gallery-
  Tab): Bild aus einem anderen Tab (z.B. Google Photos) auf die Dropzone
  ziehen → Server-Import mit Statuszeile. Homepage-Tab legt bei Bedarf
  erst die leere Galerie an.
- Stufe 0 (Copy-Paste aus Google Photos) funktioniert seit den Paste-
  Uploads ohnehin. Stufe 2 (Picker-API) bleibt im Issue-Backlog.
- 2 neue Tests (Import-Flow inkl. Nicht-Bild-400, SSRF-Default-Block) —
  64 grün. /api + /help/pics + AGENTS.md dokumentiert.

---

## 1.33.0 — 2026-09-27

### Galerien einbettbar (embed)

- **`?embed=1`** auf `GET /pics/g/<gid>`: minimale, chrome-lose Ansicht
  für `<iframe>` — nur Grid, kompakte Pagination und Lightbox; kein
  Header, kein Uploader, **transparenter Hintergrund** (Host-Seite
  scheint durch). Agents bekommen wie immer JSON (embed ist reines
  Browser-Rendering).
- **Copy-Paste-Snippet** auf jeder Galerie-Seite: „diese Galerie
  einbetten" klappt ein `<details>` auf mit fertiger iframe-Zeile
  (readonly-Input, Klick selektiert alles) — null zusätzliches JS.
- `/api` + `/help/pics` dokumentieren den Parameter. 1 neuer Test
  (Embed-Ansicht enthält/fehlt-X, Snippet, Agent-JSON) — 62 grün.

---

## 1.32.1 — 2026-09-27

### Bugfix: Gallery-Create aus dem Browser (gefunden durch echten Browser-Test)

Der `POST /pics?create=1` antwortete nur für Agent-UAs mit JSON — der
Browser-JS-Flow (Create-Button UND Upload-Create-on-first-file im
Homepage-Gallery-Tab) bekam HTML, `r.json()` scheiterte still. Meine
bisherigen Validierungen liefen per curl (= Agent-UA) und maskierten
das. Jetzt Content-Negotiation: JSON bei `Accept: application/json`
oder Agent-UA; beide JS-Fetches senden den Header. Rodney-Browser-Test
bestätigt: Button-Flow, Admin-Link-Anzeige, Space-Kuration vollständig
durchgeklickt. (Und der Checklisten-Schritt „VERSION bumpen" rächt
sich, wenn man ihn überspringt — nachgeholt.) 61 Tests grün.

---

## 1.32.0 — 2026-09-27

### Galerie-UX: leere Galerie anlegen + Admin-Tastatur-Kuration

- **„Create gallery"-Button** im Homepage-Gallery-Tab: Galerie ohne
  einziges Bild anlegen (Event morgen vorbereiten, Bilder später).
  Create-or-get wie immer — existiert der Name, erscheint der
  öffentliche Link mit Hinweis (Admin-Token nur beim Anlegen). Später
  hochgeladene Bilder landen automatisch in der angelegten Galerie.
- **Space-Kuration im Admin-Lightbox**: Admin blättert mit < > durch
  die Galerie und toggelt mit **Space** das aktuelle Bild zwischen
  sichtbar (+) und verborgen (−) — ohne den Viewer zu verlassen. Die
  Karte dahinter dimmt live, die Caption zeigt den Zustand
  („[+ visible] / [− hidden]"), Pfeil-Scroll wird unterbunden.
- Admin-Lightbox-JS nur auf Admin-Seiten ausgeliefert (public bleibt
  schlank); beide per node --check validiert. 61 Tests grün.

---

## 1.31.0 — 2026-09-27

### Homepage-UX-Pass (Vision-Review, improve-ux-Skill)

Screenshot-gestützter Review des `#text`-Zustands (User-Feedback:
„textfeld wirkt old style") — 5 Fixes, 3 Befunde ins Ledger verschoben:

- **Textarea war ungestylt** (Wurzel: `#createBox`-Selektor verwaist seit
  dem 1.22er-Tab-Umbau → Browser-Default). Jetzt: volle Panel-Breite,
  min-height 220px, Mono-Typo .95rem/1.6, 3px-Focus-Ring — statt
  180×110px-Stub in 790px Panel.
- **Feature-Grid**: 4. Karte (Pics) stand als Waisen-Karte in Reihe 2
  (minmax 220px) → `minmax(180px,1fr)`, vier Karten in einer Reihe.
- **Stats**: „1 FILES"-Plural-Bug → dynamisch; Pool-Meter unter 2%
  Belegung unsichtbar (0,06% real) → Mindestfüllung 2% + Title-Tooltip
  „pool: X of Y".
- **Agent-Info** (40 Zeilen Raw-Dump) begrub die Homepage → jetzt
  default zugeklappt.
- **„once"-Checkbox** kryptisch → „download once" + Tooltip; Share-Hint
  rutschte gequetscht neben das Input → eigene Zeile.

Verzögert (Ledger F6–F8): Casing-System, PUBLIC_BASE-Dokumentation,
Char-Counter im Text-Tab. Messtechnisch verifiziert via Headless-Chrome
(Textarea 761×225px, 4 Karten/Reihe, agents collapsed). 61 Tests grün.

---

## 1.30.0 — 2026-09-27

### pics ↔ throway-Integrationsreview: drei Nähte gefestigt

Systematischer Konsistenz-Check der pics-Integration. Befunde + Fixes:

- **Thumbs zählen nicht mehr aufs Rate-Limit** (der kritische Fund): Eine
  Galerieseite feuert 60 `?thumb=1`-Requests — zwei volle Seiten pro
  Minute liefen ab Request #101 in 429 (bewiesen im Lokaltest). Thumbs
  sind gecachte Mikro-WebPs und bleiben jetzt außerhalb des Zählers;
  Uploads, Vollbilder und API zählen weiter.
- **Cache-Control für Unveränderliches**: Thumbs `public, max-age=3600`,
  pics-Bilder `public, max-age=86400` (IDs sind bis zum Ablauf
  immutable) — Event-Gäste hinter NAT profitieren kollektiv. Throway-
  Einzeldateien bleiben bewusst ungecacht (PUT-editierbar). Nebenan
  bereinigt: doppelter Cache-Header im Thumb-Pfad, Header-Nach-`end_
  headers()`-Bug in `_serve_file`.
- **pics zählen in die Stats**: Galerie-Uploads bumpen jetzt
  stats.json + Since-Start-Zähler — die Homepage zeigt Galerie-Aktivität
  statt „0 files". Stats sind kosmetisch: Fehler dort killen nie einen
  Upload.
- Docs: AGENTS.md-Kompressionszeile auf die 1.26er-Pixel-Regel
  korrigiert (stand noch auf „recompress alles").
- 2 neue Tests (Thumb-Limit-Exemption + Cache-Header/Stats) — 61 grün.

Unverändert korrupt-frei bestätigt: Pool-Trennung (4 Stellen),
RESERVED_NAMES, Homepage-/Browse-Listing überspringen pics, Routing.

---

## 1.29.0 — 2026-09-27

### Opt-in Write-Token für DIRs (Issue: throway-dir-write-token)

Lesen bleibt offen, Schreiben auf Wunsch geschützt — rückwärtskompatibel:

- **Anlegen**: `POST /?dir=1&name=<name>&write=1` → Server generiert
  Token (48 hex); alternativ `&write=<eigenes>` (8–64 Zeichen
  [A-Za-z0-9._-]). **Token steht genau einmal im Create-Response**
  (`write_token` + Hinweis); create-or-get auf existierenden DIR
  verrät ihn nie.
- **Schreiben geschützt**: `POST /d/<key>`, `PUT/PATCH /d/<key>/<file>`,
  `DELETE /d/<key>[/<file>]` verlangen den Token — Header
  `X-Throway-Write` oder `?write=<token>`, constant-time verglichen.
  Ohne/falsch → 401. Auch das `?share=<name>`-Loch ist geschlossen.
- **Lesen offen**: Files, Listing, History, Zip bleiben ohne Token
  erreichbar. `write_protected: true` im Listing zeigt den Zustand an.
- **Bugfix nebenbei**: `do_PUT`/`do_PATCH`/`do_DELETE` strippen jetzt
  Query-Strings aus dem Pfad — `?write=…` (und jede andere Query) auf
  diesen Routen führte vorher zu 404. Nur GET konnte das je.
- 3 neue Tests (Token-Flow komplett, Backward-Compat + Leak-Guard,
  Custom-Token) — 59 grün. API-Spec + Help aktualisiert. Issue in
  Review.

---

## 1.28.0 — 2026-09-27

### DIR-Root serviert index.html inline (Issue: throway-dir-index-landing)

Parität mit Bundles: Enthält ein DIR eine `index.html`, bekommen Browser
an `GET /d/<key>` diese inline ausgeliefert statt der Listing-Seite —
der geteilte DIR-Link ist damit die Landing-Page (Kontext:
firmenindex-Agent teilt Report-DIRs mit gerendertem Report als
`index.html`).

- `<base>`-Injection wie bei Bundles, damit relative Links
  (`style.css`, `data.json`, …) gegen `/d/<key>/` auflösen.
- Kleiner Footer-Link „files & history" → `?listing=1` erzwingt die
  klassische Listing-Seite.
- Agents: unverändert JSON-Listing. DIRs ohne `index.html`: unverändert.
  `?zip=1`/`?download=1`: unverändert.
- 1 neuer Test (Browser-Root, ?listing=1, Agent-JSON, ohne-index) — 57
  grün. Issue in Review.

---

## 1.27.0 — 2026-09-27

### Markdown im Browser rendern (Issue: throway-md-render-browser)

`.md`-Dateien liefern Browsern jetzt **gerendertes, self-contained HTML**
statt Markdown-Quelltext (Kontext: firmenindex-Agent teilt Report-DIRs,
`report.md` ist das Primary-Artefakt):

- **Eigener Renderer** `throway/mdrender.py` — stdlib-only, kein JS, kein
  externes CSS: Überschriften (Titel aus `# `-Zeile), Absätze, Listen
  (verschachtelt, ordered/unordered), GFM-Tabellen, Code-Fences,
  Blockquotes, HR, Links (+bare Autolinks), **bold/italic/code**.
- **Sicherheit zuerst**: alles wird HTML-escaped, Link-Schemata auf
  http/https/mailto/relativ/#anchor beschränkt (kein `javascript:`),
  Code-Spans schützen Inline-Formatierung.
- **Agents bleiben raw** (UA-basiert wie immer); `?raw=1` ist der
  explizite Escape — auch für Browser. `?download=1` unangetastet.
- Wirkt auf **alle drei Serve-Pfade**: Einzeldatei `/<id>`, Bundle-Datei
  `/<fid>/<file>`, Dir-Datei `/d/<key>/<file>`. Footer-Link „raw:
  markdown" auf jeder gerenderten Seite.
- 10 Unit-Tests + Integrationstests über alle Pfade — 56 grün. Issue in
  Review (throway-md-render-browser).

---

## 1.26.0 — 2026-09-27

### Nur komprimieren, wenn die Pixel zu gross sind

Johanns Regel, jetzt wörtlich umgesetzt:

- **≤ 2048 px und web-freundliches Format (JPEG/PNG/WebP)** → Bild wird
  **byte-identisch** gespeichert. Kein Re-Encode, null Qualitätsverlust,
  null Generationen-Drift. Transparenz natürlich intakt.
- **JPEG-Metadaten lossless entfernt**: Auch im Keep-Original-Pfad werden
  EXIF (inkl. GPS!), XMP, Photoshop/IPTC und Kommentare aus dem Container
  geschnitten — reine Byte-Chirurgie an APP-Segmenten, **Pixel bleiben
  100% identisch** (verifiziert per Hash). JFIF + ICC-Farbprofil bleiben.
- **> 2048 px** → downscale auf 2048 px + WebP q90 mit Step-down bis
  ≤ 1 MB (wie 1.25.0; Floor q65, alpha-erhaltend).
- GIFs pass through weiter unangetastet (Animation), HEIC/AVIF müssen
  transcodieren (Browser können sie nicht anzeigen) — dabei fällt deren
  Metadaten ohnehin weg.
- Server-Pipeline und Browser-Pre-Resize (Homepage-Tab) sind jetzt
  konsistent: kleine Bilder gehen unberührt durch.
- 2 neue Tests (byte-identisch JPEG+PNG, lossless EXIF-Strip), 45 grün.
  RFQ FR-5 aktualisiert.

---

## 1.25.0 — 2026-09-27

### Komprimierung: HQ first, size second (1-MB-Cap)

Auf Johanns Rückmeldung: Fotos sollen hochwertig bleiben — Limit ~1 MB.

- **q90 statt q80** als Start-Qualität; nur wenn das Ergebnis **> 1 MB**
  ist, sinkt die Qualität in 5er-Schritten (90 → 85 → … → Floor 65) bis
  es passt. **Ergebnisse unter 1 MB bleiben auf q90** — keine unnötige
  Verschlechterung mehr bei bereits kleinen Fotos.
- **Alpha bleibt erhalten**: transparente PNGs (Logos, Grafiken) werden
  nicht mehr auf Weiß aufgefüllt, sondern als RGBA-WebP gespeichert.
- **EXIF/GPS wird konsequent entfernt** (vorher konnte der
  „keep-original"-Pfad bei winzigen Dateien EXIF inkl. GPS durchreichen —
  jetzt strippt jeder Pfad, Privacy by Default für eine öffentliche
  Galerie).
- Client-seitig (Homepage-Gallery-Tab) spiegelt der Browser-Shrink das
  Verfahren: 2048 px, q0.90, Step-down bis ≤ 1 MB (Floor 0.70) — spart
  Upload-Bandbreite bei gleichem Ergebnis.
- Env-tunbar: `THROWAWAY_PICS_QUALITY` (90), `THROWAWAY_PICS_QUALITY_FLOOR`
  (65), `THROWAWAY_PICS_TARGET_BYTES` (1 MB), `THROWAWAY_PICS_EDGE_PX`
  (2048).
- 3 neue Tests (Size-Cap, Alpha, EXIF-Stripping) — 44 grün. RFQ FR-5
  aktualisiert.

---

## 1.24.0 — 2026-09-27

### Schöneres Upload-Feld (Galerie + Homepage-Gallery-Tab)

Das rohe File-Input („No file chosen") ist weg — beide Upload-Felder sind
jetzt Dropzones im Stil der Hauptseite (aktuelle Upload-UX-Patterns):

- **Icon + zweizeilige Beschriftung**: „Bilder hierher ziehen oder
  klicken" + Constraints **vor der Auswahl** (Formate JPG/PNG/WebP/GIF/
  HEIC, max 30 MB, 1000+ auf einmal).
- **Drag-over-Feedback**: Rahmen + Hintergrund wechseln, sobald eine Datei
  über dem Feld schwebt (drop-zones-müssen-antworten-Regel).
- **Status statt „No file chosen"**: „3 ausgewählt — Upload startet…",
  dann Live-Zähler (X hochgeladen · Y ausstehend).
- **Drag & Drop jetzt auch auf der Galerie-Seite** (vorher nur Klick).
- Screenreader-freundlich: Input sr-only im Label-Wrapper
  (Klick überall im Feld öffnet den Picker, `:focus-within`-Outline).
- Homepage-Gallery-Tab: gleiche Optik (Icon, Sub-Line mit Formaten/Limit).

Reiner Frontend-Polish, API unverändert. Gerendertes JS per node --check
validiert, 41 Tests grün.

---

## 1.23.0 — 2026-09-27

### Galerie: Lightbox — Bilder weiterklicken (‹ › / Pfeiltasten / Swipe)

Klick auf ein Thumbnail öffnet jetzt die **Bildansicht** statt eines
nackten Bild-Loads:

- **‹ › Buttons** überblättern, **← → Pfeiltasten** ebenso,
  **Touch-Swipe** mobil; **Esc** oder Klick neben das Bild schließt.
- Caption mit Position + Dateiname („2 / 6 — capri.jpeg“).
- Nachbarbilder werden **vorgeladen** (flüssiges Blättern).
- Body-Scroll lockt während offen; ohne JS bleiben Thumbs normale Links
  (progressive enhancement).
- Auch im **Admin** — dort mit secret-scoped URLs, inkl. verborgener
  Bilder (nur im Admin sichtbar, public bleibt 404).
- Lightbox deckt pro Seite die 60 gerenderten Thumbs ab (Paginierung
  blättert weiter). Gerendertes JS per node --check validiert, 41 Tests
  grün.

---

## 1.22.1 — 2026-09-27

### Bugfix: `?name=` wird jetzt percent-dekodiert

Dateinamen wie `uniinfer-tu%40x.png` oder `PXL%20foto.jpg` landeten mit
`%40`/`%20` im Metadaten-Namen. `name` (throway-Upload, pics-Upload und
Galerie-Anzeigename) wird jetzt URL-dekodiert — Standard-Query-Verhalten.
1 Test neu, 40 grün. Reiner Bugfix → Patch-Bump.

---

## 1.22.0 — 2026-09-27

### Upload-Seite: ein Multi-Type-Uploader (Segmented Control)

Die Startseite hat jetzt **einen Uploader mit vier Typen** als Segmented
Control — nach aktueller Upload-UX-Praxis (per-file Status, Constraints
vor der Auswahl, Paste-Routing, stabiles Layout, ARIA-Tabs):

- **Files** (default): Drag & Drop / Klick / Paste wie gehabt — jetzt mit
  Constraint-Zeile („max 5 MB · lives 4h …") unter dem Panel.
- **Text** (ersetzt den „+"-Button): Textarea + filename/once/ttl/share
  direkt im Panel.
- **Link** (neu im UI): URL einfügen → server-seitiger Import
  (`POST /?url=`, API existierte schon, war nur UI-los).
- **Gallery**: Galerie-Name + listed + Drop/Paste von Bildern →
  **client-seitiges Downscaling auf ≤ 2048px WebP** vor dem Upload
  (10–20× weniger Bandbreite bei Handyfotos, EXIF-Rotation via
  createImageBitmap erhalten, GIFs unangetastet) → create-or-get der
  Galerie → sequenzielle Uploads mit **Per-File-Status** (queued /
  resizing / uploading / done ✓ / failed + Retry-Button pro Datei,
  429-Warteschleife). Nach dem Anlegen erscheinen Galerie-URL +
  **Admin-Link** mit Copy-Buttons (Einmal-Hinweis).

Details: Tab-Wechsel instant mit stabilem Rahmen, Panel-Zustände bleiben
beim Wechsel erhalten, Roving-Focus + Pfeiltasten (ARIA-Tab-Pattern),
aktiver Tab in der URL (Hash, Restore beim Laden), Paste-Routing
(Bilder → Gallery-Tab wenn aktiv, sonst Dropzone; Pastes in Formular-
felder werden nie gekapert). Mobile: Tabs scrollbar, Inputs volle Breite.
JS-Syntax per node --check geprüft; 39 Tests grün.

---

## 1.21.0 — 2026-09-27

### pics auf der throway-Startseite

Galerie-Anlegen ist jetzt Teil der Default-Site (`skale.dev/throway/`),
nicht mehr nur unter `/pics`:

- **Feature-Karte** in der Feats-Übersicht (Files / Bundles / Dirs / Pics)
  mit Link zum Galerie-Index.
- **Anlege-Formular** direkt unter den Upload-Controls: Name + „listed“-
  Checkbox + Button → `POST /pics?create=1` (gleicher Flow wie auf der
  pics-Seite, inkl. Einmal-Anzeige des Admin-Links).
- Nur UI-Integration, keine API-/Verhaltensänderung. 1 neuer Test
  (Homepage enthält Formular, Flow end-to-end) — 39 Tests grün.

---

## 1.20.0 — 2026-09-27

### pics: Multi-Galerie-Modell — jede:r kann Galerien anlegen (dirs-artig)

Aus *einer* Admin-Galerie (1.19.0) wird ein Verzeichnis beliebiger
Galerien — konzeptionell wie die throway-dirs: create-or-get-Namen,
unlistet per Default, `listed=1` für den öffentlichen Index, sliding
lifetime.

- **Anlegen**: `POST /pics?create=1[&name=<name>][&listed=1]` → JSON mit
  `id`, öffentlicher URL, **`admin_url` + `token` (genau einmal
  angezeigt)**. Dir-style Namen (`[a-z0-9-]`, 5–32 Zeichen, ≥1 Buchstabe,
  nicht reserviert) werden zum Schlüssel: `/pics/g/hochzeit-2026`
  (create-or-get, idempotent). Andere Namen sind Anzeigenamen auf frischer
  Hex-ID.
- **Token-Sicherheit**: Re-Create einer existierenden benannten Galerie
  liefert diese **ohne Token** zurück (`existed:true`) — Name erraten ist
  keine Admin-Übernahme.
- **Upload**: `POST /pics/g/<gid>?name=` (roh oder multipart-batch),
  sofort öffentlich, schiebt das Galerie-Ablaufdatum nach vorn.
- **Admin**: `GET/POST /pics/g/<gid>/<secret>` — hide/unhide/delete/up/down,
  `/json`-Listing inkl. hidden, Aktionen strikt auf Bilder der eigenen
  Galerie beschränkt (Cross-Galerie-Zugriff = No-op bzw. 404).
- **Superadmin**: der Env-Token (`THROWAWAY_PICS_ADMIN_TOKEN`) kuratiert
  zusätzlich **jede** Galerie (Betreiber-Pflicht bei Verstößen); ohne Env-Token gibt es keinen Superadmin, eigene Tokens funktionieren weiter.
- **Ablauf**: Bilder fest 90 Tage; Galerie lebt sliding 90 Tage ab letztem
  Upload, danach räumt der Sweep Galerie + Bilder gemeinsam ab.
- **Pool**: weiterhin ein gemeinsamer 20-GB-Pool über alle Galerien
  (voll → 507 Reject, nie Eviction).
- **Breaking** ggü. 1.19.0 (Feature war Stunden alt, 0 Bilder in Prod):
  `POST /pics` lädt nicht mehr in eine globale Galerie hoch, sondern
  braucht `?create=1` bzw. `POST /pics/g/<gid>`; alter Global-Admin-Route
  `/pics/<secret>` entfällt (Superadmin jetzt pro Galerie).
- Tests: 23 pics-Verhaltenstests neu/umgestellt (Gesamt 38 grün),
  `/api` + `/help/pics` + Docs aktualisiert.

---

## 1.19.0 — 2026-09-27

### pics — Event-Galerie (Upload, öffentliche Ansicht, Admin-Kuration)

Neues Feature-Set unter `/pics` (RFQ.md): eine kuratierte Bildgalerie für
Events — freier Upload für Besucher, sofort öffentlich, ein Admin mit
langlebiger Geheim-URL kuratiert (verbergen / löschen / neu sortieren).

- **Upload**: `POST /pics?name=bild.jpg` (roh) oder multipart (Batch).
  Recompression server-seitig: max 2048px, WebP q80, EXIF-Rotation beachtet,
  Originale verworfen. GIFs pass through (Animation bleibt). HEIC/AVIF via
  `pillow-heif`. Max 30 MB pro Bild.
- **Eigener Pool**: 20 GB in `ROOT/pics/` — voll = Uploads werden abgelehnt
  (507), niemals LRU-Eviction. Vollständig getrennt vom 100-MB-Werfen-Pool:
  `total_size()`, `_units()` und `evict()` sehen pics-Einheiten nie.
- **Lifetime**: fest 90 Tage, abgewickelt über `sweep()`.
- **Öffentliche Galerie**: HTML-Grid mit WebP-Thumbs (lazy), Paginierung,
  JS-Upload-Queue mit Retry + 429-Handling; JSON-Listing für Agenten.
- **Admin**: Geheim-Token als Pfad-Segment (`/pics/<secret>`, Env
  `THROWAWAY_PICS_ADMIN_TOKEN`, constant-time-Vergleich). Verbergen → 404
  für alle außer Admin; Löschen → Bytes+Meta+Thumb weg; Reihenfolge
  (up/down) persistent per `order`-Feld. Pool-Auslastungsanzeige.
- **Self-Service**: `/api` um pics_upload/pics_gallery/pics_image/pics_admin
  ergänzt; neues Help-Topic `/help/pics`; pics-Link in der Homepage-Nav.
- **Modularisierung (Schritt 1+2)**: pytest-Suite (34 Verhaltenstests,
  subprocess-basiert) als Regressionsnetz; neuer Code liegt als Modul
  `throway/pics.py` mit kleiner Schnittstelle (`get/post/sweep/api/HELP`)
  statt im Monolith. store.py nur an 8 Punkten minimal berührt.
- **Deploy**: Paket via `rsync` statt einzelner Datei (Ritual in AGENTS.md
  aktualisiert); neu: `pip install pillow-heif` auf lubu, Env
  `THROWAWAY_PICS_ADMIN_TOKEN` in der systemd-Unit setzen.

---

## 1.18.4 — 2026-09-21

### Download-once (Burn-after-Reading) als Option
- **„once“-Checkbox** in der Web-UI — für Upload und Create. Aktiviert
  löscht sich die Datei nach dem **ersten Download** selbst (zweiter GET →
  404).
- **Backend**: `&once=1` für Einzeldateien (roh-body + multipart). Setzt
  `once:true` im Meta; beim GET wird die Datei vor dem Senden entfernt
  (race-sicher, zweiter Zugriff bekommt 404). Nicht kombinierbar mit
  `&share=` (Dirs).
- Docs: `/api`-Spez, `/help/files`, `/help/limits`, `_home_help`, `API.md`,
  `AGENTS.md`, `README.md` um `&once=` ergänzt.

## 1.18.3 — 2026-09-21

### Share-Name wählbar (Upload & Create)
- **Share-Name-Feld** in der Web-UI — für Upload und Create. Optional einen
  einprägsamen Namen (z.B. `my-note`) wählen; der Inhalt landet dann unter
  `/d/<name>` (create-or-get, wie ein benannter Dir) statt unter einer
  zufälligen Hex-ID.
- **Backend**: `&share=<name>` für Einzeldatei-Uploads (roh-body und
  multipart). Nutzt die Dir-Mechanik: Sliding-Lifetime (default 7d, `&ttl=`
  clamped [4h,14d]), validiert wie benannte Dirs (5-32 Zeichen `[a-z0-9-]`,
  >=1 Buchstabe, nicht reserviert).
- Docs: `/api`-Spez, `/help/files`, `/help/limits`, `_home_help`, `API.md`,
  `AGENTS.md`, `README.md` um `&share=` ergänzt.

## 1.18.2 — 2026-09-21

### Create-Text hinter „+" neben Upload (statt Tabs)
- Die Tabs „Upload | Create" sind wieder raus — der bisherige Upload-Bereich
  bleibt unverändert. Stattdessen sitzt **neben dem Upload-Button ein kleines
  „+"**, das die Create-Text-Box ein-/ausklappt (Textarea + Name + Lebensdauer
  + Create-Button). Erneutes Klick auf „+" klappt sie wieder zu.

## 1.18.1 — 2026-09-21

### Create-Text + einstellbare Lebensdauer in der Web-UI
- **„Create“-Tab neben „Upload“**: In der Web-UI gibt es jetzt zwei Tabs —
  **Upload** (bisherige Dropzone) und **Create** (neuer). Im Create-Tab lässt
  sich Text direkt eintragen/pasten und per Klick als Datei hochladen
  (optional mit Name, z.B. `note.txt`). Der erzeugte Link ist sofort
  teilbar.
- **Lebensdauer setzbar**: Standard 4h, aber per Dropdown auf bis zu **14
  Tage (max)** verlängerbar — getrennt für Upload und Create. Der Wert wird
  als `&ttl=<h|d>` mitgeschickt.
- **Backend**: `&ttl=<h|d>` funktioniert jetzt auch für **Einzeldatei-**
  Uploads (roh-body und multipart), nicht nur für Dirs. Clamped auf
  `[4h, 14d]` (max 14 Tage), Default 4h. `expires_in`/`persistence`/`X-Expires`
  spiegeln die gewählte Lebensdauer.
- Docs: `/api`-Spez, `/help/files`, `/help/limits`, `_home_help`,
  `API.md` um `ttl=` für Einzeldateien ergänzt.

## 1.18.0 — 2026-09-19

### Agent-Hints überall (Konsistenz-Durchlauf)
- **Hint-Block auf allen Browser-Seiten** (bisher nur Dir-Listing):
  Bundle-Listing, `/d`-Browse, `/browse`-Files, Help-Index, Help-Topic und
  Dir-History bekommen denselben einklappbaren `<details class=agenthint>`-
  Block mit lauffähigen, absoluten curl-Zeilen. Neu als `_agent_hint()`-
  Helper (escaped selbst), CSS wanderte in `_BASE_CSS` (keine Duplikate).
- **`Link: <…/api>; rel="help"` Header** (RFC 8288) auf **allen JSON-
  Responses** (Listings, Upload-Result, Errors — via `_send`) und auf
  Datei-Downloads für Agent-UA (`_serve_file`): jede maschinenlesbare
  Antwort verrät nun, wo der Vertrag liegt.
- AGENTS.md: Selbst-Discovery-Absatz beschreibt die Hint-Blöcke jetzt
  seitenübergreifend inkl. Link-Header.

## 1.17.0 — 2026-09-19

- **Agent-Hint auf der Dir-HTML-Seite**: einklappbarer `<details>`-Block
  unter der Dateiliste mit lauffähigen curl-Zeilen (JSON-Listing via
  `-A curl`, Einzeldatei, `?zip=1`, PUT/PATCH-Edit, `/history`). Absolute
  URLs — jede Zeile überall copy-paste-bar. Für Menschen dezent
  eingeklappt, im Quelltext/Accessibility-Tree immer voll lesbar (kein
  Cloaking: auch für Menschen nützlich). Schließt die Lücke für Agenten,
  die mit Browser-UA auf der HTML-Seite landen; `-A curl`-Agenten bekommen
  weiterhin direkt das JSON-Listing.

## 1.16.0 — 2026-09-19

### Smartphone-UX (Mobile-First-Nachschlag für Browser-Seiten)
- **Viewport + theme-color überall**: alle HTML-Seiten (Dir-Listing, Bundle-Listing,
  Browse, Help, Help-Topic, History, Copy-for-Agents) hatten teils keinen
  Viewport-Meta → auf Smartphones zoome-out-Desktop-Layout. Jetzt durchgängig
  `<meta name=viewport>` + `theme-color` (einheitliche `_META_MOBILE`-Konstante).
- **Shared Base-CSS (`_BASE_CSS`)** für alle Sekundärseiten: Touch-Ziele ≥ 44px
  (Zeilen, Buttons, Back-Links), Dateinamen mit Overflow-Wrap/Ellipsis statt
  Überlauf, responsive Padding via `@media(max-width:560px)`.
- **Homepage mobil**: Upload-Button + Dir-Checkbox stapeln sich untereinander
  (voll breit, 46px), URL-Eingabefeld in der Result-Box mit 16px Font (verhindert
  iOS Auto-Zoom), kompaktere Dropzone, `touch-action:manipulation` auf Buttons.
- **Native Share-Sheet**: nach Upload erscheint auf Smartphones ein
  „⇗ share link"-Button (`navigator.share`) — Link direkt per WhatsApp/Mail teilen.

### Bild-Vorschauen (Thumbnails)
- **`?thumb=1`** auf Datei-URLs (Einzeldatei, Bundle-Datei, Dir-Datei): liefert eine
  kleine WebP-Vorschau (96px, quality 70, konfigurierbar via
  `THROWAWAY_THUMB_PX` / `THROWAWAY_THUMB_QUALITY`).
- **Hardware-schonend**: Thumbnail entsteht lazy beim ersten Request (Pillow,
  EXIF-Rotation beachtet — Handyfotos stehen richtig herum), wird als
  `<file>.thumb` next to the original gecacht (einmal CPU-Kosten, dann nur
  Lesezugriff), atomarer Replace gegen Races; Fallback auf Original-Bytes bei
  SVG/Nicht-Bild/Fehler. `loading=lazy` + `decoding=async`: Phones laden
  Thumbnails erst beim Scrollen und dann KBs statt MBs (1MB-JPEG → ~72B WebP).
- **Listings mit Vorschau**: Dir-, Bundle- und Browse-Listing zeigen für Bilder
  44px-Vorschaukästchen; menschenlesbare Größen (`1.0 MB` statt Bytes).
- **Aufräumen**: `.thumb`-Dateien zählen nie als Dateien in Listings/JSON/Zips,
  werden zusammen mit dem Original gelöscht (`_remove`, Sweep), Uploads mit
  reservierten Suffixen (`.meta/.history/.thumb/.thumbtmp`) neutralisiert
  (`_safe_name` hängt `_` an), direkter Zugriff auf Bookkeeping-Dateien → 404.

### Fixed
- **Zip sauber**: Dir-/Bundle-Zips enthielten bisher `<key>.history` (und hätten
  künftig auch `.thumb`-Caches mitgeliefert) — Zips enthalten jetzt nur die
  echten Nutzerdateien.
- **500er auf Legacy-Dir-Pfad behoben**: `GET /<dir-id>` (Bundle-Namespace, alte
  Dirs) crashte für Browser mit TypeError (`_dir_listing` bekam falsche Argumente).

### API-Notes
- `/api`: `download`, `download_bundle_file` und `get_dir_file` dokumentieren
  jetzt `?thumb=1`. Agents/JSON unverändert (keine Thumb-Einträge).

---

## 1.15.0 — 2026-09-17

- Repo-Versöhnung: die am Live-Dir entwickelten Features (Bundles/Zip/Minisites,
  Tags+browse, Agent-Endpoints, UA-Negotiation) zurück im main-Branch gemergt —
  Live-Stand == Git wieder.
- SEO: HTML-Head für Browser/Googlebot (Title, Description, Canonical, OpenGraph
  + og-image); Agenten erhalten weiter text/plain (UA-Negotiation).

## 1.14.0 — 2026-08-25

### Added
- **Tags on single files** (wie bisher schon bei Dirs): bei Upload und
  URL-Import per `&tag=<t>` (wiederholbar, max 5, `[a-z0-9-]`, 1–24
  Zeichen); stehen danach in der Upload-Response und in der File-Meta.
- **Tag-Update ohne Rewrite**: `POST /<id>?tag=a&tag=b&untag=c` ändert nur
  die Tags — Content und Expiry bleiben unangetastet.
- **`GET /browse`** — Filtern & Sortieren über alle lebenden Einzeldateien:
  `?tag=<t>[&tag=<t2>]` (UND-Filter), `&q=<substr>` (Name/Tag),
  `&sort=created|name|size|expires`, `&order=asc|desc`. JSON für Agents,
  HTML-Seite für Browser.
- Dokumentiert in `/api` (neue Endpoints `browse_files`, `tag_file`;
  Upload-Response mit `tags`) und `/help/files`.

---

## 1.13.0 — 2026-08-25

### Added
- **Import from URL**: `POST /?url=<encoded-url>[&name=<filename>]` — the
  server fetches the remote http(s) document itself and stores it like a
  normal upload (name from Content-Disposition / URL path, overridable via
  `&name=`; content type from response header, fallback via extension).
  Guard rails: max 5 MB, max 3 redirects (re-validated per hop), private/
  loopback/link-local/reserved hosts blocked (SSRF), 10s timeout.
- **URL as document format (`&link=1`)**: `POST
  /?url=<url>&link=1[&name=<name>]` stores the URL itself as a tiny,
  editable HTML redirect page — browsers are redirected via meta refresh,
  agents can `PUT`/`PATCH` it like any text file.
- Both documented in `/api` (new `import_url` endpoint) and `/help/files`.

---

## 1.12.3 — 2026-08-25

### Added
- **Build config**: alle wichtigen Betriebsparameter sind jetzt zentrale
  Konfigurationsvariablen am Dateianfang von `store.py` und per
  `THROWAWAY_*`-Env-Vars überschreibbar (z.B. im systemd-Unit):
  `THROWAWAY_ROOT`, `_POOL_BYTES`, `_MAX_FILE_BYTES`, `_RATE_LIMIT`,
  `_TTL_HOURS`, `_DIR_MIN_AGE`, `_DIR_MAX_AGE` (das 14d-Max),
  `_DIR_DEFAULT_AGE`, `_DIR_ABS_MAX`, `_HISTORY_LIMIT`, `_MAX_TAGS`.
  Defaults unverändert.
- **`/api`**: neues Feld `dir_ttl_seconds: {min, default, max}` — Agents
  können das 14d-Max nun direkt als Daten lesen statt aus Prosa zu raten;
  `create_dir.note` führt das MAX 14 days vorne an.

---

## 1.12.2 — 2026-08-25

### Changed
- **Docs: 14d dir-TTL-Maximum explizit gemacht** — AGENTS.md, API.md und die
  eingebetteten Agent-Texte (`/api`, `/help/limits`, write-for-agents)
  sagen jetzt ausdrücklich "**MAX 14 days**", damit Agents das Limit nicht
  nur aus der Clamp-Angabe erraten müssen.

---

## 1.12.1 — 2026-08-25

### Changed
- **AGENTS.md: Bumppush-Regel geschärft** — per Default ein **Patch-Release**
  (`x.y.z` → `x.y.z+1`); Minor für Features, Major für Breaking Changes.

---

## 1.12.0 — 2026-08-25

### Changed
- **Dirs: `ttl=` max raised from 7d to 14d.** `&ttl=` at dir creation is now
  clamped to `[4h, 14d]` (was `[4h, 7d]`). Default (no `ttl=`) stays 7 days;
  sliding behavior and the 30-day absolute cap are unchanged. Updated in the
  embedded help, `/api` spec, homepage copy, AGENTS.md, API.md, PRD.md,
  README.md.

## 1.11.0 — 2026-08-23

### Added
- **Paste-to-upload**: press **Ctrl+V** (or Cmd+V) anywhere on the homepage
  and any image on the clipboard is queued in the dropzone for upload — no
  need to save it to disk first. A page-wide `paste` listener grabs `file`
  items from the clipboard, wraps them in a named `File` (deriving a
  sensible name + extension from the MIME type, e.g. `pasted-…png`), and
  calls `dz.addFile()`. Text pastes are left untouched. Multiple pasted
  images queue together and upload in the same POST as any dropped files.

---

### Fixed
- **Homepage upload was completely broken** (click AND drop did nothing):
  the inline script had a JS syntax error (a ternary branch's `)` closed
  the outer paren, leaving `:d.bundle?` dangling), so the browser never
  ran any of it. Found via `node --check` on the extracted script.

### Changed
- **Homepage upload UI now uses [Dropzone.js](https://dropzone.dev)
  (5.9.3) via CDN.** Battle-tested click-to-browse + drag-and-drop with
  file previews, progress and per-file remove — replacing the hand-rolled
  dropzone. `maxFilesize` is injected from the server's `MAX_FILE`, so the
  client limit always matches the real one.
- **Homepage JS modularized**: small named functions (`esc`, `row`,
  `filesBlock`, `showResult`, …) instead of one nested string-concat
  expression; upload URL derives from `location.pathname`, so the page
  works under any mount point (root or `/throway` behind the proxy).
- Upload still sends **one multipart POST for the whole queue** → file,
  bundle, or dir (`?dir=1`) exactly as before. Result box unchanged.

### Note
- The homepage now loads Dropzone.js from jsDelivr; if the CDN is
  unreachable the upload card won't function (agents/curl unaffected).

---

## 1.9.4 — 2026-08-20

### Fixed
- **Homepage upload dropzone: drag-and-drop uploads now work.** The drop
  handler assigned the read-only `input.files = ev.dataTransfer.files` file
  list directly, which silently becomes an empty `FileList` in some
  browsers, so dropping a file onto the card showed an empty list and the
  upload reported "Choose at least one file". The handler now copies the
  dropped files into a fresh `DataTransfer` and assigns `input.files =
  dt.files`, the standard cross-browser technique (Chrome + Firefox).
  The file-picker path and direct API uploads already worked.
- **Version is now single-sourced from `store.py` `VERSION`.** The
  "Current version" line served on the releases page is derived from the
  code constant at request time, so it can never drift from the running
  build.

---

## 1.9.3 — 2026-08-20

### Fixed
- **Dir files with spaces in their names now fetch correctly.**
  `GET /d/<key>/<file>` (and `PUT`/`PATCH`/`DELETE`) now URL-decode the
  filename segment before matching, so a `%20` in the request matches the
  literal space in the stored name. Previously these returned `404` even
  when the filename was correctly percent-encoded; only space-free names
  worked. Same fix applied to per-file fetches from bundles.
- **Dir/bundle listings now return URL-encoded `files[].url` values**
  (e.g. `%20` instead of a raw space), so the URLs the server hands back
  actually work when fetched by programmatic consumers.

---

## 1.9.1 — 2026-08-18

### Changed
- **Homepage stats: two cards** — each shows files + size. Card 1 is the
  current live state ("now"); card 2 is activity since this server started
  ("since start"), a RAM-only counter reset on each restart. Replaces the
  old four cards (files now / stored / files ever / uploaded ever).

---

## 1.9.0 — 2026-08-18

### Changed
- **Unified the two dir types into one concept.** Mutable dirs (`/<dirid>`,
  sliding 4h/24h) and named dirs (`n/<name>`) are now a single **dir** under
  `/d/<key>`, addressable by an opaque id or a memorable name. One storage
  layout, one TTL model (fixed lifetime, default 7 days, `ttl=` clamped to
  [4h, 7d]), no duplicated code.
- All dir endpoints moved under `/d/`: `POST /d/<key>` (add files),
  `GET /d/<key>` (listing), `GET /d/<key>/<file>`, `PUT`/`PATCH`
  `/d/<key>/<file>` (edit/append), `DELETE /d/<key>[/<file>]`,
  `GET /d` (list `listed=1` dirs).
- **Edit history per dir.** `GET /d/<key>/history` returns the last
  `HISTORY_LIMIT` (50) entries, newest first — date, file, action
  (`add`|`put`|`append`|`delete`) and byte deltas. Lightweight by design:
  no full-text versions, no revert. JSON for agents, HTML for browsers.
- Removed the old `n/` namespace and the short-lived mutable dirs; existing
  real dirs were migrated from `n/<name>` to `d/<name>`.
- Responses carry `editable` (per file) and a `persistence` block (`type`,
  `expires_at`, `extendable_by`, `max_age`) so agents can discover
  editability and lifetime from the response instead of guessing.

---

### Changed
- **Canonical URL is now `https://skale.dev/throway`.** The front door moved
  to amd2 (`158.180.42.218`), which proxies `/throway/` to lubu and
  terminates TLS. `skale.dev` and `www.skale.dev` both point there; the root
  `/` redirects to `/throway/`.
- `PUBLIC_BASE` default is `https://skale.dev/throway`; all generated URLs
  (upload responses, dir/named-dir listings) use it. The old
  `https://lubu.skale.dev/throway` still works via the env override on lubu.
- Docs (AGENTS/API/README/PRD) updated to the new canonical URL.

---

## 1.6.1 — 2026-08-12

### Changed
- **Homepage now returns a structured `--help` summary to agents.** Curling
  the root (`GET /throway/` as a non-browser client) returns a compact usage
  overview plus pointers to where to get more — the full guide
  (`/write_for_agents`), the API index (`/api`), and per-topic help
  (`/help`, `/help/<topic>`). ~1 KB instead of the full ~5 KB blob.

---

## 1.6.0 — 2026-08-12

### Added
- **Modular, API-gatherable help** (`/help`). Instead of one giant
  copy-paste blob, help is split into topics served individually at
  `/help/<topic>` (`overview`, `files`, `bundles`, `dirs`, `named_dirs`,
  `view`, `edit`, `delete`, `limits`, `contract`).
  - `GET /help` → JSON index of topics (for agents) or an HTML list (browsers).
  - `GET /help/<topic>` → that topic as plain text (agents) or a rendered
    page (browsers). Unknown topics → 404.
  - Agents fetch only the pieces they need instead of one big blob.
- **Single source of truth**: the `/write_for_agents` description and the
  `/help/*` topics are assembled from the same `HELP` dict — no duplication.

---

## 1.5.0 — 2026-08-12

### Added
- **Named dirs** (`/n/<name>`). A mutable dir addressed by a memorable name
  instead of an opaque hex id, so a team of agents can remember and reuse one
  shared dir.
  - **Create-or-get**: `POST /?dir=1&name=<name>` is idempotent — any agent
    calling the same create converges on the shared dir.
  - **Naming ruling**: 5-32 chars, `[a-z0-9-]`, must contain a letter, no
    reserved words (`api`, `index`, `n`, `releases`, `llms`, `store`, …).
  - **Create flags** (immutable at create): `&listed=1` (appears in `GET /n`),
    `&tag=<t>` (up to 5 discoverability tags), `&ttl=<h|d>` (fixed lifetime).
  - **Fixed lifetime**: `expires_at` set at creation (default 7 days, `ttl=`
    overrides, clamped to [4h, 7d]) and **never moves** — add/edit/delete do
    not extend it.
  - **`updated_at`** tracks last add/edit/delete (does not affect lifetime).
  - **Full CRUD** on `n/<name>`: add files, fetch, zip, PUT/PATCH text edit,
    delete file or whole dir.
  - **Listing `GET /n`** (only `listed=1` dirs): filter by `?q=` (name/tag
    substring), `?created_after/before`, `?updated_after/before`; sort by
    `?sort=created|updated|name&order=asc|desc`. JSON for agents, HTML for
    browsers.
  - **Privacy**: unlisted by default; names never enumerated outside `GET /n`.

---

## 1.4.2 — 2026-08-12

### Fixed
- **Dir/bundle listing 404s in a browser.** The HTML listing pages for dirs
  and bundles (served at `/throway/<id>` with no trailing slash) now inject a
  `<base href="/throway/<id>/">` tag, so relative links (`a.txt`, `b.txt`)
  resolve against the dir/bundle directory instead of the parent path.
  Previously clicking any item in a dir or bundle listing 404'd.

### Changed
- `PUBLIC_BASE` is now overridable via the `THROWAWAY_PUBLIC_BASE` env var
  (default `https://skale.dev/throway`), making it easy to switch the public
  URL without editing code.

---

## 1.4.1 — 2026-08-12

### Changed
- Polished the web UI across all pages: a clean white design with drag &
  drop upload, one-click URL copy, a "create a dir" toggle, feature cards,
  and a stats grid on the landing page. Releases and bundle/dir listing
  pages match the same minimal white look.

---

## 1.4.0 — 2026-08-12

### Added
- **Mutable dirs.** Create a dir (`POST /?dir=1`), keep adding files to it
  (`POST /<dirid>`), and it's deleted **4h after the latest upload** (capped
  at 24h total). `GET /<dirid>` returns a JSON listing to agents / an HTML
  page to browsers; `?zip=1` downloads the whole dir; files are fetched and
  deleted individually.

### Fixed
- **Bundle sub-resource 404s in a browser.** A bundle's `index.html` is now
  served with an injected `<base href="/throway/<id>/">` tag, so relative
  URLs (`style.css`, `app.js`, images) resolve against the bundle directory
  instead of the parent path. Previously every multi-file bundle rendered
  unstyled/broken in a browser.

---

## 1.3.0 — 2026-08-12

### Fixed
- **Per-IP rate limiting.** The rate limiter now keys on the real client IP
  (via `X-Forwarded-For` / `X-Real-IP` set by nginx) instead of the socket
  peer, which behind nginx was always `127.0.0.1`. Previously the whole
  service shared one 100 req/min bucket — a single busy agent could exhaust
  it for everyone. Each real IP now gets its own bucket.
- **Memory-safe bundle downloads.** The bundle zip is streamed to a temp file
  and out in chunks instead of being built entirely in RAM. A bundle near the
  pool limit no longer allocates ~100 MB of memory per request.
- **Total bundle size cap.** A bundle can no longer exceed the 100 MB pool —
  returns `413` during upload instead of briefly blowing past the limit.

## 1.2.0 — 2026-08-12

### Fixed
- **Bundle MIME sniffing.** Bundle parts now get their content type from the
  file extension (like single-file uploads), so `.css`, `.js`, `.svg`, etc.
  serve correct MIME types instead of `application/octet-stream`. Browsers no
  longer block stylesheets/scripts in styled bundles.
- **HEAD requests.** `HEAD /throway/<id>` (and other routes) now return `200`
  with correct headers and `Content-Length` and no body, instead of `501`.

## 1.1.0 — 2026-08-12

### Added
- **Bundles.** Upload 2+ files in one multipart `POST` to create a bundle under
  a single URL. Browsers get `index.html` rendered inline (a real throwaway
  website); agents get a zip; each file is served at `/throway/<id>/<file>`.
  The whole bundle shares one 4-hour expiry and is evicted as one unit.
- **Inline rendering for text-like types.** Images plus text, HTML, JSON, PDF,
  SVG, and JavaScript now render inline in the browser; `?download=1` forces a
  download. Text responses include `charset=utf-8`.

### Fixed
- **Base URL.** Dropped the dead `:8001` port; the service is now reached at
  `https://lubu.skale.dev/throway`.

## 1.0.0 — 2026-08-10

### Added
- Initial release. A disposable, open, short-lived file store.
- Upload a single file (raw body or multipart) → 4-hour URL.
- Images render inline; other files download; `?download=1` forces download.
- Text files editable via `PUT` (replace) and `PATCH` (append); images immutable.
- Rolling 100 MB pool (oldest evicted first), 5 MB max file, 100 req/min per IP.
- Machine-readable contract at `/api` and agent descriptions at
  `/write_for_agents` and `/copy_for_agents`.
