"""throway/options.py — change the upload options of a stored object (1.91.0).

POST /<id>     ?listed=1|0  ?views=<n>|once=1|0  ?ttl=<h|d>  ?move=<name>|1
POST /d/<key>  ?listed=1|0             ?ttl=<h|d>  ?move=<name>

listed, views (throway/views.py) and ttl change the manifest, the link stays. move gives the object
a new address: a file or bundle becomes a dir (1 = generated key), a dir gets a
new name; the old link ends. A taken name is refused: unlike ?share=, a move
must never merge into somebody else's dir.

Locks: dir writes take "files" while holding "dirs", so nothing here may take
"dirs" while holding "files" (see _file_to_dir)."""
import json
import os
import time
from urllib.parse import unquote

from throway import comments, config, dirs, forever, moderation, views
from throway import storage as _storage

KEYS = ("listed", "views", "once", "ttl", "move")
_ON, _OFF = ("1", "true", "yes", "on"), ("0", "false", "no", "off")


def wanted(qp):
    return any(k in qp for k in KEYS)


def _parse(kit, qp, kind):
    """The requested changes, or None when an error was sent."""
    want = {}
    if "listed" in qp:
        v = qp["listed"][-1].strip().lower()
        if v not in _ON + _OFF + ("",):
            kit.err(400, f"invalid listed flag: {v!r} (use listed=1 or listed=0)")
            return None
        want["listed"] = v not in _OFF
    n, bad = views.parse(qp)
    if bad:
        kit.err(400, bad)
        return None
    if n is not None:
        want["views"] = n
    if "ttl" in qp:
        ttl = kit.ttl_or_400(qp, "dir" if kind == "dir" else "file", listed=True)
        if ttl is False:
            return None
        if ttl is None:
            kit.err(400, "ttl needs a value — use minutes (10m), hours (12h) or days (7d)")
            return None
        want["ttl"] = ttl
    if "move" in qp:
        name = unquote(qp["move"][-1]).strip()
        if want:
            kit.err(400, "move= changes the link; send it on its own")
            return None
        if name != "1" or kind == "dir":
            ok, reason = dirs.valid_name(name)
            if not ok:
                kit.err(400, f"this custom link does not work: {reason}")
                return None
        want["move"] = name
    if "views" in want and kind != "file":
        kit.err(400, "a number of views (views=, once=1) works for single files only")
        return None
    return want


def _gate(kit, m, want):
    """True when an error was sent: retained objects need the token."""
    denied = kit.retain_write_denied(m)
    if denied:
        kit.send(denied[0], json.dumps(denied[1]), "application/json")
        return True
    if config.endless(want.get("ttl")) and (m.get("secret") or not want.get("listed", m.get("listed"))):
        kit.err(400, "only public uploads can stay forever: choose Public (listed=1)")
        return True
    if config.endless(want.get("ttl", m.get("expires"))) and want.get("views", views.left(m)):
        kit.err(400, "choose one: forever or a number of views")
        return True
    if m.get("secret") and (want.get("listed") or "move" in want):
        kit.err(400, "a private note cannot be listed or moved")
        return True
    if m.get("retain") and ("ttl" in want or want.get("views")):
        kit.err(400, "retained objects never expire — ttl= and views= do not apply")
        return True
    return False


def _movable(kit, kind, key, m):
    if views.left(m):
        kit.err(400, "a number of views works for single files only — send views=0 first, then move")
    elif moderation.is_hidden(kit.root, kind, key):
        kit.err(403, "reported objects cannot be moved")
    else:
        return True
    return False


def _set(m, want):
    if want.get("listed"):
        m["listed"] = True
    elif "listed" in want:
        m.pop("listed", None)
    if "views" in want:
        views.put(m, want["views"])


def _taken(kit, name):
    return kit.err(400, f"the name {name!r} is taken — choose another one")


def post_file(kit, fid, qp):
    """POST /<id> — single file or bundle."""
    path = os.path.join(kit.root, os.path.basename(fid))
    bundle = os.path.isdir(path)
    mp = os.path.join(path, fid + ".meta") if bundle else path + ".meta"
    with _storage.lock_for("files"):
        m = _storage.read_json(mp) if os.path.exists(path) else None
        if not m or kit.meta_expired(m, time.time()):
            return kit.err(404, "not found")
        want = _parse(kit, qp, "bundle" if bundle else "file")
        if want is None or _gate(kit, m, want):
            return None
        if "move" not in want:
            _set(m, want)
            if "ttl" in want:
                m["expires"] = time.time() + want["ttl"]
            if not m.get("listed"):
                forever.end(m, config.TTL_HOURS * 3600)      # no longer public: the normal time again
            kit.atomic_json(mp, m)
            if config.endless(m.get("expires")):
                forever.evict(kit.root)
            return kit.send(200, kit.file_result(fid) if not bundle else json.dumps({
                "id": fid, "url": f"{kit.public_base}/{fid}", "bundle": True,
                "listed": bool(m.get("listed")),
                "persistence": kit.persistence_block("bundle", m.get("expires")),
                "expires_at": kit.fmt_exp(m.get("expires"))}), "application/json")
        if not _movable(kit, "bundle" if bundle else "file", fid, m):
            return None
        if comments.counts(m)[0]:
            return kit.err(400, "this object has comments — they belong to this link, it cannot be moved")
        files = _read(path, fid, m, bundle)
    return _file_to_dir(kit, path, fid, m, bundle, files, want["move"])


def _read(path, fid, m, bundle):
    """[(name, bytes, content type)] of a file or bundle."""
    if not bundle:
        with open(path, "rb") as f:
            return [(m.get("name") or fid, f.read(), m.get("ctype"))]
    out = []
    for name, ctype in (m.get("files") or {}).items():
        with open(os.path.join(path, name), "rb") as f:
            out.append((name, f.read(), ctype))
    return out


def _file_to_dir(kit, path, fid, m, bundle, files, name):
    """Write the dir, then remove the original if nobody changed it meanwhile.
    One lock at a time; a failure leaves the original untouched."""
    if dirs._files_rejected(kit, files):
        return None
    with dirs._LOCK:
        key = dirs.new_key() if name == "1" else name
        target = dirs._path(key)
        if os.path.exists(target):
            if not kit.meta_expired(dirs._meta(key), time.time()):
                return _taken(kit, key)
            _storage.remove_tree(target, kit.root)
        os.makedirs(target)
        now = time.time()
        created = m.get("created", now)
        new = {"type": "dir", "created": created, "updated": now, "files": {},
               "listed": bool(m.get("listed")), "tags": m.get("tags", [])}
        new["id" if name == "1" else "name"] = key
        if "comments_enabled" in m:
            new["comments_enabled"] = m["comments_enabled"]
        if m.get("renderable") and not m.get("generated"):
            new["renderable"] = True
        if m.get("retain"):
            new["retain"] = True
        else:
            # same end as before; later activity slides it like any dir
            new["max_age"] = int(min(max(m["expires"] - created, dirs.MIN_AGE), dirs.MAX_AGE))
        dirs._write_files(kit, key, target, new, files, create=True)
        if not m.get("retain"):
            new["expires"] = m["expires"]
            kit.atomic_json(dirs._meta_path(key), new)
    kit.bump_stats(-len(files), -sum(len(d) for _, d, _ in files))   # moved, not uploaded again
    with _storage.lock_for("files"):
        try:
            same = _read(path, fid, m, bundle) == files
        except OSError:
            same = False
        if same:
            kit.remove_object(path, bundle)
    if not same:
        with dirs._LOCK:
            _storage.remove_tree(target, kit.root)
        return kit.err(412, "the object changed while it was being moved — try again")
    return dirs.response(kit, key, target, new)


def post_dir(kit, key, qp):
    """POST /d/<key> without files."""
    with dirs._LOCK:
        m = dirs._meta(key)
        if not m or m.get("type") != "dir" or kit.meta_expired(m, time.time()):
            return kit.err(404, "not found")
        want = _parse(kit, qp, "dir")
        if want is None:
            return None
        denied = dirs._write_denied(kit, key)
        if denied:
            return kit.send(denied[0], json.dumps(denied[1]), "application/json")
        if _gate(kit, m, want):
            return None
        if "move" in want:
            return _rename_dir(kit, key, m, want["move"])
        _set(m, want)
        if "ttl" in want:
            now = time.time()
            ever = config.endless(want["ttl"])
            m["max_age"] = dirs.DEFAULT_AGE if ever else want["ttl"]
            m["expires"] = now + want["ttl"] if ever else min(now + want["ttl"], m.get("created", now) + dirs.ABS_MAX)
        if not m.get("listed"):
            forever.end(m, m.get("max_age") or dirs.DEFAULT_AGE)
        kit.atomic_json(dirs._meta_path(key), m)
        if config.endless(m.get("expires")):
            forever.evict(kit.root)
        return dirs.response(kit, key, dirs._path(key), m)


def _rename_dir(kit, key, m, name):
    """Caller holds the dirs lock. The manifest carries comments and tokens along."""
    if name == key:
        return dirs.response(kit, key, dirs._path(key), m)
    if not _movable(kit, "dir", key, m):
        return None
    src, target = dirs._path(key), dirs._path(name)
    if os.path.exists(target):
        if not kit.meta_expired(dirs._meta(name), time.time()):
            return _taken(kit, name)
        _storage.remove_tree(target, kit.root)
    if os.path.exists(os.path.join(src, name + ".meta")) or os.path.exists(os.path.join(src, name + ".history")):
        return kit.err(400, f"a file in this dir blocks the name {name!r} — choose another one")
    m.pop("id", None)
    m["name"] = name
    # the new manifest first: whatever fails, one readable manifest remains
    kit.atomic_json(os.path.join(src, name + ".meta"), m)
    if os.path.exists(dirs._history_path(key)):
        os.rename(dirs._history_path(key), os.path.join(src, name + ".history"))
    os.rename(src, target)
    os.remove(os.path.join(target, key + ".meta"))
    _storage.invalidate_json(os.path.join(src, key + ".meta"))
    _storage.invalidate_json(os.path.join(src, name + ".meta"))
    _storage.bump_gen("files")
    return dirs.response(kit, name, target, m)
