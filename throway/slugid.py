"""slugid — sprechende Objekt-IDs: slug-slug-slug statt hex (1.67.0).

Öffentliche Objekt-IDs (Files, Bundles, unbenannte Dirs, Pics-Galleries,
Pics) sind drei unterschiedliche Wörter aus der Wordlist, '-'-gejoined
("swift-river-otter") — lesbare URLs wie in SOTA-Apps (Heroku,
GitHub-Repo-Suggestions, Vercel). Geheimnisse (write/gallery-admin/retain/
session token) bleiben bewusst secrets.token_hex — Slugs sind *lesbar*,
nicht geheim.

Trade-off (dokumentiert, bewusst gewählt): 4096 Wörter, 3 distinct →
log2(4096*4095*4094) ≈ 36 bit pro ID. Hex-16 hatte 64 bit. Kurzlebige
Objekte (Default 4 h), unlisted-by-default, rate-limited — derselbe
Trade-off wie alle Slug-Apps; Entropie-Grade Geheimnisse sind Tokens,
nicht Objekt-IDs.

new_id(exists=) retryt gegen den exists-Callback (Kollision: Objekt
unter dem Key existiert schon) und fällt nach MAX_TRIES auf token_hex
zurück — die Generierung scheitert nie hart.

Reine Mechanik: Wordlist-Datei (slugwords.txt, neben dem Modul, generiert
via scripts/gen-slugwords.py) + Generator + Muster-Erkennung. Routing und
Storage gehören den Namespace-Modulen (dirs, pics) bzw. store.py; diese
Datei importiert nichts aus dem Paket (keine Zyklen).
"""
import os
import re
import secrets

_WORDFILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "slugwords.txt")
SLUG_RE = re.compile(r"[a-z]{3,7}(?:-[a-z]{3,7}){2}")
LEGACY_HEX_RE = re.compile(r"[0-9a-f]{16}")
MAX_TRIES = 64
_words_cache = None


def _words():
    """Wordlist (lazy, validiert): ≥1000 unique Wörter ^[a-z]{3,7}$."""
    global _words_cache
    if _words_cache is None:
        with open(_WORDFILE, "r", encoding="utf-8") as f:
            ws = [ln.strip() for ln in f
                  if ln.strip() and not ln.startswith("#")]
        if (len(ws) < 1000 or len(set(ws)) != len(ws)
                or any(not re.fullmatch(r"[a-z]{3,7}", w) for w in ws)):
            raise RuntimeError(
                "slugwords.txt corrupt — regenerate via scripts/gen-slugwords.py")
        _words_cache = ws
    return _words_cache


def new_id(exists=None):
    """Fresh slug-slug-slug id. exists(sid) -> True heißt belegt, dann
    retry; nach MAX_TRIES Fallback auf legacy hex (scheitert nie hart).
    3 distinct Wörter: sample ohne Zurücklegen — kein "river-river-otter"."""
    ws = _words()
    rng = secrets.SystemRandom()
    for _ in range(MAX_TRIES):
        sid = "-".join(rng.sample(ws, 3))
        if exists is None or not exists(sid):
            return sid
    return secrets.token_hex(8)


def is_slug(s):
    """True wenn s wie eine generierte Slug-ID aussieht (wort-wort-wort,
    3-7 a-Zeichen pro Wort)."""
    return bool(s and SLUG_RE.fullmatch(s))


def is_opaque_id(s):
    """True für generierte Objekt-IDs: legacy hex-16 (vor 1.67.0 erzeugt,
    leben bis zu 14d weiter) oder slug-slug-slug (1.67.0+)."""
    if not s:
        return False
    return bool(LEGACY_HEX_RE.fullmatch(s)) or is_slug(s)
