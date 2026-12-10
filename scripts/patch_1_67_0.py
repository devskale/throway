#!/usr/bin/env python3
"""1.67.0 — Slug-IDs: slug-slug-slug statt hex für öffentliche Objekt-URLs.

Neu: throway/slugid.py + slugwords.txt (generiert via scripts/gen-
slugwords.py). Files/Bundles/unbenannte Dirs/Pics-Galleries/Pics bekommen
lesbare IDs ("sight-marco-rugby"), Geheimnisse (write/gallery-admin/
retain/session token) bleiben token_hex. dirs.is_hex_id → is_opaque_id
(legacy hex-16 bleibt gültig — Objekte leben bis 14d weiter), create()
name-first (existierender Entry gewinnt create-or-get auch bei slug-
förmigen Namen). pics._HEX → _ID (slug|hex-Muster, path-safety bleibt).
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch import apply


def _iap(path, edits):
    """Idempotenter apply: bereits angewandte Edits (new schon im Source)
    werden übersprungen, damit ein abgebrochener Lauf fortsetzbar ist."""
    cur = open(path, encoding="utf-8").read()
    todo = [(o, n, l) for (o, n, l) in edits if n not in cur]
    if todo:
        apply(path, todo)
    else:
        print(f"{path}: nichts zu tun (bereits gepatcht)")


# --- throway/dirs.py -------------------------------------------------------
_iap("throway/dirs.py", [
    # Import (kein Zyklus: slugid importiert nichts aus dem Paket)
    ("from throway import og, retain",
     "from throway import og, retain, slugid", "dirs import slugid"),

    # is_hex_id → is_opaque_id (legacy hex bleibt gueltig) + new_key()
    ('def is_hex_id(s):\n    """True if the key looks like an opaque hex id (16 lowercase hex chars).\n    A dir key is either a hex id (unnamed) or a valid name."""\n    return bool(re.fullmatch(r"[0-9a-f]{16}", s))',
     'def is_opaque_id(s):\n    """True for generated ids: legacy hex-16 (pre-1.67.0 objects live\n    on until they expire) or slug-slug-slug (1.67.0+, throway.slugid).\n    A dir key is an opaque id (unnamed) or a valid name."""\n    return slugid.is_opaque_id(s)\n\n\ndef new_key():\n    """Fresh unnamed dir key: slug-slug-slug (1.67.0), collision-checked\n    against the /d namespace (ids and names share one disk namespace)."""\n    return slugid.new_id(exists=lambda k: os.path.exists(_path(k)))',
     'dirs is_opaque_id + new_key'),

    # create(): name-first — existierender Entry gewinnt create-or-get,
    # sonst entscheidet das ID-Muster (slug oder legacy hex)
    ('    now = time.time()\n    dirpath = _path(key)\n    # named create-or-get\n    if not is_hex_id(key):\n        existing = _meta(key)\n        if existing is not None:',
     '    now = time.time()\n    dirpath = _path(key)\n    existing = _meta(key)\n    # named create-or-get — name-first (1.67.0): existiert unter dem Key\n    # schon ein Entry, gewinnt die Namens-Semantik (auch bei slug-foermigen\n    # Namen wie "swift-river-otter"); sonst entscheidet das ID-Muster\n    # (slug oder legacy hex).\n    if existing is not None or not is_opaque_id(key):\n        if existing is not None:',
     'dirs create name-first'),

    # create() docstring
    ('"""Create (or get, if named & exists) a dir. key is a hex id (unnamed)\n    or a name. initial_files is a list of (name, data, ctype) or None."""',
     '"""Create (or get, if named & exists) a dir. key is a generated id\n    (unnamed: slug-slug-slug 1.67.0+, legacy hex-16) or a name.\n    initial_files is a list of (name, data, ctype) or None."""',
     'dirs create docstring'),

    # meta-Tagging id vs name
    ('    if is_hex_id(key):\n        meta["id"] = key',
     '    if is_opaque_id(key):\n        meta["id"] = key', 'dirs meta tagging'),

    # HELP topic
    ("   POST {PUBLIC_BASE}/?dir=1            -> unnamed dir, opaque hex id",
     "   POST {PUBLIC_BASE}/?dir=1            -> unnamed dir, opaque slug id\n                                        (wort-wort-wort, 1.67.0)",
     'dirs help topic slug'),
])


# --- throway/pics.py -------------------------------------------------------
_iap("throway/pics.py", [
    # Import
    ("from throway import dirs as _dirs\nfrom throway import storage as _storage",
     "from throway import dirs as _dirs, slugid\nfrom throway import storage as _storage", "pics import slugid"),

    # _HEX bleibt legacy-hex (cids), _ID = slug|hex für Objekt-IDs (pids)
    ('_HEX = re.compile(r"^[0-9a-f]{4,32}$")\n# gallery ids: hex (unnamed) OR dir-style memorable names (create-or-get):\n# 5-32 chars [a-z0-9-], >=1 letter, not a reserved word (validated via\n# store._valid_name at creation). Images (pids) stay hex-only.\n_GID = re.compile(r"^[a-z0-9][a-z0-9-]{3,31}$")',
     '_HEX = re.compile(r"^[0-9a-f]{4,32}$")\n# object ids (pids, unnamed gids): slug-slug-slug (1.67.0) or legacy hex\n# (pre-1.67.0 objects, bis sie ablaufen) — comment-cids bleiben hex.\n# Ein Muster fuer beide; path-safety bleibt: nur [a-z-]/[0-9a-f], kein\n# Traversal. Gallery keys: dir-style memorable names (create-or-get,\n# 5-32 chars [a-z0-9-], >=1 letter, not reserved — store._valid_name).\n_ID = re.compile(r"^(?:[0-9a-f]{4,32}|[a-z]{3,7}(?:-[a-z]{3,7}){2})$")\n_GID = re.compile(r"^[a-z0-9][a-z0-9-]{3,31}$")',
     'pics _ID pattern'),

    # 9x _HEX.match → _ID.match (Objekt-IDs akzeptieren jetzt slugs)
    ('    for f in names:\n        if _HEX.match(f):\n            try:',
     '    for f in names:\n        if _ID.match(f):\n            try:', 'pics hex-site 286'),
    ('        return\n    for f in names:\n        if not _HEX.match(f):\n            continue',
     '        return\n    for f in names:\n        if not _ID.match(f):\n            continue', 'pics hex-site 328'),
    ('        return []\n    for f in names:\n        if not _HEX.match(f):\n            continue',
     '        return []\n    for f in names:\n        if not _ID.match(f):\n            continue', 'pics hex-site 352'),
    ('                    if _HEX.match(pid) and pid not in out:',
     '                    if _ID.match(pid) and pid not in out:', 'pics hex-site 380'),
    ('        if _HEX.match(pid) and os.path.isfile(_path(root, pid)):',
     '        if _ID.match(pid) and os.path.isfile(_path(root, pid)):', 'pics hex-site 450'),
    ('    if not _HEX.match(pid or ""):\n        return False',
     '    if not _ID.match(pid or ""):\n        return False', 'pics hex-site 502'),
    ('    if not _HEX.match(pid or ""):\n        return None',
     '    if not _ID.match(pid or ""):\n        return None', 'pics hex-site 688'),
    ('    if not g or not _HEX.match(cid or ""):',
     '    if not g or not _HEX.match(cid or ""):  # cids bleiben hex (kein Slug)',
     'pics cid comment'),
    ('    if not _HEX.match(pid or ""):\n        return kit.send(404, "not found\\n")',
     '    if not _ID.match(pid or ""):\n        return kit.send(404, "not found\\n")', 'pics hex-site 2120'),

    # pids: slug statt hex (Kollisions-Check gegen den Pics-Pool)
    ('    pid = secrets.token_hex(8)\n    d = _dir(root)',
     '    pid = slugid.new_id(exists=lambda k: os.path.exists(_path(root, k)))\n    d = _dir(root)', 'pics pid slug'),

    # unbenannte Gallery-IDs: slug statt hex
    ('    else:\n        gid = secrets.token_hex(8)',
     '    else:\n        gid = slugid.new_id(exists=lambda k: os.path.exists(g_meta_path(root, k)))',
     'pics gid slug'),

    # _parse_stars docstring
    ('    """?stars=a1b2,c3d4 — only hex pids, dedupe, keep link order."""',
     '    """?stars=<id>,<id> — nur bekannte ID-Formen (slug|legacy hex),\n    dedupe, keep link order."""', 'pics stars docstring'),

    # create_gallery docstring
    ('    (create-or-get, idempotent); anything else is a display name on a\n    fresh hex id. Returns (gid, meta, existed). The token is only',
     '    (create-or-get, idempotent); anything else is a display name on a\n    fresh slug id (1.67.0). Returns (gid, meta, existed). The token is only',
     'pics gallery docstring'),

    # HELP: create-gallery topic
    ('"its token). Anything else is a display name on a fresh "\n                    "hex id. Unlisted by default; &listed=1 puts it in GET /pics.",',
     '"its token). Anything else is a display name on a fresh "\n                    "slug id. Unlisted by default; &listed=1 puts it in GET /pics.",',
     'pics help create topic'),

    # HELP: pics body
    ('   the token. Any other name is a display name on a fresh hex id.',
     '   the token. Any other name is a display name on a fresh slug id.', 'pics help body'),
])


# --- store.py --------------------------------------------------------------
_iap("store.py", [
    # Import
    ("from throway import authreg, comments, contract, dirs, index, og, pics, retain, storage as _storage",
     "from throway import authreg, comments, contract, dirs, index, og, pics, retain, slugid, storage as _storage",
     "store import slugid"),

    # Kommentar am Dir-Modul
    ("# opaque hex id (unnamed) or a memorable name (named). Sliding lifetime,",
     "# opaque slug id (unnamed, 1.67.0; legacy hex pre-1.67.0) or a memorable\n# name (named). Sliding lifetime,", 'store dir comment'),

    # Single-File-Upload: fid slug (Kollisions-Check im ROOT-Namespace)
    ("        fid = secrets.token_hex(8)\n        fp = _id_path(fid)",
     "        fid = slugid.new_id(exists=lambda k: os.path.exists(_id_path(k)))\n        fp = _id_path(fid)", 'store file slug'),

    # Bundle: fid slug
    ("        fid = secrets.token_hex(8)\n        dirpath = os.path.join(ROOT, fid)",
     "        fid = slugid.new_id(exists=lambda k: os.path.exists(os.path.join(ROOT, k)))\n        dirpath = os.path.join(ROOT, fid)", 'store bundle slug'),

    # unbenannter Dir-Key: dirs.new_key() (slug, gegen /d geprueft)
    ("                key = secrets.token_hex(8)",
     "                key = dirs.new_key()", 'store dir key slug'),

    # HELP share-topic
    ("      named dir) at /d/my-note, instead of a random hex id. Rules: 5-32 chars",
     "      named dir) at /d/my-note, instead of a random slug id. Rules: 5-32 chars",
     'store help share'),

    # /api spec note
    ('"create a dir — unnamed (hex id) or named (create-or-get,',
     '"create a dir — unnamed (slug id) or named (create-or-get,', 'store api note'),
])

# Nachgelagert (direkt via patch.apply, nicht mehr in diesem Script):
#   - dirs.create(generated=): die Absicht (Name vs. generierter Key) liefert
#     der Aufrufer (store.py: generated=not name_hint), statt sie aus dem
#     Muster zu raten — ein benannter Dir "swift-river-otter" bleibt Name.
#   - Skript hieß zunächst patch_1_66_0.py (Parallel-Release comments).

print("ALL PATCHES APPLIED")
