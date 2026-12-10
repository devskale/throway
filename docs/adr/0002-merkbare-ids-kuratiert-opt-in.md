# ADR: Merkbare URLs — kuratierte Drei-Wort-IDs, Opt-in für Agents

**Status:** angenommen (1.68.0) · **Datum:** 2026-12-10 · **Bezug:** 1.67.0 → 1.68.0

## Kontext

Anstelle von `secrets.token_hex(8)` (`ed06873a53ece97e`) sollen
öffentliche Objekt-URLs merkbar sein — „slug-slug-slug", wie es andere
SOTA-Apps machen. 1.67.0 setzte das zuerst als Frequenz-Wörterbuch um
(google-10k, `^[a-z]{3,7}$`): heraus kam `stock-uni-cuts`,
`wish-thehun-monitor`, `debut-tube-server`, `asus-tyler-locking`,
`levitra` — lesbar, aber ohne grammatischen Sinn, mit Marken- und
Personennamen, „kindersicher" nur per Denylist.

SOTA-Check (Hans, 2026-12-10):

| Wer | Muster | Erkenntnis |
|---|---|---|
| Docker (2013) | adjective_scientist | Urvater der Lesbarkeit |
| Netlify | erst Docker-Listen, 2022 eigene: positive Adjektive + Desserts/Tiere/Mythen; heute luminous-tiramisu-0f8d4f | + Hex-Suffix, weil Wortraum kollidiert |
| Glitch (friendly-words) | predicate-object, „grammatical sense" | Pairings müssen kindersicher sein → kuratierte Listen, keine Wörterbuch-Dumps |
| Ubuntu/Multipass (petname) | adverb-adjektiv-tier, Trennzeichen `-` | 2–3 Wörter Standard |
| magic-wormhole | 4-purple-sausages, phonetisch-distinkte Liste, 16 bit | Ausgleich über PAKE (1 Raten pro Versuch); „single-use, muss nicht memoriert werden" |
| Libs (hrid, human-ids, memorable-ids) | adj-(farbe)-noun(-zahl), „collision-aware" | alle mit Kollisionslogik |

Drei Takeaways: (1) kuratierte Listen mit grammatischem Sinn statt
Wörterbuch. (2) Alle fügen bei Skalierung einen Hash/Zahl hinzu —
throway ist kurzlebig mit wenigen Live-Objekten, drei Wörter ohne Suffix
reichen, Kollision → neu würfeln. (3) Lesbar = wenig Entropie. Wormhole
fängt das mit PAKE ab, eine öffentliche URL kann das nicht → drei statt
zwei Wörter, Rate-Limit als Wächter, und Opt-in für die API.

## Optionen

### A — Hex-16 bleibt (Status quo vor 1.67.0)
- **Für:** 64 bit, nichts zu erklären.
- **Wider:** URLs sind am Telefon nicht übertragbar; jeder UI-Text
  braucht „kopiere den Link".

### B — Wörterbuch-Slugs für alle (1.67.0)
- **Für:** 36 bit aus 4096 Wörtern, drei Wörter, kein Suffix.
- **Wider:** Takeaway 1 verfehlt (`levitra`); Slug ist für Agents
  Default — Takeaway 3 verfehlt; Massen-Objekte bekommen die kleine
  Entropie.

### C — Kuratiert, drei Slots, Opt-in für Agents (1.68.0)
- **Für:** grammatischer Sinn und Kindersicherheit von Konstruktion her
  (Kopf immer Tier, Mitte immer Natur, Adjektiv positiv/neutral);
  Browser-Uploads bekommen lesbare URLs, Agents entscheiden (`?slug=1`);
  hex bleibt für alles Skriptierte die Default-Entropie.
- **Wider:** ~2^26 statt 2^36 — der Adressraum ist 1000× kleiner.

## Entscheidung

C. `throway/slugid.py` hält drei Hand-kuratierte Listen im Code (so wie
Docker/petname/friendly-words): **ADJECTIVES** (417) × **SCENES** (280:
Orte, Gewächse, Tageszeit, Wetter) × **ANIMALS** (464) →
`luminous-steppe-ostrich`, `breezy-garden-quokka`. Self-Check beim Import
(Format, Disjunktheit, Denylist), `scripts/check-slugwords.py` als
Wächter nach Pflege (optional mit Wörterbuch gegen Tippfehler).

- **Erzeugung:** Browser (UA-Heuristik) → Slug; Agent → hex-16;
  `?slug=1` / `?slug=0` überschreibt in beide Richtungen; ungültiger
  Wert → 400. Gilt für Files, Bundles, unbenannte Dirs, unbenannte
  Galleries, Pic-IDs. Benannte Dirs/Galleries (`?name=`) sind
  User-Wahl und bleiben Namen (`generated=` am Aufrufer, nicht am
  Muster geraten).
- **Kollision:** `exists=`-Check im jeweiligen Storage-Namespace,
  neu würfeln, nach 64 Versuchen Fallback hex — nie scheitern, nie Suffix.
- **Erkennung:** `is_slug` = jedes `wort-wort-wort` (3–11 Buchstaben);
  damit bleiben hex-16, 1.67.0-Wörterbuch-Slugs und 1.68.0-Slugs
  addressierbar, bis die Objekte ablaufen (≤ 14 d).
- **Wächter:** `_rate()` steht an allen Methoden (100 req/min/IP; nur
  Thumbnails gratis) — ein Scanner läuft nach 100 Versuchen in 429.

## Konsequenzen

- **Entropie, ehrlich:** 54 M ≈ 2^25,7 (petname ≈ 2^26, Docker ≈ 2^14).
  Ein Scanner an der Rate-Limit-Grenze rät 6000 IDs/h; Treffer pro
  Stunde ≈ Live-Objekte / 54 M × 6000 — bei 1000 Live-Objekten ~0,1
  (ein Treffer in ~9 h pro IP), bei hex vernachlässigbar. Deshalb:
  Agents default hex, und wer Schutz meint, nimmt `?write=1` oder
  Retention — nicht eine URL.
- **Adressraum pflegen:** Listen nur vergrößern (nie Wörter entfernen,
  solange 1.68.0-Objekte leben können); `check-slugwords.py` im
  Release-Lauf.
- **Kein Suffix, solange die Live-Zahl klein ist.** Wird throway
  dauerhaft > 10^5 Live-Objekte haben: viertes Wort oder Hash-Suffix
  (Netlify-Weg) — dann `is_slug` erweitern, nie einengen.
- **UI:** Die Homepage zeigt Browser-Uploads künftig mit Slug; ein
  Toggle „lesbar / zufällig" ist ein Folge-Issue (rein `slug=0/1`).
