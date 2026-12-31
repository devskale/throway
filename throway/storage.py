"""Shared storage mechanics — atomic meta writes, locked mutations.

Architecture review candidate 4 (1.52.0). Three namespaces (files, dirs,
pics) sit on ONE mechanics kit; pool accounting and eviction policy stay
per namespace (files evict LRU on the throwaway pool, pics reject 507 on
its own pool — never mixed). What is shared is only the MECHANICS:
atomar schreiben, read-modify-write serialisieren.

Interface (klein & tief, Q1a):
    atomic_json(path, obj)   write JSON via tmp + os.replace — concurrent
                             readers never see a partial file (1.45.2 retro)
    atomic_bytes(path, data) the same for file content (1.86.1)
    locked(ns)               decorator serializing a namespace's mutations:
                             load -> mutate -> save holds the namespace lock
                             for the whole body, so parallel requests can't
                             lose updates (pics had NO lock at all before)
    lock_for(ns)             the namespace's RLock, for modules needing
                             synchronized visibility (dirs._LOCK delegates)

Locks are PER NAMESPACE ("files", "dirs", "pics"; Q4): a like-storm on
pics never blocks a dir mutation. They are RLocks because locked
functions nest (dirs mutators call each other; moderate calls remove_pic).
Lock order where nesting occurs is pics -> files (store_pic's stats bump);
no other cross-namespace nesting exists — keep it that way.

Deliberately NOT locked: pics.store_pic (image processing is too heavy to
serialize; its binary write is atomic, dedupe races only cost a rare
duplicate image) and the sweeps (long pool scans; they lock per removal
via remove_gallery instead).
"""
from collections import OrderedDict
import json
import os
import re
import shutil
import stat
import tempfile
import threading

_LOCKS = {}

NAMESPACES = ("d", "pics")


# Zwischendateien von atomic_json: .<name>.<8 Zeichen>.part
_TMP = re.compile(r"^\..+\.[a-z0-9_]{8}\.part$")

# Leichtgewichtiger Metadaten-Cache (1.87.0): vermeidet wiederholtes
# Oeffnen + JSON-Parsen unveraenderter .meta-Dateien in sweep/evict/browse/
# media/GET /. Jeder Treffer validiert gegen (st_mtime_ns, st_size, st_ino);
# jede eigene Mutation (atomic_json / remove_tree) invalidiert zusaetzlich
# sofort. LRU-gedeckelt, damit der Speicher auch bei vielen Objekten klein bleibt.
_JSON_CACHE_MAX = 8192
_JSON_CACHE = OrderedDict()
_JSON_LOCK = threading.Lock()

# Monotone Generationszaehler je Namespace (z.B. fuer den Homepage-Stats-Cache).
_GENS = {}
_GEN_LOCK = threading.Lock()


def bump_gen(ns="files"):
    """Increment and return the monotonic mutation counter for a namespace."""
    with _GEN_LOCK:
        v = _GENS.get(ns, 0) + 1
        _GENS[ns] = v
        return v


def gen(ns="files"):
    """Current mutation generation for a namespace (0 if untouched)."""
    return _GENS.get(ns, 0)


def _clone_json(v):
    """Fast deep copy for JSON primitives (dict/list/scalar) — keeps
    read_json() callers isolated from the shared read-only cache."""
    if isinstance(v, dict):
        return {k: _clone_json(val) for k, val in v.items()}
    if isinstance(v, list):
        return [_clone_json(x) for x in v]
    return v


def invalidate_json(path):
    """Drop one path from the metadata JSON cache."""
    key = os.path.abspath(path)
    with _JSON_LOCK:
        _JSON_CACHE.pop(key, None)


def clear_json_cache():
    """Drop all entries from the metadata JSON cache (mostly for tests)."""
    with _JSON_LOCK:
        _JSON_CACHE.clear()


def peek_json(path):
    """Read-only cached dict loader for JSON manifests. Validates against
    (st_mtime_ns, st_size, st_ino) on every call so external edits and
    deletions are seen immediately. Callers MUST NOT mutate the returned
    dict — use read_json() when mutating."""
    key = os.path.abspath(path)
    try:
        st = os.stat(key)
    except OSError:
        with _JSON_LOCK:
            _JSON_CACHE.pop(key, None)
        return None
    if not stat.S_ISREG(st.st_mode):
        return None
    sig = (st.st_mtime_ns, st.st_size, st.st_ino)
    with _JSON_LOCK:
        hit = _JSON_CACHE.get(key)
        if hit is not None and hit[0] == sig:
            _JSON_CACHE.move_to_end(key)
            return hit[1]
    try:
        with open(key, "r", encoding="utf-8") as f:
            obj = json.load(f)
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    with _JSON_LOCK:
        _JSON_CACHE[key] = (sig, obj)
        _JSON_CACHE.move_to_end(key)
        while len(_JSON_CACHE) > _JSON_CACHE_MAX:
            _JSON_CACHE.popitem(last=False)
    return obj


def read_json(path):
    """Cached dict loader returning a fresh copy safe for mutation."""
    obj = peek_json(path)
    return _clone_json(obj) if obj is not None else None


def scan_entries(path):
    """Yield os.DirEntry objects under path, skipping atomic_json/bytes
    temp files (.part). Uses scandir to avoid redundant stat syscalls."""
    try:
        with os.scandir(path) as it:
            for entry in it:
                if not _TMP.match(entry.name):
                    yield entry
    except OSError:
        return


def names(path):
    """Sortierte Eintraege ohne die Zwischendateien paralleler Schreiber —
    sie gehoeren keinem Nutzer und verschwinden jederzeit (1.81.0: genau
    daran brachen parallele Uploads in denselben Dir ab)."""
    return sorted(f for f in os.listdir(path) if not _TMP.match(f))


def size(path):
    """Dateigroesse; None, wenn die Datei zwischen Auflisten und Lesen
    verschwunden ist (paralleles DELETE/Eviction)."""
    try:
        return os.path.getsize(path)
    except OSError:
        return None


def mtime(path):
    """Aenderungszeit; None, wenn das Objekt gerade verschwunden ist."""
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def remove_tree(path, root):
    """Einziger Weg, einen Objekt-Ordner zu loeschen (1.79.9). Loescht nur
    ECHTE Kinder von root — nie root selbst, nie etwas darueber oder daneben,
    nie einen Namespace-Container (d, pics). Vorfall 2026-12-30: eine leere
    Id ergab path == root, und der ganze Speicher war weg."""
    r, p = os.path.realpath(root), os.path.realpath(path)
    rel = os.path.relpath(p, r)
    if rel == os.curdir or rel.split(os.sep)[0] == os.pardir or rel in NAMESPACES:
        print(f"[storage] rmtree verweigert: {path!r}", flush=True)
        return False
    shutil.rmtree(p, ignore_errors=True)
    prefix = p + os.sep
    with _JSON_LOCK:
        for k in [k for k in _JSON_CACHE if k == p or k.startswith(prefix)]:
            _JSON_CACHE.pop(k, None)
    bump_gen("files")
    return True


def lock_for(ns):
    """The namespace's reentrant mutation lock (lazily created, stable
    identity per name — dirs and store see the same lock)."""
    lock = _LOCKS.get(ns)
    if lock is None:
        lock = _LOCKS.setdefault(ns, threading.RLock())
    return lock


def locked(ns):
    """Serialize mutations of one namespace. Retro context: likes,
    comments, gallery sliding and create-or-get were unserialized
    load->mutate->save chains — parallel requests lost updates."""
    def deco(fn):
        def wrapper(*a, **kw):
            with lock_for(ns):
                return fn(*a, **kw)
        return wrapper
    return deco


def atomic_bytes(path, data):
    """Replace a stored file in one step (1.86.1). Readers hold no lock: with
    open(path, "wb") a GET between truncate and write saw an empty file. Now it
    sees the old bytes or the new ones. An open handle keeps its version."""
    d = os.path.dirname(os.path.abspath(path))
    # names may be 255 bytes long — the temp name must stay below that
    fd, tmp = tempfile.mkstemp(dir=d, prefix=f".{os.path.basename(path)[:40]}.", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            os.fchmod(f.fileno(), 0o644)
            f.write(data)
        os.replace(tmp, path)
        bump_gen("files")
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def atomic_json(path, obj, bump=True):
    """Write JSON atomically (unique tmp + os.replace) — concurrent readers
    never see a partial file, and concurrent writers never clobber each
    other's temp file. bump=False: not an object change (view counter)."""
    d = os.path.dirname(os.path.abspath(path)) or "."
    base = os.path.basename(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=f".{base}.", suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f)
        os.replace(tmp, path)
        invalidate_json(path)
        if bump:
            bump_gen("files")
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
