# ADR: User-HTML auf eigenem Host — Subdomain oder Zweitdomain

**Status:** vorgeschlagen (Entscheidung offen, Issue `user-content-hostname`) · **Datum:** 2026-12-11 · **Bezug:** 1.70.0 → 1.71.0 → 1.72.0

## Kontext

Am 11.12.2026 stand `skale.dev/throway/` in Googles Safe-Browsing-Liste
(Social Engineering): ein anonymer 1271-Byte-Quishing-Upload
(`/throway/7b7408c0cdc96b37`, 10.12. 16:56), binnen einer Stunde von
mindestens neun IPs aus verschiedenen Ländern mit dem iPhone aufgerufen.
Google listete den Pfad, nicht den Host — `skale.dev/` blieb erreichbar.
Das war Googles Entscheidung, nicht unsere.

Was seitdem steht: 1.69.2 `noindex`; 1.70.0 CSP-Sandbox, nosniff und der
anonyme HTML-Guard (403 auf Formulare, Passwortfelder, Redirects); 1.71.0
rendert HTML nur mit Identität; 1.72.0 meldet der Watchdog den Status.
Jede Schicht senkt die Wahrscheinlichkeit — keine nimmt der Firmendomain
das Restrisiko ab:

- Die Listung hängt am Auslieferungsort. Solange User-HTML unter
  `skale.dev` liegt, kann die nächste Liste den Host treffen, nicht nur
  den Pfad.
- Google kann eine Site zum **Repeat Offender** erklären (30 Tage keine
  Überprüfungen über die Search Console). Für `skale.dev` hieße das: die
  Firmenseite einen Monat rot.
- Missbrauch mit einem legitimen Account passiert die Identitäts-Schwelle.

Die Bausteine sind bekannt: Wildcard-DNS existiert (`*.skale.dev` →
158.180.42.218), ein Zertifikat nicht (TLS endet auf `amd2`, SAN nur
`amd2.skale.dev` / `amd2.mooo.com`); `THROWAWAY_PUBLIC_BASE` ist reine
Konfiguration (kein hartkodierter `/throway/`-Pfad im Server-Code);
`comments.js` leitet den Endpunkt aus dem Seitenpfad ab.

## Optionen

### A — Status quo: Apex-Pfad `/throway/`
- **Für:** nichts zu tun; alle Links bleiben.
- **Wider:** das Restrisiko liegt dauerhaft auf der Firmendomain; der
  Repeat-Offender-Fall trifft `skale.dev/` selbst.

### B — Subdomain (`throway.skale.dev` oder `files.skale.dev`)
- **Für:** Listungen gelten pro Host; `skale.dev` und die anderen
  Subdomains bleiben außerhalb. Wildcard-DNS ist vorhanden, ein Zertifikat
  genügt. Bestehende `/throway/`-Links können eine Übergangszeit lang als
  Alias mitlaufen (Agents: Redirect; Browser: bis zur Entlistung weiter
  rot).
- **Wider:** dieselbe registrable Domain — Repeat Offender gilt pro Site
  (Host), ein verbrannter Name bleibt aber an der Marke sichtbar; zwei
  Namen für ein Produkt.

### C — Zweitdomain für Wegwerf-Inhalt
- **Für:** vollständige Isolation der registrable Domain; ist der Name
  verbrannt, wird er getauscht, statt dass die Firma trägt; Trennung von
  Marke und Wegwerf-Inhalt wie bei `github.io`, `netlify.app`, `t.co`.
- **Wider:** eine Domain mehr (rund 10–20 € im Jahr, DNS bei All-Inkl),
  dieselbe technische Arbeit wie B, plus die Markenfrage (wie heißt der
  Host?).

## Entscheidung

Offen. Empfehlung: **C; B nur als Zwischenschritt, falls die Zweitdomain
nicht kurzfristig verfügbar ist.** Dieser ADR wird mit der Entscheidung auf
„angenommen" gesetzt; Umsetzung und Reihenfolge stehen im Issue
`user-content-hostname`.

Unabhängig von der Wahl: Startseite, Help und `/api` können getrennt von
den User-Objekten liegen (eigener Host je Gruppe) — dann überlebt die
Startseite auch eine hostweite Listung. Das ist ein Folgeentscheid, kein
Teil dieses ADR.

## Konsequenzen

- **Zertifikat zuerst:** ohne SAN für den neuen Host ist nichts machbar.
  Zu klären, wie `skale.dev` heute auf `amd2` ausgestellt und erneuert
  wird (dort haben die Agenten keinen SSH-Zugang).
- **Umzug:** nginx-Block, `THROWAWAY_PUBLIC_BASE` im Drop-in, Restart;
  Doku (AGENTS „Base URL", API.md, README), visualize `share` (Basis),
  Issues-Skill (Bootstrapping aus dem `skale.dev/throway`-Snapshot),
  `validate-live --base`.
- **Bestandslinks:** laufen über den Alias oder laufen ab (Dirs 7 d,
  retained bleibt); `share --update` schreibt auf den neuen Host.
- **Watchdog:** beobachtet künftig den neuen Host (1.72.0 prüft heute den
  Host aus `PUBLIC_BASE`).
