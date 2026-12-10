#!/usr/bin/env python3
"""1.68.0 — Slug-Opt-in für Agents + kuratierte Listen (SOTA-Check).

Vorgänger 1.67.0 machte Slug-IDs für alle zur Default (Wörterbuch-Dump).
Takeaways aus dem SOTA-Check: (1) kuratierte Listen mit grammatischem
Sinn — jetzt adjektiv-ort-tier aus drei Hand-Listen in slugid.py;
(2) drei Wörter ohne Suffix, Kollision → neu würfeln (unverändert);
(3) lesbar = wenig Entropie → Rate-Limit (war schon an allen Methoden)
und **Opt-in für die API**: Browser bekommen Slugs per Default, Agents
hex-16; `?slug=1` / `?slug=0` überschreibt in beide Richtungen.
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
    ('def new_key():\n    """Fresh unnamed dir key: slug-slug-slug (1.67.0), collision-checked\n    against the /d namespace (ids and names share one disk namespace)."""\n    return slugid.new_id(exists=lambda k: os.path.exists(_path(k)))',
     'def new_key(slug=True):\n    """Fresh unnamed dir key: adjektiv-ort-tier (1.68.0; hex-16 for\n    slug=False — agents without ?slug=1), collision-checked against the\n    /d namespace (ids and names share one disk namespace)."""\n    return slugid.new_id(exists=lambda k: os.path.exists(_path(k)), slug=slug)',
     'dirs new_key slug'),
    ("   POST {PUBLIC_BASE}/?dir=1            -> unnamed dir, opaque slug id\n                                        (wort-wort-wort, 1.67.0)",
     "   POST {PUBLIC_BASE}/?dir=1            -> unnamed dir, opaque id: browsers get\n                                        adjective-scene-animal (swift-river-otter),\n                                        agents hex-16 — &slug=1 opts in (1.68.0)",
     'dirs help slug opt-in'),
])


# --- throway/pics.py -------------------------------------------------------
_iap("throway/pics.py", [
    ("def store_pic(root, data, name, ip, gid, dedupe=True, bump=None):",
     "def store_pic(root, data, name, ip, gid, dedupe=True, bump=None, slug=True):", "pics store_pic sig"),
    ('    pid = slugid.new_id(exists=lambda k: os.path.exists(_path(root, k)))',
     '    pid = slugid.new_id(exists=lambda k: os.path.exists(_path(root, k)), slug=slug)',
     'pics pid slug flag'),
    ("def create_gallery(root, name, listed, ip):", "def create_gallery(root, name, listed, ip, slug=True):", "pics create_gallery sig"),
    ('        gid = slugid.new_id(exists=lambda k: os.path.exists(g_meta_path(root, k)))',
     '        gid = slugid.new_id(exists=lambda k: os.path.exists(g_meta_path(root, k)),\n                           slug=slug)',
     'pics gid slug flag'),
    # ID-Gate: drei Generationen (hex-16, 1.67.0-Wörterbuch 3-7, 1.68.0 kuratiert 3-11)
    ('_ID = re.compile(r"^(?:[0-9a-f]{4,32}|[a-z]{3,7}(?:-[a-z]{3,7}){2})$")',
     '_ID = re.compile(r"^(?:[0-9a-f]{4,32}|[a-z]{3,11}(?:-[a-z]{3,11}){2})$")',
     'pics _ID 3-11'),
    # _create: Opt-in auswerten, weitergeben
    ('    qp = qp or {}\n    from urllib.parse import unquote\n    name = unquote((qp.get("name") or [""])[0]).strip()',
     '    qp = qp or {}\n    ok, slug = kit.want_slug(qp)\n    if not ok:\n        return kit.err(400, slug)\n    from urllib.parse import unquote\n    name = unquote((qp.get("name") or [""])[0]).strip()',
     'pics _create want_slug'),
    ("    gid, g, existed = create_gallery(root, key, listed, kit.client_ip())",
     "    gid, g, existed = create_gallery(root, key, listed, kit.client_ip(), slug=slug)", 'pics _create pass'),
    ('    (pixel rule, GPS strip, pool)."""\n    from urllib.parse import unquote\n',
     '    (pixel rule, GPS strip, pool)."""\n    ok, slug = kit.want_slug(qp)\n    if not ok:\n        return kit.err(400, slug)\n    from urllib.parse import unquote\n',
     'pics _url_import want_slug'),
    ('                    pid, m, dup = store_pic(root, idata, iname or "image", kit.client_ip(), gid, bump=kit.bump_stats)',
     '                    pid, m, dup = store_pic(root, idata, iname or "image", kit.client_ip(), gid,\n                                            bump=kit.bump_stats, slug=slug)',
     'pics url_import pass'),
    ('    """Public upload into one gallery: raw body (agents, JS queue) or\n    multipart (browser form / batch)."""\n    from urllib.parse import unquote\n',
     '    """Public upload into one gallery: raw body (agents, JS queue) or\n    multipart (browser form / batch)."""\n    ok, slug = kit.want_slug(qp)\n    if not ok:\n        return kit.err(400, slug)\n    from urllib.parse import unquote\n',
     'pics _upload want_slug'),
    ('        pid, m, dup = store_pic(root, data, name or "image", kit.client_ip(), gid, bump=kit.bump_stats)',
     '        pid, m, dup = store_pic(root, data, name or "image", kit.client_ip(), gid,\n                                 bump=kit.bump_stats, slug=slug)',
     'pics upload raw pass'),
    ('                pid, m, dup = store_pic(root, d, kit.safe_name(n)[:128], ip, gid, bump=kit.bump_stats)',
     '                pid, m, dup = store_pic(root, d, kit.safe_name(n)[:128], ip, gid,\n                                        bump=kit.bump_stats, slug=slug)',
     'pics upload multipart pass'),
    ('        pid, m, dup = store_pic(root, data, kit.safe_name(name)[:128], ip, gid, bump=kit.bump_stats)',
     '        pid, m, dup = store_pic(root, data, kit.safe_name(name)[:128], ip, gid,\n                                 bump=kit.bump_stats, slug=slug)',
     'pics upload named pass'),
    # HELP / /api Copy
    ('"its token). Anything else is a display name on a fresh "\n                    "slug id. Unlisted by default; &listed=1 puts it in GET /pics.",',
     '"its token). Anything else is a display name on a fresh id (slug for "\n                    "browsers, hex-16 for agents — ?slug=1 opts in). Unlisted by "\n                    "default; &listed=1 puts it in GET /pics.",',
     'pics api create note'),
    ("   the token. Any other name is a display name on a fresh slug id.",
     "   the token. Any other name is a display name on a fresh id — browsers\n   get adjective-scene-animal (swift-river-otter), agents hex-16;\n   ?slug=1 opts in (pic ids follow the same rule, 1.68.0).", 'pics help body'),
    ('            "note": f"free upload into a gallery, public instantly. Images at or "',
     '            "note": f"free upload into a gallery, public instantly (pic ids: &slug=1). Images at or "', 'pics api upload note'),
])


# --- store.py --------------------------------------------------------------
_iap("store.py", [
    # Request-Kit: Module fragen den Kit, nie den Handler
    ('    def header(self, name, default=None):\n        """A request header value (e.g. Accept), `default` when absent."""\n        return self._h.headers.get(name, default)\n',
     '    def header(self, name, default=None):\n        """A request header value (e.g. Accept), `default` when absent."""\n        return self._h.headers.get(name, default)\n\n'
     '    def want_slug(self, qp):\n        """(ok, slug) — 1.68.0: Slug-IDs (adjective-scene-animal) are opt-in\n'
     '        for agents (?slug=1); browsers (UA heuristic) get them by default,\n'
     '        ?slug=0 forces hex-16. Invalid value: (False, reason) -> 400."""\n'
     '        return self._h._want_slug(qp)\n', 'kit want_slug'),
    # Handler-Entscheidung (UA-Heuristik + Override), neben _wants_agent_repr
    ('    def _wants_agent_repr(self):',
     '    def _want_slug(self, qp):\n'
     '        """(ok, slug) — 1.68.0: slug=1 / slug=0 overrides the UA heuristic\n'
     '        (browser: slug by default; agent: hex-16). Default = heuristic.\n'
     '        Rate limit (all methods) guards the smaller address space."""\n'
     '        s = (qp.get("slug") or [""])[0].strip().lower()\n'
     '        if s in ("1", "true", "yes", "on"):\n'
     '            return True, True\n'
     '        if s in ("0", "false", "no", "off"):\n'
     '            return True, False\n'
     '        if s:\n'
     '            return False, f"invalid slug flag: {s!r} (use slug=1 or slug=0)"\n'
     '        return True, not self._is_agent()\n\n'
     '    def _wants_agent_repr(self):', 'handler want_slug'),
    # do_POST: einmal auswerten, überall durchreichen
    ('        tags = _parse_tags(qp.get("tag", []))\n        if "name" in qp:\n            name_hint = _safe_name(unquote(qp["name"][0]))[:128]\n',
     '        tags = _parse_tags(qp.get("tag", []))\n        ok, slug = self._want_slug(qp)\n        if not ok:\n            return self._err(400, slug)\n        if "name" in qp:\n            name_hint = _safe_name(unquote(qp["name"][0]))[:128]\n',
     'do_POST want_slug'),
    ("                key = dirs.new_key()", "                key = dirs.new_key(slug=slug)", 'do_POST dir key'),
    ("            return self._store_bundle(named, retained=retained)",
     "            return self._store_bundle(named, retained=retained, slug=slug)", 'do_POST bundle pass'),
    ("            return self._store(d, _safe_name(n)[:128] or None, c, tags, ttl_seconds=ttl, once=once,\n                               retained=retained)",
     "            return self._store(d, _safe_name(n)[:128] or None, c, tags, ttl_seconds=ttl, once=once,\n                               retained=retained, slug=slug)", 'do_POST multipart pass'),
    ("        return self._store(data, name_hint or None, ctype, tags, ttl_seconds=ttl, once=once,\n                           retained=retained)",
     "        return self._store(data, name_hint or None, ctype, tags, ttl_seconds=ttl, once=once,\n                           retained=retained, slug=slug)", 'do_POST raw pass'),
    # _url_import: eigener Entry (auch per POST /?url=), qp ist Parameter
    ('        raw = unquote(qp["url"][0]).strip()\n        override = qp.get("name", [None])[0]\n',
     '        ok, slug = self._want_slug(qp)\n        if not ok:\n            return self._err(400, slug)\n        raw = unquote(qp["url"][0]).strip()\n        override = qp.get("name", [None])[0]\n',
     '_url_import want_slug'),
    ('            return self._store(_link_doc(raw), base, "text/html", tags, retained=retained)',
     '            return self._store(_link_doc(raw), base, "text/html", tags, retained=retained, slug=slug)',
     '_url_import link pass'),
    ("        return self._store(data, override or fname, ctype, tags, retained=retained)",
     "        return self._store(data, override or fname, ctype, tags, retained=retained, slug=slug)",
     '_url_import fetch pass'),
    # _store / _store_bundle: slug-Parameter bis zum Generator
    ("    def _store(self, data, name_hint, ctype, tags=None, ttl_seconds=None, once=False,\n               retained=False):",
     "    def _store(self, data, name_hint, ctype, tags=None, ttl_seconds=None, once=False,\n               retained=False, slug=False):", '_store sig'),
    ("        fid = slugid.new_id(exists=lambda k: os.path.exists(_id_path(k)))",
     "        fid = slugid.new_id(exists=lambda k: os.path.exists(_id_path(k)), slug=slug)", '_store fid'),
    ("    def _store_bundle(self, files, retained=False):",
     "    def _store_bundle(self, files, retained=False, slug=False):", '_store_bundle sig'),
    ("        fid = slugid.new_id(exists=lambda k: os.path.exists(os.path.join(ROOT, k)))",
     "        fid = slugid.new_id(exists=lambda k: os.path.exists(os.path.join(ROOT, k)), slug=slug)",
     '_store_bundle fid'),
    # HELP files: ID-Regel direkt unter der Response-Zeile
    ("   -> Returns JSON: id, url, size, name, content_type, expires_in, expires_at.\n",
     "   -> Returns JSON: id, url, size, name, content_type, expires_in, expires_at.\n"
     "   IDs: browsers get adjective-scene-animal slugs (swift-river-otter),\n"
     "   agents get hex-16 — add &slug=1 to opt in (&slug=0 to opt out).\n", 'help files ids'),
    ("   POST {PUBLIC_BASE}/   with multipart/form-data containing 2+ file parts.",
     "   POST {PUBLIC_BASE}/   with multipart/form-data containing 2+ file parts\n"
     "                         (ids like uploads: slug for browsers, &slug=1 for agents).",
     'help bundles ids'),
    # /api spec
    ('"/?name=<filename>[&ttl=<h|d>][&share=<name>][&once=1]",', '"/?name=<filename>[&ttl=<h|d>][&share=<name>][&once=1][&slug=1]",', 'api upload url'),
    ('"note": "POST a file (raw body or multipart), get a URL. ',
     '"note": "POST a file (raw body or multipart), get a URL (ids: &slug=1). ', 'api upload note'),
    ('"note": "creates a bundle: one URL,', '"note": "creates a bundle (ids: &slug=1): one URL,', 'api bundle note'),
    ('"note": "create a dir — unnamed (slug id) or named (create-or-get,',
     '"note": "create a dir — unnamed (ids: &slug=1) or named (create-or-get,', 'api create_dir note'),
    ('[&ttl=<h|d>][&write=1|<token>]", "note": "create a dir', '[&ttl=<h|d>][&write=1|<token>][&slug=1]", "note": "create a dir', 'api create_dir url'),
])

print("ALL PATCHES APPLIED")
