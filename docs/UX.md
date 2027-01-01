# UX-Styleguide

So sehen die Seiten von throway aus und so sprechen sie. Gilt für alles, was throway selbst
anzeigt, nicht für hochgeladene Seiten. Der Code dazu steht in `throway/theme.py`.
`tests/test_styleguide.py` prüft, was sich prüfen lässt.

## Grundsätze

1. **Der Link ist das Ziel.** Datei hinein, Link heraus. Alles andere darf diesen Weg nicht bremsen.
2. **Weniger ist besser.** Ein Wort, ein Satz oder ein Knopf, der nichts ändert, fällt weg.
3. **Vorgabe statt Frage.** Jede Option hat einen guten Startwert und lässt sich nachher ändern.
4. **Die Seite gehört dem Leser.** Klicken, markieren und kopieren gehen immer. Besondere Gesten
   brauchen eine Taste oder einen Knopf.
5. **Ein Ding, ein Name, ein Aussehen.** Gleiche Funktion heißt und wirkt auf jeder Seite gleich.

## Marke

- Das Zeichen ist `throway` mit dem **blauen Punkt**. Der Punkt ist immer rund und immer blau.
- Der Slogan lautet überall gleich: *Disposable File Sharing, Temp URLs & Agent API*. Einzige
  Quelle ist `theme.SLOGAN`.
- Der Punkt kehrt im Ablagefeld als Ziel wieder. Mehr Schmuck gibt es nicht.

## Farbe

Tinte auf Papier. Nur die Namen aus `theme.TOKENS` benutzen, nie feste Farbwerte.

| Name | Hell | Dunkel | Wofür |
|---|---|---|---|
| `--bg` | `#fff` | `#121211` | Seite |
| `--card` | `#f7f7f5` | `#1b1b1a` | Ablagefeld, Code |
| `--ink` | `#141414` | `#f2f2ef` | Text |
| `--muted` | `#62625d` | `#a5a59e` | Nebensachen, Symbole |
| `--line` | `#dcdcd7` | `#373734` | Linien |
| `--brand` | `#2563eb` | `#60a5fa` | Marke, aktiver Reiter, Fokus, „hier passiert etwas“ |
| `--accent` / `--on` | `#141414` / `#fff` | `#f2f2ef` / `#141414` | gefüllter Knopf und seine Schrift |
| `--danger` | `#b42318` | `#ff8f80` | Fehler und Löschen |
| `--ok` | `#15703c` | `#6fcf97` | Erfolg |

- Blau ist nie Dekoration und nie die Farbe eines normalen Knopfs.
- Bedeutung steht nie nur in der Farbe, immer auch im Wort oder Symbol.
- Ausnahmen mit eigenen Farben: Galerie-Einbettung, Bildansicht, E-Mails.

## Schrift

Systemschrift, für Code und Links die Festbreitenschrift `--mono`. Nur diese Größen:

| Größe | Wofür |
|---|---|
| `.8rem` | Zähler, Version |
| `.85rem` | Angaben, Hinweise, Optionen |
| `.95rem` | Navigation, Knöpfe, Untertitel |
| `1rem` | Text und Eingaben (am Handy nie kleiner, sonst zoomt iOS) |
| `1.08rem` | Zwischenüberschrift |
| `1.2rem` | Hauptzeile im Ablagefeld |
| `1.5rem` | Logo |
| `clamp(1.5rem, 3.6vw, 1.95rem)` | Überschrift, eine je Seite |

Auf der Startseite ist das Logo größer (`2.15rem`, am Handy `1.85rem`). Dort ersetzt der Slogan die Überschrift.

## Form und Abstand

- **Linien statt Kästen.** Listen trennt eine Linie. Nur das Ablagefeld hat einen Rahmen.
- **Keine Pillen.** Status und Schlagwörter sind Text. Ausnahme: Nadeln und Zähler der Kommentare.
- Ecken `--r` (6px), der Rahmen des Ablagefelds 12px.
- Spalte 760px, Rand 1.5rem, am Handy 1rem. Nichts ragt seitlich heraus (geprüft bei 390px).
- Tippflächen mindestens 44px, in dichten Reihen 38px breit.

## Bausteine

- **Knopf:** höchstens ein gefüllter je Ansicht, für den nächsten Schritt. Weitere haben einen Rand
  (`btn small`) oder sind Symbole.
- **Symbol:** Lucide über `theme.icon()`, Strich 1.75. Immer mit `theme.label()`, das gibt den
  Namen beim Überfahren und für Screenreader. Ein Symbol hat überall dieselbe Bedeutung.
- **Kopf:** Seiten von throway tragen das Logo mit `Public` und `Help`. Ein geöffnetes Objekt trägt
  stattdessen die Leiste: links zurück, rechts Aktionen, ganz rechts `Copy link`.
- **Liste:** Vorschau oder Symbol (44px), Name, darunter Angaben mit ` · `, dann Symbole.
- **Optionen:** eine kleine Zeile, überall gleiche Reihenfolge: `Keep`, `Views`, `Public`,
  `Comments`, `Folder`, `Custom link`. Nachher ändern geht mit denselben Namen.
- **Leer:** ein Satz, was fehlt, und wenn möglich der Weg dorthin.
- **Für Agenten:** zugeklappt am Seitenende, `For scripts and agents`.
- **Hilfe:** oben drei bis fünf einfache Sätze (`throway/helptext.py`), die Technik zugeklappt darunter.
  Agenten bekommen nur den technischen Text.

## Verhalten

- **Sofort:** Hochladen beginnt beim Ablegen, ohne weiteren Knopf.
- **Antwort am Ort:** Nach dem Kopieren wird das Symbol für knapp zwei Sekunden zum Haken. Keine
  Meldungen in der Ecke.
- **Vergängliches zeigt seine Zeit:** Läuft etwas ab, sieht man den Ablauf.
- **Löschen fragt nach** und nennt, was verschwindet.
- **Nichts Getipptes geht verloren,** auch nicht bei Fehler oder Wartezeit.
- **Kommentieren ist eine bewusste Geste:** Cmd/Strg-Klick oder `+`. Bearbeiten ist getrennt davon:
  Stift oder `e`.
- **Escape** schließt das oberste Fenster.
- Übergänge 0,15 s. Bei reduzierter Bewegung keine.

## Sprache

Oberfläche: Englisch, einfach, Satzschreibung. Dokumentation: Deutsch oder Englisch.

- Knöpfe sind Verben: `Add files`, `Copy link`, `Send report`.
- Kein Punkt nach einem Knopf oder einer Überschrift, einer nach ganzen Sätzen.
- Zahlen kurz: `30 MB`, `4h`, `expires in 4 hours`.
- Fehler sagen, was los ist und was hilft. Keine Entschuldigung, kein Ausrufezeichen.
- Seitentitel: `Name — throway`. Geöffnete Dateien tragen nur ihren eigenen Namen.

| Sagen | Nicht sagen |
|---|---|
| folder | dir, directory, workspace |
| files | bundle (nur in API und Hilfe) |
| note | paste, scratchpad |
| Public | listed, list publicly |
| Keep | TTL, lifetime |
| Views | once, burn |
| Custom link | slug, link name |
| Log in, passphrase | sign in, password |

In der API bleiben die alten Namen, sie sind Vertrag.

## Vor jedem Release mit sichtbarer Änderung

1. Bei 1000px und 390px ansehen, hell und dunkel.
2. Nur mit der Tastatur bedienen: Fokus sichtbar, Reihenfolge sinnvoll.
3. Gibt es das schon woanders? Dann denselben Baustein und dasselbe Wort nehmen.
4. Was kann weg?
