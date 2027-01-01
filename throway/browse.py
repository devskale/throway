"""throway/browse.py — Unified public search & browse index (1.77.0).

GET /browse searches and filters ALL public (`listed=1`) objects at once:
  - single files  (kind="file", family: image|video|audio|text|pdf|other)
  - bundles       (kind="bundle", bundle=True, files=N)
  - dirs          (kind="dir", dir=True, files=N, updated_at=...)
  - pics galleries (kind="gallery", gallery=True, images=N)

Privacy invariant (1.76.0):
  Ordinary uploads, unlisted bundles, unlisted dirs, unlisted galleries and
  hidden gallery images are NEVER enumerated here. Only live objects with
  `listed: true` enter the index.

Search contract (Google-style, Web + Agent):
  - `?q=<terms>`: multi-term AND search (URL-decoded via unquote_plus).
    Leading `#` on a term matches tags (`#docs` == tag `docs`).
    Matches across name, id, tags, content_type, kind, and inner filenames
    of public dirs/bundles/galleries (returning `matched_files` when inner
    filenames matched).
  - `?type=`: all (empty) | file | dir | bundle | gallery |
              image | video | audio | text | pdf | other
  - `?tag=<t>[&tag=<t2>]`: repeatable AND tag filter.
  - `?sort=relevance|created|name|size|expires` (default: `relevance` when
    `q` is non-empty, `created` otherwise) & `?order=asc|desc` (default `desc`).
  - JSON (agents / `?json=1`): `items` (unified sorted list), `files`
    (single files + bundles, 1.76.0 backwards-compatible), `dirs`,
    `galleries`, `counts`, `query`, `total`.
  - HTML (browsers / `?html=1`): search bar, type and sort menus with
    facet counts, clickable tag filters, sort controls, previews and safe
    escape-first `<mark>` highlights.
"""

import calendar
import json
import mimetypes
import os
import re
import time
from urllib.parse import quote, quote_plus, unquote_plus

from throway import dirs, pagecsp, pics, storage as _storage, theme


_VALID_SORTS = ("relevance", "created", "views", "name", "size", "expires")
_VIEWS_LOCK = _storage.lock_for("views")
_VIEWS_FILE = ".views.meta"


def _views_path(root):
    return os.path.join(root, _VIEWS_FILE)


def get_views(root):
    """Read the public-object access counters (`{kind:id -> int}`).
    Returns a mutable copy safe for record_view() increments."""
    data = _storage.read_json(_views_path(root))
    return data if isinstance(data, dict) else {}


def record_view(root, kind, obj_id):
    """Increment the access counter for a PUBLIC (`listed=1`) object.
    Callers only invoke this for listed objects so private IDs never touch
    disk. Serialized via `_VIEWS_LOCK` and written atomically via storage."""
    if not kind or not obj_id:
        return 0
    key = f"{kind}:{obj_id}"
    with _VIEWS_LOCK:
        counts = get_views(root)
        n = int(counts.get(key) or 0) + 1
        counts[key] = n
        try:
            _storage.atomic_json(_views_path(root), counts, bump=False)
        except OSError:
            pass
        return n
_MAX_TEXT_SEARCH_BYTES = 256 * 1024
_MAX_INNER_TEXT_FILES = 20
_TEXT_EXTS = frozenset((
    ".txt", ".md", ".markdown", ".json", ".csv", ".log", ".yaml", ".yml",
    ".toml", ".xml", ".html", ".htm", ".css", ".js", ".py", ".sh", ".ini",
    ".cfg", ".conf", ".rst", ".sql",
))


def _is_text_searchable(ctype="", fname=""):
    ct = (ctype or "").lower().split(";", 1)[0].strip()
    if ct.startswith("text/") or ct == "application/json":
        return True
    _, ext = os.path.splitext((fname or "").lower())
    return ext in _TEXT_EXTS


def _read_text_bounded(path):
    try:
        with open(path, "rb") as f:
            return f.read(_MAX_TEXT_SEARCH_BYTES).decode("utf-8", "replace")
    except OSError:
        return ""


def _make_snippet(text, needle, radius=70):
    low = text.lower()
    idx = low.find(needle)
    if idx < 0:
        return ""
    start = max(0, idx - radius)
    end = min(len(text), idx + len(needle) + radius)
    chunk = re.sub(r"\s+", " ", text[start:end]).strip()
    if start > 0:
        chunk = "…" + chunk
    if end < len(text):
        chunk = chunk + "…"
    return chunk


def _load_searchable_texts(entry):
    """Lazily read bounded text content for a listed file, bundle, or dir."""
    path = entry.get("_path")
    if not path:
        return []
    kind = entry["kind"]
    if kind == "file":
        if _is_text_searchable(entry.get("content_type"), entry["name"]):
            txt = _read_text_bounded(path)
            return [(None, txt)] if txt else []
        return []
    if kind in ("dir", "bundle"):
        out = []
        for fn in entry["_inner"]:
            if len(out) >= _MAX_INNER_TEXT_FILES:
                break
            if not _is_text_searchable("", fn):
                continue
            fp = os.path.join(path, fn)
            if os.path.isfile(fp):
                txt = _read_text_bounded(fp)
                if txt:
                    out.append((fn, txt))
        return out
    return []
_TYPES = (("", "All"), ("file", "Files"), ("dir", "Folders"), ("bundle", "Bundles"),
          ("gallery", "Galleries"), ("image", "Images"), ("video", "Videos"), ("audio", "Audio"),
          ("text", "Text"), ("pdf", "PDF"))
_LABELS = {"dir": "Folder", "bundle": "Bundle", "gallery": "Gallery", "image": "Image",
           "video": "Video", "audio": "Audio", "text": "Text", "pdf": "PDF"}
_ASC_FIRST = ("name", "expires")     # pages without ?order=: A to Z, ending soon first

# 1.92.0: the two public lists (/browse, /d) share one plain look — form fields
# and text links, no pills. A page where everything is a pill has no hierarchy.
LIST_CSS = (
    "form.sbar{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;margin:1rem 0 1.2rem}"
    "form.sbar input[type=search]{flex:1 1 240px;min-width:0}"
    "form.sbar input[type=search],form.sbar select{min-height:42px;padding:.45rem .7rem;border:1px solid var(--line);"
    "border-radius:var(--r);font:inherit;font-size:.95rem;background:var(--bg);color:var(--ink);transition:border-color .15s}"
    "form.sbar input[type=search]:hover,form.sbar select:hover{border-color:var(--muted)}"
    "form.sbar input:focus-visible,form.sbar select:focus-visible{outline:2px solid var(--brand);outline-offset:-1px}"
    "form.sbar button{min-height:42px;padding:.45rem 1.1rem;border:0;border-radius:var(--r);background:var(--accent);"
    "color:var(--on);font:inherit;font-size:.95rem;font-weight:560;cursor:pointer;transition:opacity .15s}"
    "form.sbar button:hover{opacity:.85}"
    "p.active{margin:-.4rem 0 1rem;font-size:.85rem;color:var(--muted)}"
    "ul.pub li{display:flex;justify-content:flex-start;align-items:flex-start;gap:.8rem;background:none;border:0;"
    "border-bottom:1px solid var(--line);border-radius:0;margin:0;padding:.85rem 0}"
    "ul.pub li a{display:inline;min-height:0}"
    "ul.pub .res{flex:1;min-width:0}"
    "ul.pub a.name{font-weight:560;font-size:1rem;overflow-wrap:anywhere}"
    "ul.pub .snip{font-size:.85rem;margin-top:.15rem;overflow-wrap:anywhere}"
    "ul.pub li .meta{font-size:.85rem;color:var(--muted);margin-top:.15rem;white-space:normal}"
    "ul.pub .meta a,ul.pub .flagbtn{color:inherit;font:inherit;text-decoration:underline;text-underline-offset:2px;"
    "text-decoration-color:var(--line)}"
    "ul.pub .flagbtn{border:0;background:none;padding:6px;margin:-6px;cursor:pointer;vertical-align:-3px;text-decoration:none}ul.pub .flagbtn svg{display:block}"
    "ul.pub .line{display:flex;flex-wrap:wrap;align-items:center;gap:.2rem .9rem}ul.pub .tools{display:inline-flex;gap:.9rem}"
    "ul.pub .meta a:hover,ul.pub .flagbtn:hover{color:var(--accent)}"
    "ul.pub .flagbtn:disabled{cursor:default;text-decoration:none;color:inherit}"
    "ul.pub audio{display:block;width:100%;max-width:420px;margin:.4rem 0}"
    "mark{background:color-mix(in srgb,var(--brand) 22%,transparent);color:inherit;padding:0 .12rem;border-radius:3px}"
    "h1 small{color:var(--muted);font-size:.7em;font-weight:400;margin-left:.2rem}"
    "p.sub{margin:0}p.foot,p.empty{color:var(--muted);font-size:.95rem}"
    "@media(max-width:560px){form.sbar input[type=search]{flex-basis:100%}form.sbar select{flex:1;min-width:0}"
    "form.sbar input[type=search],form.sbar select{font-size:16px}}"
)


def when(iso):
    """'in 6 days' / '3 hours ago' for an ISO time, exact time on hover."""
    left = calendar.timegm(time.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")) - time.time()
    for unit, secs in (("day", 86400), ("hour", 3600), ("minute", 60)):
        n = round(abs(left) / secs) if abs(left) >= secs else 0
        if n:
            break
    span = f"{n} {unit}{'' if n == 1 else 's'}" if n else "a moment"
    return f"<time datetime='{iso}' title='{iso}'>{'in ' + span if left > 0 else span + ' ago'}</time>"


def _ends(e):
    return f"expires {when(e['expires_at'])}" if e.get("expires_at") else "kept"


def count_of(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def options_html(options, selected):
    return "".join(f"<option value='{v}'{' selected' if v == selected else ''}>{lbl}</option>" for v, lbl in options)


def active_tags(esc, tags, url_without):
    """One line of text: which tags filter the list, each removable."""
    if not tags:
        return ""
    return ("<p class='active'>Tagged " + ", ".join(
        f"#{esc(t)} (<a href='{url_without([x for x in tags if x != t])}'>remove</a>)" for t in tags) + "</p>")


def _family(ctype, kind):
    if kind != "file":
        return kind
    ct = (ctype or "").lower()
    for fam in ("image", "video", "audio", "text"):
        if ct.startswith(fam + "/"):
            return fam
    return "pdf" if "pdf" in ct else "other"


def _load_json(path):
    return _storage.peek_json(path)


def _dir_size(path):
    total = 0
    for dp, _, fns in os.walk(path):
        for fn in fns:
            if fn.endswith(".meta") or fn.endswith(".history") or fn.endswith(".thumb") or fn.endswith(".thumbtmp"):
                continue
            try:
                total += os.path.getsize(os.path.join(dp, fn))
            except OSError:
                pass
    return total


def _iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _tokenize(raw_q):
    """Split a search query into unique lowercased non-empty terms."""
    out, seen = [], set()
    for tok in (raw_q or "").strip().lower().split():
        if tok and tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def _first_image(url, names):
    """The thumbnail of the first picture in a folder or bundle, or None."""
    for n in names:
        if (mimetypes.guess_type(n)[0] or "") in ("image/jpeg", "image/png", "image/webp", "image/gif"):
            return f"{url}/{quote(n)}?thumb=1"
    return None


def _collect_files_and_bundles(kit, now, ttl_hours):
    """Collect live listed single files and bundles from kit.root."""
    root = kit.root
    base = kit.public_base
    out = []
    for e in _storage.scan_entries(root):
        f = e.name
        if f.endswith(".meta") or f.endswith(".thumb") or f.endswith(".thumbtmp"):
            continue
        p = e.path
        try:
            is_file = e.is_file()
            is_dir = not is_file and e.is_dir()
        except OSError:
            continue
        if is_file:
            m = _load_json(p + ".meta")
            if not m or not m.get("listed"):
                continue
            try:
                st = e.stat()
            except OSError:
                continue
            if m.get("retain"):
                expires = None
            else:
                expires = m.get("expires", st.st_mtime + ttl_hours * 3600)
                if expires is None or expires < now:
                    continue
            size = st.st_size
            created = m.get("created", now)
            ctype = m.get("ctype", "application/octet-stream")
            out.append({
                "kind": "file",
                "id": f,
                "url": f"{base}/{f}",
                "name": m.get("name", f),
                "size": size,
                "tags": list(m.get("tags") or []),
                "created_at": _iso(created),
                "expires_at": kit.fmt_exp(expires),
                "content_type": ctype,
                "_family": _family(ctype, "file"),
                "_created": created,
                "_expires": expires,
                "_inner": [],
                "_path": p,
                "_thumb": f"{base}/{f}?thumb=1" if ctype.startswith("image/") else None,
            })
        elif is_dir and f not in (dirs.NS, pics.NS):
            m = _load_json(os.path.join(p, f + ".meta"))
            if not m or not m.get("bundle") or not m.get("listed"):
                continue
            if m.get("retain"):
                expires = None
            else:
                expires = m.get("expires")
                if expires is None or expires < now:
                    continue
            created = m.get("created", now)
            fnames = sorted((m.get("files") or {}).keys())
            out.append({
                "kind": "bundle",
                "bundle": True,
                "id": f,
                "url": f"{base}/{f}",
                "name": m.get("name", f),
                "size": _dir_size(p),
                "files": len(fnames),
                "tags": list(m.get("tags") or []),
                "created_at": _iso(created),
                "expires_at": kit.fmt_exp(expires),
                "_family": "bundle",
                "_created": created,
                "_expires": expires,
                "_inner": fnames,
                "_path": p,
                "_thumb": _first_image(f"{base}/{f}", fnames),
            })
    return out


def _collect_dirs(kit, now, include_hidden=False):
    """Collect live listed dirs via dirs.public_entries (single source of truth)."""
    out = []
    for d in dirs.public_entries(kit, now=now, include_hidden=include_hidden):
        exp = d["expires"]
        out.append({
            "kind": "dir",
            "dir": True,
            "id": d["id"],
            "url": d["url"],
            "name": d["name"],
            "size": d["size"],
            "files": d["files"],
            "tags": list(d["tags"]),
            "created_at": _iso(d["created"]),
            "updated_at": _iso(d["updated"]),
            "expires_at": kit.fmt_exp(exp),
            "_family": "dir",
            "_created": d["created"],
            "_expires": exp,
            "_inner": list(d["file_names"]),
            "_path": os.path.join(kit.root, dirs.NS, d["id"]),
            "_thumb": _first_image(d["url"], sorted(d["file_names"])),
        })
    return out


def _collect_galleries(kit):
    """Collect live listed pics galleries; hidden images never count or leak."""
    out = []
    base = kit.public_base
    for gid, g in pics.all_galleries(kit.root, listed_only=True):
        vis = [(pid, m) for pid, m in pics.all_pics(kit.root, gid) if not m.get("hidden")]
        total_size = sum(int(m.get("size") or 0) for _, m in vis)
        created = g.get("created", 0)
        expires = g.get("expires", 0)
        fnames = [m.get("name", pid) for pid, m in vis if m.get("name")]
        thumb = f"{base}/pics/i/{vis[0][0]}?thumb=1" if vis else None
        out.append({
            "kind": "gallery",
            "gallery": True,
            "id": gid,
            "url": f"{base}/pics/g/{gid}",
            "name": g.get("name") or gid,
            "size": total_size,
            "images": len(vis),
            "tags": [],
            "created_at": _iso(created),
            "expires_at": _iso(expires) if expires else None,
            "_family": "gallery",
            "_created": created,
            "_expires": expires or None,
            "_inner": fnames,
            "_thumb": thumb,
        })
    return out


def _match_and_score(entry, terms):
    """Google-like multi-term AND matching with relevance scoring.

    Searches metadata (name, id, tags, content_type, kind, inner filenames)
    and falls back to bounded full-text search on listed text files.
    Returns `(score, matched_files, snippet)` if every term matches, or `None`.
    Higher score = more relevant.
    """
    if not terms:
        return 0, [], ""
    name_l = entry["name"].lower()
    id_l = entry["id"].lower()
    tags_l = [t.lower() for t in entry["tags"]]
    ctype_l = (entry.get("content_type") or "").lower()
    kind_l = entry["kind"]
    fam_l = entry["_family"]
    inner = entry["_inner"]

    score = 0
    matched_files = []
    matched_set = set()
    texts = None
    snippet = ""

    for tok in terms:
        is_tag_tok = tok.startswith("#") and len(tok) > 1
        needle = tok[1:] if is_tag_tok else tok
        best = 0
        if is_tag_tok:
            if any(t == needle for t in tags_l):
                best = 70
            elif any(needle in t for t in tags_l):
                best = 55
        else:
            if name_l == needle:
                best = max(best, 100)
            elif name_l.startswith(needle):
                best = max(best, 80)
            elif needle in name_l:
                best = max(best, 60)
            if any(t == needle for t in tags_l):
                best = max(best, 65)
            elif any(needle in t for t in tags_l):
                best = max(best, 45)
            for fn in inner:
                if needle in fn.lower():
                    best = max(best, 40)
                    if fn not in matched_set:
                        matched_set.add(fn)
                        matched_files.append(fn)
            if needle in id_l:
                best = max(best, 30)
            if needle in ctype_l or needle == kind_l or needle == fam_l:
                best = max(best, 20)
            if best == 0:
                if texts is None:
                    texts = _load_searchable_texts(entry)
                for fn, body in texts:
                    if needle in body.lower():
                        best = 15
                        if fn and fn not in matched_set:
                            matched_set.add(fn)
                            matched_files.append(fn)
                        if not snippet:
                            snippet = _make_snippet(body, needle)
                        break
        if best == 0:
            return None
        score += best
    return score, matched_files[:5], snippet


def _type_matches(entry, want_type):
    if not want_type or want_type == "all":
        return True
    if want_type == "file":
        return entry["kind"] == "file"
    if want_type in ("dir", "bundle", "gallery"):
        return entry["kind"] == want_type
    return entry["_family"] == want_type


def _highlight(text, terms, escape):
    """Escape-first, highlight-second: wrap matched terms in <mark> safely."""
    if not terms or not text:
        return escape(text or "")
    needles = sorted({t[1:] if t.startswith("#") and len(t) > 1 else t for t in terms if t},
                     key=len, reverse=True)
    needles = [n for n in needles if n]
    if not needles:
        return escape(text)
    pat = re.compile("|".join(re.escape(n) for n in needles), re.IGNORECASE)
    parts = []
    pos = 0
    for m in pat.finditer(text):
        if m.start() > pos:
            parts.append(escape(text[pos:m.start()]))
        parts.append(f"<mark>{escape(m.group(0))}</mark>")
        pos = m.end()
    if pos < len(text):
        parts.append(escape(text[pos:]))
    return "".join(parts)


def _strip_internal(entry):
    return {k: v for k, v in entry.items() if not k.startswith("_")}


def _file_compat_entry(entry):
    """1.76.0-compatible entry for the `files` array (single files & bundles)."""
    return {k: v for k, v in entry.items() if not k.startswith("_")}


def _browse_url(prefix, *, q="", want_type="", tags=(), sort="", order="", explicit_sort=False):
    qs = []
    if want_type:
        qs.append("type=" + quote(want_type, safe=""))
    if q:
        qs.append("q=" + quote_plus(q))
    for t in tags:
        qs.append("tag=" + quote(t, safe=""))
    if explicit_sort and sort:
        qs.append("sort=" + quote(sort, safe=""))
    if order and order != "desc":
        qs.append("order=" + quote(order, safe=""))
    return f"{prefix}/browse" + ("?" + "&amp;".join(qs) if qs else "")


def _render_page(kit, items, counts, *, q_raw, terms, want_type,
                 want_tags, sort, order, explicit_sort):
    esc = kit.html_escape
    prefix = kit.prefix
    base = kit.public_base
    total = len(items)

    def type_label(t, label):
        n = counts.get(t or "all")
        return (t, f"{label} ({n})" if n else label)

    types = [type_label(t, lbl) for t, lbl in _TYPES]
    if want_type and want_type not in dict(types):
        types.append((esc(want_type), esc(want_type)))
    sorts = [("", "Best match" if terms else "Newest")] + ([("created", "Newest")] if terms else []) + [
        ("views", "Most viewed"), ("name", "Name"), ("size", "Largest"), ("expires", "Ending soon")]
    hidden_inputs = [f"<input type='hidden' name='tag' value='{esc(t)}'>" for t in want_tags]

    rows = []
    for e in items:
        url = esc(e["url"])
        kind = e["kind"]
        ct = e.get("content_type", "")
        title_html = _highlight(e["name"], terms, esc)
        if kind in ("dir", "bundle"):
            what = count_of(e["files"], "file")
        elif kind == "gallery":
            what = count_of(e["images"], "image")
        else:
            what = ""
        facts = [_LABELS.get(e["_family"]) or (esc(ct) if ct and ct != "application/octet-stream" else "File"), what, kit.fmt_size(e["size"]), _ends(e),
                 count_of(e["views"], "view") if e.get("views") else ""]

        media = theme.preview(e["_family"], e.get("_thumb"))
        player = ""
        if ct.startswith("audio/"):
            player = f"<audio controls preload=none src='{url}' ></audio>"
        elif ct.startswith("video/"):
            facts.append(f"<a href='{url}'>Play</a>")

        snippets = []
        if e.get("matched_files"):
            mf = ", ".join(_highlight(fn, terms, esc) for fn in e["matched_files"])
            snippets.append(f"<div class='snip'>contains: {mf}</div>")
        if e.get("snippet"):
            snippets.append(f"<div class='snip body'>{_highlight(e['snippet'], terms, esc)}</div>")
        snippet = "".join(snippets)

        for t in e["tags"]:
            next_tags = list(want_tags) if t in want_tags else list(want_tags) + [t]
            thref = _browse_url(prefix, q=q_raw, want_type=want_type, tags=next_tags,
                                sort=sort, order=order, explicit_sort=explicit_sort)
            facts.append(f"<a href='{thref}'>#{esc(t)}</a>")
        n_flags = f" ({e['flags']})" if e.get("flags") else ""
        tools = (theme.share(e["url"], "flagbtn", size=16)
                 + f"<button type='button' class='flagbtn' data-flag-kind='{esc(kind)}' "
                     f"data-flag-id='{esc(e['id'])}' {theme.label('Report')}>{theme.icon('report', 16)}{n_flags}</button>")
        rows.append(
            f"<li data-kind='{esc(kind)}' data-id='{esc(e['id'])}'>{media}<div class='res'>"
            f"<a class='name' href='{url}'>{title_html}</a>{snippet}{player}"
            f"<div class='meta line'><span>{' · '.join(x for x in facts if x)}</span><span class=tools>{tools}</span></div></div></li>")

    if not items:
        if q_raw or want_type or want_tags:
            empty = ("<p class=empty>No public matches"
                     + (f" for <b>{esc(q_raw)}</b>" if q_raw else "")
                     + f". <a href='{prefix}/browse'>Show all public items</a></p>")
        else:
            empty = (f"<p class=empty>No public uploads yet. <a href='{prefix}/'>Upload something</a> and choose "
                     "<b>Public</b>.</p>")
    else:
        empty = ""

    ahint = kit.agent_hint(
        f"curl -A curl '{base}/browse?q=release+docs'  # Google-style multi-term search across files, bundles, dirs & galleries (JSON)",
        f"curl -A curl '{base}/browse?type=dir&tag=demo&sort=created'  # filter by kind/type/tag + sort",
        f"curl -X POST --data-binary @local '{base}/?name=<file>&listed=1'  # upload + publish",
        f"curl -X POST '{base}/<id>?listed=1'  # publish an existing file or bundle",
        f"curl {base}/api                        # full machine-readable API",
    )

    flag_ep = json.dumps(f"{prefix}/browse/flag")
    js = (
        pagecsp.SCRIPT + "(function(){"
        "var f=document.getElementById('searchForm');"
        "if(f){['typeSel','sortSel'].forEach(function(id){"
        "var el=document.getElementById(id);"
        "if(el)el.addEventListener('change',function(){f.submit();});"
        "});}"
        "document.addEventListener('keydown',function(ev){"
        "if(ev.key==='/'&&document.activeElement.tagName!=='INPUT'&&document.activeElement.tagName!=='TEXTAREA'){"
        "var q=document.getElementById('qInput');if(q){ev.preventDefault();q.focus();q.select();}"
        "}});"
        f"var FLAG_URL={flag_ep};"
        "document.addEventListener('click',function(ev){"
        "var b=ev.target.closest&&ev.target.closest('.flagbtn');"
        "if(!b||b.disabled||!b.dataset.flagKind)return;"
        "var reason=window.prompt('Report as spam? Optional reason (Cancel aborts):','');"
        "if(reason===null)return;"
        "b.disabled=true;"
        "fetch(FLAG_URL,{method:'POST',headers:{'Content-Type':'application/json'},"
        "body:JSON.stringify({kind:b.dataset.flagKind,id:b.dataset.flagId,reason:reason||''})})"
        ".then(function(r){return r.json().then(function(j){return{ok:r.ok,j:j};});})"
        ".then(function(res){"
        "if(res.ok&&res.j.flagged){"
        "b.textContent=res.j.hidden?'Reported, now hidden':'Reported';"
        "if(res.j.hidden){var li=b.closest('li');if(li)li.style.opacity='.45';}"
        "}else{b.disabled=false;}"
        "}).catch(function(){b.disabled=false;});"
        "});"
        "})();</script>"
    )

    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        f"{kit.meta_mobile}"
        f"<title>Public uploads — throway</title><style>{kit.base_css}"
        f"{LIST_CSS}</style></head><body><main>{theme.header(prefix)}"
        f"<h1>Public uploads <small>{total}</small></h1>"
        "<p class='sub'>Every other upload stays secret.</p>"
        f"<form class='sbar' id='searchForm' method='get' action='{prefix}/browse'>"
        f"{''.join(hidden_inputs)}"
        f"<input type='search' id='qInput' name='q' value='{esc(q_raw)}' placeholder='Search' aria-label='Search public uploads' autocomplete='off'>"
        f"<select name='type' id='typeSel' aria-label='Type'>{options_html(types, want_type)}</select>"
        f"<select name='sort' id='sortSel' aria-label='Sort by'>{options_html(sorts, sort if explicit_sort else '')}</select>"
        "<button type='submit'>Search</button></form>"
        + active_tags(esc, want_tags, lambda rest: _browse_url(
            prefix, q=q_raw, want_type=want_type, tags=rest, sort=sort, order=order, explicit_sort=explicit_sort))
        + (f"<ul class='pub'>{''.join(rows)}</ul>" if rows else "") + empty +
        f"<p class='foot'><a href='{prefix}/d'>Folders</a> · <a href='{prefix}/pics'>Galleries</a> · "
        f"<a href='{prefix}/admin'>Admin</a></p>"
        f"{ahint}"
        f"</main>{js}{theme.SHARE_JS}</body></html>"
    )


def collect_public(kit, now=None, ttl_hours=4, include_hidden=False):
    """Collect live listed objects across all 4 domains with view + flag counts.
    Auto-hidden spam entries are omitted unless `include_hidden=True` (admin)."""
    from throway import moderation
    now = time.time() if now is None else now
    views_map = get_views(kit.root)
    flags_map = moderation.flag_map(kit.root)
    raw = (
        _collect_files_and_bundles(kit, now, ttl_hours)
        + _collect_dirs(kit, now, include_hidden=include_hidden)
        + _collect_galleries(kit)
    )
    entries = []
    for e in raw:
        key = f"{e['kind']}:{e['id']}"
        rec = flags_map.get(key)
        hidden = bool(rec and rec.get("hidden"))
        if hidden and not include_hidden:
            continue
        e["views"] = int(views_map.get(key) or 0)
        e["flags"] = len(rec.get("reporters") or []) if rec else 0
        entries.append(e)
    return entries


def _collect_all(kit, now, ttl_hours):
    return collect_public(kit, now=now, ttl_hours=ttl_hours, include_hidden=False)


def home_lists(kit, ttl_hours=4, limit=5):
    """Top latest & most-accessed public (`listed=1`) objects for the homepage."""
    now = time.time()
    all_entries = _collect_all(kit, now, ttl_hours)

    def _card(e):
        kind = e["kind"]
        if kind == "dir":
            detail = f"{e['files']} {'file' if e['files'] == 1 else 'files'}"
        elif kind == "gallery":
            detail = f"{e['images']} {'image' if e['images'] == 1 else 'images'}"
        elif kind == "bundle":
            detail = f"{e['files']} {'file' if e['files'] == 1 else 'files'}"
        else:
            detail = kit.fmt_size(e["size"])
        return {
            "kind": kind,
            "family": e["_family"],
            "id": e["id"],
            "url": e["url"],
            "name": e["name"],
            "preview": theme.preview(e["_family"], e.get("_thumb")),
            "detail": detail,
            "views": e["views"],
            "created_at": e["created_at"],
        }

    latest = sorted(all_entries, key=lambda e: e["_created"], reverse=True)[:limit]
    popular = sorted(all_entries, key=lambda e: (e["views"], e["_created"]), reverse=True)[:limit]
    return {
        "latest": [_card(e) for e in latest],
        "popular": [_card(e) for e in popular],
        "total": len(all_entries),
    }


def get(kit, query, ttl_hours=4):
    """GET /browse — unified public search & index across files, bundles, dirs & galleries."""
    qp = {}
    for kv in (query or "").split("&"):
        if not kv:
            continue
        k, _, v = kv.partition("=")
        qp.setdefault(k, []).append(v)

    want_tags = kit.parse_tags([unquote_plus(t) for t in qp.get("tag", [])])
    q_raw = (unquote_plus((qp.get("q") or [""])[0]) or "").strip()
    terms = _tokenize(q_raw)
    want_type = (unquote_plus((qp.get("type") or [""])[0]) or "").strip().lower()
    if want_type == "all":
        want_type = ""

    raw_sort = (unquote_plus((qp.get("sort") or [""])[0]) or "").strip().lower()
    explicit_sort = raw_sort in _VALID_SORTS
    if explicit_sort:
        sort = raw_sort
    else:
        sort = "relevance" if terms else "created"

    order = (unquote_plus((qp.get("order") or [""])[0]) or "desc").strip().lower()
    if order not in ("asc", "desc"):
        order = "desc"
    if not qp.get("order") and sort in _ASC_FIRST and not kit.wants_agent_repr():
        order = "asc"

    now = time.time()
    all_entries = _collect_all(kit, now, ttl_hours)

    # Filter by tags & query first so facet counts reflect the current search
    pre_type = []
    for e in all_entries:
        if want_tags and not all(t in e["tags"] for t in want_tags):
            continue
        scored = _match_and_score(e, terms)
        if scored is None:
            continue
        score, matched_files, snippet = scored
        e["_score"] = score
        if matched_files:
            e["matched_files"] = matched_files
        if snippet:
            e["snippet"] = snippet
        pre_type.append(e)

    counts = {"all": len(pre_type), "file": 0, "bundle": 0, "dir": 0, "gallery": 0}
    for e in pre_type:
        counts[e["kind"]] = counts.get(e["kind"], 0) + 1

    entries = [e for e in pre_type if _type_matches(e, want_type)]

    if sort == "relevance":
        if order == "asc":
            entries.sort(key=lambda e: (e["_score"], e["_created"]))
        else:
            entries.sort(key=lambda e: (e["_score"], e["_created"]), reverse=True)
    elif sort == "views":
        entries.sort(key=lambda e: (e["views"], e["_created"]), reverse=(order != "asc"))
    else:
        def _sort_key(e):
            if sort == "name":
                return e["name"].lower()
            if sort == "size":
                return e["size"]
            if sort == "expires":
                return e["_expires"] if e["_expires"] is not None else float("inf")
            return e["_created"]
        entries.sort(key=_sort_key, reverse=(order != "asc"))

    if kit.wants_agent_repr():
        clean_items = [_strip_internal(e) for e in entries]
        files_out = [_file_compat_entry(e) for e in entries if e["kind"] in ("file", "bundle")]
        dirs_out = [_strip_internal(e) for e in entries if e["kind"] == "dir"]
        gals_out = [_strip_internal(e) for e in entries if e["kind"] == "gallery"]
        payload = {
            "query": {
                "q": q_raw,
                "type": want_type,
                "tags": want_tags,
                "sort": sort,
                "order": order,
            },
            "items": clean_items,
            "files": files_out,
            "dirs": dirs_out,
            "galleries": gals_out,
            "counts": counts,
            "total": len(clean_items),
        }
        return kit.send(200, json.dumps(payload), "application/json")

    html = _render_page(
        kit, entries, counts,
        q_raw=q_raw, terms=terms, want_type=want_type, want_tags=want_tags,
        sort=sort, order=order, explicit_sort=explicit_sort,
    )
    from throway import moderation
    return kit.send(200, moderation.with_admin_bar(kit, html), "text/html")
