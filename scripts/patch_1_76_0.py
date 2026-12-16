#!/usr/bin/env python3
"""1.76.0 — Öffentlich nur auf Wunsch: `listed=1` publisht Einzeldateien und
Bundles im öffentlichen Index /browse; default bleibt unauffindbar.

Vorher listete /browse ALLE lebenden Einzeldateien (auch anonyme) — das
Gegenteil der dokumentierten Regel "Unlisted by default" (die bisher nur
für Dirs galt).

Jeder Anker muss exakt 1x vorkommen; das Ergebnis wird im Speicher
kompiliert, bevor geschrieben wird. Ausfuehren:
    python3 scripts/patch_1_76_0.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch import apply  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORE = os.path.join(HERE, "store.py")

# --- die neue /browse-Methode (ersetzt die alte komplett) ---------------------
NEW_BROWSE = r'''    def _browse_family(self, ctype, bundle):
        if bundle:
            return "bundle"
        ct = (ctype or "").lower()
        for fam in ("image", "video", "audio", "text"):
            if ct.startswith(fam + "/"):
                return fam
        return "pdf" if "pdf" in ct else "other"

    def _browse(self, query):
        """GET /browse — the PUBLIC index (1.76.0): single files and bundles
        uploaded with listed=1 (or flipped via POST /<id>?listed=1).
        Nothing else is ever enumerated — an ordinary upload is a secret
        URL. Filters: ?tag=<t>[&tag=<t2>] (AND), ?q=<substr> (name/tag),
        ?type=image|video|audio|text|pdf|bundle; ?sort=created|name|size|
        expires &order=asc|desc. JSON for agents, an HTML page for browsers."""
        qp = {}
        for kv in query.split("&"):
            if not kv:
                continue
            k, _, v = kv.partition("=")
            qp.setdefault(k, []).append(v)
        want_tags = _parse_tags(qp.get("tag", []))
        qtext = (unquote((qp.get("q") or [""])[0]) or "").strip().lower()
        want_type = (unquote((qp.get("type") or [""])[0]) or "").strip().lower()
        sort = (unquote((qp.get("sort") or [""])[0]) or "created").strip().lower()
        order = (unquote((qp.get("order") or [""])[0]) or "desc").strip().lower()
        if sort not in ("created", "name", "size", "expires"):
            sort = "created"
        if order not in ("asc", "desc"):
            order = "desc"
        now = time.time()
        entries = []
        for f in os.listdir(ROOT):
            if f.endswith(".meta"):
                continue
            p = os.path.join(ROOT, f)
            bundle = False
            if os.path.isfile(p):
                m = _load_meta(p + ".meta")
                if not m or not m.get("listed"):
                    continue            # 1.76.0: ordinary uploads are never enumerated
            elif os.path.isdir(p) and f not in (DIR_NS, pics.NS):
                m = _bundle_meta(p, f)
                if not m or not m.get("bundle") or not m.get("listed"):
                    continue
                bundle = True
            else:
                continue
            if m.get("retain"):
                expires = None          # retained: never expires
            else:
                if bundle:
                    expires = m.get("expires")
                else:
                    expires = m.get("expires", os.path.getmtime(p) + TTL_HOURS * 3600)
                if expires is None or expires < now:
                    continue
            name = m.get("name", f)
            size = _dir_size(p) if bundle else os.path.getsize(p)
            ftags = m.get("tags", [])
            e = {
                "id": f,
                "url": f"{PUBLIC_BASE}/{f}",
                "name": name,
                "size": size,
                "tags": ftags,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(m.get("created", now))),
                "expires_at": _fmt_exp(expires),
                "_family": self._browse_family(m.get("ctype"), bundle),
            }
            if bundle:
                e["bundle"] = True
                e["files"] = len(m.get("files") or {})
            else:
                e["content_type"] = m.get("ctype", "application/octet-stream")
            if want_tags and not all(t in ftags for t in want_tags):
                continue
            if qtext and qtext not in name.lower() and not any(qtext in t for t in ftags):
                continue
            if want_type and e["_family"] != want_type:
                continue
            e["_k"] = {"created": m.get("created", 0), "name": name.lower(), "size": size,
                       "expires": expires if expires is not None else float("inf")}[sort]
            entries.append(e)
        entries.sort(key=lambda e: e["_k"], reverse=(order != "asc"))
        total = len(entries)
        for e in entries:
            e.pop("_k", None)
            e.pop("_family", None)
        if self._wants_agent_repr():
            return self._send(200, json.dumps({"files": entries, "total": total}), "application/json")
        return self._send(200, self._browse_page(entries, total, want_type, qtext, want_tags), "text/html")

    def _browse_page(self, entries, total, want_type, qtext, want_tags):
        """1.76.0: the public index as a page for browsers — previews for
        images and audio, filter links per type, pointers to public dirs."""
        def flink(t, label):
            qs = ["type=" + t] if t else []
            if qtext:
                qs.append("q=" + quote(qtext))
            qs += ["tag=" + t2 for t2 in want_tags]
            active = (want_type == t)
            return (f"<a class='chip{' on' if active else ''}' href='{PREFIX}/browse"
                    + ("?" + "&amp;".join(qs) if qs else "") + f"'>{label}</a>")
        filters = " ".join(flink(t, lbl) for t, lbl in
                           (("", "all"), ("image", "images"), ("video", "videos"), ("audio", "audio"),
                            ("text", "text"), ("pdf", "pdf"), ("bundle", "bundles")))
        rows = []
        for e in entries:
            url = _html_escape(e["url"])
            name = _html_escape(e["name"])
            ct = e.get("content_type", "")
            meta = f"{_fmt_size(e['size'])} · {_html_escape(ct) if ct else 'bundle'}"
            if e.get("bundle"):
                meta += f" · {e['files']} files"
            meta += f" · exp {e['expires_at'] or '∞ retained'}"
            media = ""
            if ct.startswith("image/"):
                media = f"<img class=thumb src='{url}?thumb=1' alt='' loading=lazy decoding=async width=44 height=44>"
            elif ct.startswith("audio/"):
                media = f"<audio controls preload=none src='{url}' style='width:100%;max-width:420px;margin:.2rem 0'></audio>"
            elif ct.startswith("video/"):
                media = f"<a class='btn sm' href='{url}'>▶ play</a>"
            tags = (f"<span class=tags>{' '.join('#' + _html_escape(t) for t in e['tags'])}</span>"
                    if e["tags"] else "")
            rows.append(f"<li>{media}<a href='{url}'>{name}</a><span class=meta>{meta}</span>{tags}</li>")
        empty = ("<p class=empty>No public uploads yet. Upload with <code>?listed=1</code> — or tick "
                 "<b>public</b> on the homepage — to list a file here.</p>" if not entries else "")
        ahint = _agent_hint(
            f"curl -A curl '{PUBLIC_BASE}/browse?type=video&q=<substr>'  # same list as JSON (filter+sort)",
            f"curl -X POST --data-binary @local '{PUBLIC_BASE}/?name=<file>&listed=1'  # upload + publish",
            f"curl -X POST '{PUBLIC_BASE}/<id>?listed=1'  # publish an existing file or bundle",
            f"curl {PUBLIC_BASE}/api                        # full machine-readable API",
        )
        return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
                f"{_META_MOBILE}"
                f"<title>throway — public files</title><style>{_BASE_CSS}"
                "ul.pub{list-style:none;padding:0;margin:0}"
                "ul.pub li{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem .6rem;padding:.55rem 0;border-bottom:1px solid var(--line)}"
                "ul.pub li:last-child{border-bottom:0}"
                "ul.pub img.thumb{border-radius:6px;object-fit:cover}"
                "ul.pub a{text-decoration:none;font-weight:600;overflow-wrap:anywhere}"
                "li .meta{display:block;width:100%;font-size:.75rem;color:var(--muted)}"
                "li .tags{display:block;width:100%;font-size:.75rem}"
                "li audio{flex-basis:100%}"
                ".filters{display:flex;flex-wrap:wrap;gap:.4rem;margin:.2rem 0 1rem}"
                ".chip{text-decoration:none;border:1px solid var(--line);border-radius:999px;padding:.15rem .7rem;font-size:.85rem;color:var(--ink)}"
                ".chip.on{background:var(--accent);border-color:var(--accent);color:#fff}"
                "h1 small{color:var(--muted);font-weight:normal}"
                "a.btn.sm{font-size:.8rem;padding:.2rem .7rem}"
                "p.empty{color:var(--muted)}"
                "</style></head><body><main>"
                f"<h1>Public files <small>{total}</small></h1>"
                f"<div class='filters'>{filters}</div>"
                f"<ul class='pub'>{''.join(rows)}</ul>{empty}"
                f"<p class='sub' style='margin-top:1rem'><a href='{PREFIX}/d'>public dirs</a> · "
                f"only uploads made with <code>listed=1</code> appear here — everything else stays a secret link</p>"
                f"{ahint}"
                f"<a class=back href='{PREFIX}/'>← throway</a></main></body></html>")

'''

NEW_FLIP = r'''    @_storage.locked("files")
    def _list_flip(self, fid, qp):
        """1.76.0: POST /<id>?listed=1|0 — publish or withdraw a single file
        or bundle in the public index /browse. Idempotent; the usual write
        gates apply (retained objects need the retain token)."""
        ok, want = self._want_listed(qp)
        if not ok:
            return self._err(400, want)
        bdir = os.path.join(ROOT, os.path.basename(fid))
        if os.path.isdir(bdir) and fid not in (DIR_NS, pics.NS):
            m = _bundle_meta(bdir, fid) or {}
            if not m:
                return self._err(404, "not found")
            denied = retain.write_denied(self, m)
            if denied:
                return self._send(denied[0], json.dumps(denied[1]), "application/json")
            if want:
                m["listed"] = True
            else:
                m.pop("listed", None)
            _atomic_json(os.path.join(bdir, fid + ".meta"), m)
            return self._send(200, json.dumps({
                "id": fid, "url": f"{PUBLIC_BASE}/{fid}", "bundle": True,
                "listed": bool(m.get("listed"))}), "application/json")
        fp = _id_path(fid)
        if not os.path.isfile(fp) or not os.path.isfile(fp + ".meta"):
            return self._err(404, "not found")
        m = _load_meta(fp + ".meta") or {}
        denied = retain.write_denied(self, m)
        if denied:
            return self._send(denied[0], json.dumps(denied[1]), "application/json")
        if want:
            m["listed"] = True
        else:
            m.pop("listed", None)
        _atomic_json(fp + ".meta", m)
        return self._send(200, self._text_result(fid), "application/json")

'''

NEW_WANT_LISTED = r'''    def _want_listed(self, qp):
        """(ok, listed) — 1.76.0: ?listed=1 publishes an upload in the public
        index /browse (dirs: in /d, as before). ?listed=0 or no flag keeps it
        unlisted — an ordinary upload is a secret URL. Any other value is a
        400: an unknown flag must never fall through as a silent upload."""
        vals = qp.get("listed", [])
        if not vals:
            return True, False
        v = vals[-1].strip().lower()
        if v in ("1", "true", "yes", "on", ""):
            return True, True
        if v in ("0", "false", "no", "off"):
            return True, False
        return False, f"invalid listed flag: {v!r} (use listed=1 or listed=0)"

'''

src = open(STORE, encoding="utf-8").read()
a = src.index("    def _browse(self, query):")
b = src.index("    def _read_body(self):", a)
OLD_BROWSE = src[a:b]
assert OLD_BROWSE.count("def _browse(") == 1 and "_video_ring_line" not in OLD_BROWSE

apply(STORE, [
    # 1. Flag parsen (neben slug), mit 400 bei Muell
    ('''        ok, slug = self._want_slug(qp)
        if not ok:
            return self._err(400, slug)
        if "name" in qp:
            name_hint = _safe_name(unquote(qp["name"][0]))[:128]
''',
     '''        ok, slug = self._want_slug(qp)
        if not ok:
            return self._err(400, slug)
        ok, listed = self._want_listed(qp)
        if not ok:
            return self._err(400, listed)
        if "name" in qp:
            name_hint = _safe_name(unquote(qp["name"][0]))[:128]
''',
     "do_POST listed flag"),
    ('''        if once and share:
            return self._err(400, "once=1 (burn-after-reading) and share= are mutually exclusive")
''',
     '''        if once and share:
            return self._err(400, "once=1 (burn-after-reading) and share= are mutually exclusive")
        if listed and share:
            # 1.76.0: Shares sind Dirs — ihr Index ist /d (create: ?dir=1&name=…&listed=1)
            return self._err(400, "listed=1 with share= is not supported — a share is a dir; "
                                  "create it with ?dir=1&name=<name>&listed=1 to list it in /d",
                             hint=f"see {PUBLIC_BASE}/help/files")
''',
     "listed+share 400"),
    # 2. Flip-Route vor den Tags
    ('''        # POST /<id>?tag=a&tag=b&untag=c -> update tags on an existing file
''',
     '''        # 1.76.0: POST /<id>?listed=1|0 — publish / withdraw a single file or
        # bundle in the public index (unlisted by default; see /help/files)
        if len(parts) == 1 and parts[0] and parts[0] not in (DIR_NS, pics.NS) \\
                and "listed" in qp and not want_dir and "url" not in qp and not share:
            return self._list_flip(parts[0], qp)

        # POST /<id>?tag=a&tag=b&untag=c -> update tags on an existing file
''',
     "flip route"),
    # 3. _store: Parameter, Manifest, Antwort
    ('''    def _store(self, data, name_hint, ctype, tags=None, ttl_seconds=None, once=False,
               retained=False, slug=False, skip_guard=False, generated=False):
''',
     '''    def _store(self, data, name_hint, ctype, tags=None, ttl_seconds=None, once=False,
               retained=False, slug=False, skip_guard=False, generated=False, listed=False):
''',
     "_store signature"),
    ('''        if once:
            meta["once"] = True
''',
     '''        if once:
            meta["once"] = True
        if listed:
            meta["listed"] = True        # 1.76.0: public index /browse — default bleibt unlisted
''',
     "_store meta"),
    ('''            "renderable": guard.renderable(meta),
            **({"render_hint": guard.RENDER_HINT}
               if not guard.renderable(meta) and guard.is_document_html(meta["ctype"]) else {}),
''',
     '''            "renderable": guard.renderable(meta),
            "listed": bool(meta.get("listed")),
            **({"render_hint": guard.RENDER_HINT}
               if not guard.renderable(meta) and guard.is_document_html(meta["ctype"]) else {}),
''',
     "_store response"),
    # 4. Bundle: Parameter, Manifest, Antwort
    ("    def _store_bundle(self, files, retained=False, slug=False):\n",
     "    def _store_bundle(self, files, retained=False, slug=False, listed=False):\n",
     "_store_bundle signature"),
    ('''        meta = {
            "bundle": True,
            "created": time.time(),
            "files": files_map,
        }
''',
     '''        meta = {
            "bundle": True,
            "created": time.time(),
            "files": files_map,
        }
        if listed:
            meta["listed"] = True        # 1.76.0: public index /browse
''',
     "_store_bundle meta"),
    ('''            "bundle": True,
            "editable": False,
            "writable": False,
            "renderable": guard.renderable(meta),
''',
     '''            "bundle": True,
            "editable": False,
            "writable": False,
            "listed": bool(meta.get("listed")),
            "renderable": guard.renderable(meta),
''',
     "_store_bundle response"),
    # 5. Aufrufer
    ('''            return self._url_import(qp, tags, retained=retained)
''',
     '''            return self._url_import(qp, tags, retained=retained, listed=listed)
''',
     "url import call"),
    ('''    def _url_import(self, qp, tags=None, retained=False):
''',
     '''    def _url_import(self, qp, tags=None, retained=False, listed=False):
''',
     "url import signature"),
    ('''                              skip_guard=True, generated=True)
''',
     '''                              skip_guard=True, generated=True, listed=listed)
''',
     "link doc store"),
    ('''        return self._store(data, override or fname, ctype, tags, retained=retained, slug=slug)
''',
     '''        return self._store(data, override or fname, ctype, tags, retained=retained, slug=slug,
                           listed=listed)
''',
     "import store"),
    ('''                return self._store_bundle(named, retained=retained, slug=slug)
''',
     '''                return self._store_bundle(named, retained=retained, slug=slug, listed=listed)
''',
     "bundle call"),
    ('''            return self._store(d, _safe_name(n)[:128] or None, c, tags, ttl_seconds=ttl, once=once,
                               retained=retained, slug=slug)
''',
     '''            return self._store(d, _safe_name(n)[:128] or None, c, tags, ttl_seconds=ttl, once=once,
                               retained=retained, slug=slug, listed=listed)
''',
     "multipart single call"),
    ('''        return self._store(data, name_hint or None, ctype, tags, ttl_seconds=ttl, once=once,
                           retained=retained, slug=slug)
''',
     '''        return self._store(data, name_hint or None, ctype, tags, ttl_seconds=ttl, once=once,
                           retained=retained, slug=slug, listed=listed)
''',
     "raw single call"),
    # 6. _text_result traegt listed
    ('''            "renderable": guard.renderable(meta),
            "persistence": _persistence_block("single", meta.get("expires")),
''',
     '''            "renderable": guard.renderable(meta),
            "listed": bool(meta.get("listed")),
            "persistence": _persistence_block("single", meta.get("expires")),
''',
     "_text_result listed"),
    # 7. _want_listed neben _want_slug; _list_flip vor _file_tags
    ("    def _wants_agent_repr(self):\n",
     NEW_WANT_LISTED + "    def _wants_agent_repr(self):\n",
     "_want_listed"),
    ("    def _file_tags(self, fid, qp):\n",
     NEW_FLIP + "    def _file_tags(self, fid, qp):\n",
     "_list_flip"),
    # 8. /browse: nur gelistete Objekte, Bundles inklusive, type-Filter, Seite
    (OLD_BROWSE, NEW_BROWSE, "_browse public index"),
    # 9. HELP files: Browse-Zeile + PUBLIC LISTING
    ('''   Browse/filter: GET  {PUBLIC_BASE}/browse?tag=papers&q=&sort=created&order=desc
   (sort: created | name | size | expires)
''',
     '''   Browse/filter: GET  {PUBLIC_BASE}/browse?tag=papers&q=&type=image&sort=created&order=desc
   (sort: created | name | size | expires; type: image|video|audio|text|pdf|bundle)

PUBLIC LISTING (since 1.76.0) — findable ONLY on request:
   POST {PUBLIC_BASE}/?name=x.pdf&listed=1     -> listed in GET {PUBLIC_BASE}/browse
   POST {PUBLIC_BASE}/<id>?listed=1            -> publish later; ?listed=0 withdraws
   Ordinary uploads are UNLISTED: nothing enumerates them — the URL alone
   opens them (anyone holding it can read/edit/delete: it is a secret, not
   a permission). /browse shows only listed files and bundles (agents get
   JSON, browsers a page); public dirs stay GET {PUBLIC_BASE}/d.
''',
     "HELP files public listing"),
    # 10. /api
    ('''                    "url": PUBLIC_BASE + "/?name=<filename>[&ttl=<h|d>][&share=<name>][&once=1][&slug=1]",
''',
     '''                    "url": PUBLIC_BASE + "/?name=<filename>[&ttl=<h|d>][&share=<name>][&once=1][&listed=1][&slug=1]",
''',
     "/api upload url"),
    ('''&share=<name> = memorable URL; &once=1 = burn-after-reading; retain token = never expires.''',
     '''&share=<name> = memorable URL; &once=1 = burn-after-reading; &listed=1 = publish in the public index GET /browse (default: unlisted, never enumerated); retain token = never expires.''',
     "/api upload note"),
    ('''"editable": "bool (content: text payload, PUT/PATCH work)", "writable": "bool (permission: writes accepted without token)", "tags?": ["str"], "persistence": {"type": "single|dir|bundle", "expires_at": "str|null", "extendable_by": "none|activity", "max_age": "int|null", "retention?": "indefinite"}, "expires_in": "int|null", "expires_at": "str|null"},
                },
                "upload_bundle": {
''',
     '''"editable": "bool (content: text payload, PUT/PATCH work)", "writable": "bool (permission: writes accepted without token)", "listed": "bool (listed in the public index /browse)", "tags?": ["str"], "persistence": {"type": "single|dir|bundle", "expires_at": "str|null", "extendable_by": "none|activity", "max_age": "int|null", "retention?": "indefinite"}, "expires_in": "int|null", "expires_at": "str|null"},
                },
                "upload_bundle": {
''',
     "/api upload response"),
    ('''                    "note": "creates a bundle (ids: &slug=1): one URL, files served at /<id>/<filename>, index.html inline for browsers; bundles are immutable snapshots (editable:false)",
''',
     '''                    "note": "creates a bundle (ids: &slug=1): one URL, files served at /<id>/<filename>, index.html inline for browsers; bundles are immutable snapshots (editable:false); &listed=1 lists the bundle in the public index GET /browse (default: unlisted)",
''',
     "/api bundle note"),
    ('''"url": PUBLIC_BASE + "/browse?tag=<t>[&q=<substr>][&sort=created|name|size|expires][&order=asc|desc]", "note": "JSON listing of live single files for agents (HTML page for browsers). Filter by one or more &tag= values (AND), by name/tag substring &q=; sort with &sort= (default created) and &order= (default desc). Each entry: id, url, name, content_type, size, tags, created_at, expires_at."''',
     '''"url": PUBLIC_BASE + "/browse?tag=<t>[&q=<substr>][&type=image|video|audio|text|pdf|bundle][&sort=created|name|size|expires][&order=asc|desc]", "note": "PUBLIC index (agents JSON, browsers a page): only single files and bundles uploaded with listed=1 — or published later via POST /<id>?listed=1. Ordinary uploads are unlisted and never enumerated. Filter by one or more &tag= values (AND), by &type= family, by name/tag substring &q=; sort with &sort= (default created) and &order= (default desc). Each entry: id, url, name, content_type, size, tags, created_at, expires_at; bundles add bundle:true, files:n."''',
     "/api browse_files"),
    ('''"tag_file": {"method": "POST", "url": PUBLIC_BASE + "/<id>?tag=<t>[&tag=<t2>][&untag=<t3>]", "note": "update tags on an existing single file without touching its content or expiry. Tags: lowercase [a-z0-9-], 1-24 chars, max 5 per file."},
''',
     '''"tag_file": {"method": "POST", "url": PUBLIC_BASE + "/<id>?tag=<t>[&tag=<t2>][&untag=<t3>]", "note": "update tags on an existing single file without touching its content or expiry. Tags: lowercase [a-z0-9-], 1-24 chars, max 5 per file."},
                "list_file": {"method": "POST", "url": PUBLIC_BASE + "/<id>?listed=1", "note": "publish (listed=1) or withdraw (listed=0) an EXISTING single file or bundle in the public index GET /browse. Idempotent; ordinary uploads are unlisted by default; retained objects need the retain token. Responses carry listed: true|false. See /help/files.", "response": {"id": "str", "url": "str", "listed": "bool", "bundle?": True}},
''',
     "/api list_file"),
    ('''                    "delete": "delete", "show_dir": "retention", "retain": "retention",
''',
     '''                    "delete": "delete", "show_dir": "retention", "retain": "retention", "list_file": "files",
''',
     "/api HELP_BY list_file"),
    # 11. Version
    ('VERSION = "1.75.2"\n', 'VERSION = "1.76.0"\n', "VERSION"),
])

apply(os.path.join(HERE, "throway", "index.py"), [
    ('''         "<label class='mode'><input type='checkbox' id='onceSel'>download <b>once</b></label>"
''',
     '''         "<label class='mode'><input type='checkbox' id='onceSel'>download <b>once</b></label>"
         "<label class='mode' title='list this upload in the public index /browse — anyone can find and open it'><input type='checkbox' id='pubSel'><b>public</b></label>"
''',
     "files panel public checkbox"),
    ('''         "<label class='mode' title='the file auto-deletes after the first download'><input type='checkbox' id='createOnce'>download once</label>"
''',
     '''         "<label class='mode' title='the file auto-deletes after the first download'><input type='checkbox' id='createOnce'>download once</label>"
         "<label class='mode' title='list this text in the public index /browse'><input type='checkbox' id='createPub'>public</label>"
''',
     "text panel public checkbox"),
    ('''         f"<a href='{prefix}/pics'>pics</a>"
''',
     '''         f"<a href='{prefix}/pics'>pics</a>"
         f"<a href='{prefix}/browse'>public</a>"
''',
     "nav public link"),
])

apply(os.path.join(HERE, "throway", "static", "index.js"), [
    ('''      shareSel = $('shareSel'), onceSel = $('onceSel'), createOnce = $('createOnce');
''',
     '''      shareSel = $('shareSel'), onceSel = $('onceSel'), createOnce = $('createOnce'),
      pubSel = $('pubSel'), createPub = $('createPub');   /* 1.76.0: public = listed=1 */
''',
     "js vars"),
    ('''    if (onceSel.checked) q.once = 1;
    if (ttlSel.value) q.ttl = ttlSel.value;
''',
     '''    if (onceSel.checked) q.once = 1;
    if (pubSel.checked) q.listed = 1;
    if (ttlSel.value) q.ttl = ttlSel.value;
''',
     "js files q.listed"),
    ('''    if (createOnce.checked) q.once = 1;
    if (createTtl.value) q.ttl = createTtl.value;
''',
     '''    if (createOnce.checked) q.once = 1;
    if (createPub.checked) q.listed = 1;
    if (createTtl.value) q.ttl = createTtl.value;
''',
     "js text q.listed"),
])
print("1.76.0: store.py / index.py / index.js gepatcht")
