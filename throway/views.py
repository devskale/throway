"""views — links that end after a number of reads (1.99.16).

views=N (1 to config.VIEWS_MAX) on an upload or later on POST /<id>; once=1 is the
short form of views=1, 0 takes the limit away. Single files only. The manifest
holds the reads that are left: "once" for one, "views" for more, so files from
before this release keep working.

What counts: a GET that hands out the content. Not: HEAD, link previews, image
thumbnails, the warning page and the page of a private note."""
from throway import config
from throway import storage as _storage

_ON, _OFF = ("1", "true", "yes", "on"), ("0", "false", "no", "off", "")


def parse(qp):
    """(limit, error): None = not asked for, 0 = no limit."""
    if "views" in qp:
        raw = qp["views"][-1].strip()
        if not (raw.isascii() and raw.isdigit() and int(raw[:9]) <= config.VIEWS_MAX):
            return None, f"Views takes a number from 1 to {config.VIEWS_MAX} (views=)"
        return int(raw), None
    if "once" in qp:
        raw = qp["once"][-1].strip().lower()
        if raw not in _ON + _OFF[:-1]:
            return None, f"invalid once flag: {raw!r} (use once=1 or once=0)"
        return int(raw in _ON), None
    return None, None


def left(meta):
    """Reads that are left, 0 = no limit."""
    meta = meta or {}
    return 1 if meta.get("once") else int(meta.get("views") or 0)


def put(meta, n):
    meta.pop("once", None)
    meta.pop("views", None)
    if n == 1:
        meta["once"] = True
    elif n:
        meta["views"] = n


def fields(meta):
    """For JSON responses."""
    n = left(meta)
    return {**({"once": True} if n == 1 else {}), **({"views_left": n} if n else {})}


def words(n):
    return "Opens once, then it is deleted." if n == 1 else f"Opens {n} more times, then it is deleted."


def take(path, remove, read_only=False):
    """One read: (bytes, reads left after it). Counting and opening happen under
    one lock, so parallel readers never get more than the limit. Raises OSError
    when the file is gone. read_only (HEAD) counts nothing."""
    with _storage.lock_for("files"):
        f = open(path, "rb")
        try:
            meta = _storage.read_json(path + ".meta") or {}
            n = left(meta)
            if not read_only and n:
                n -= 1
                if n:
                    meta = dict(meta)
                    put(meta, n)
                    _storage.atomic_json(path + ".meta", meta)
                else:
                    remove(path)             # the open handle keeps the bytes
        except BaseException:
            f.close()
            raise
    with f:
        return f.read(), n
