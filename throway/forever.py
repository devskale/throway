"""forever — public uploads without an end, in a ring of their own (1.99.10).

Narrow interface:
  - end(m, default) -> back to a normal lifetime, for uploads that stop being public
  - evict(root) -> oldest upload first, until the ring fits its budget; the removed paths

ttl=forever needs listed=1. Such uploads leave the throwaway pool and the media
rings and share THROWAWAY_PUBLIC_POOL_BYTES: nothing runs out by time, the
oldest makes room for the newest. 0 switches the option off and keeps what is
there. What marks them is the end far in the future (config.endless), so every
expiry check just works.
"""
import os
import time

from throway import config, storage

_SIDE = (".meta", ".thumb", ".history", ".thumbtmp")


def end(m, default):
    if config.endless(m.get("expires")):
        m["expires"] = time.time() + default


def _manifest(path, is_dir):
    return storage.peek_json(os.path.join(path, os.path.basename(path) + ".meta") if is_dir else path + ".meta") or {}


def _mine(m):
    return not m.get("retain") and config.endless(m.get("expires"))


def _units(root):
    """[(created, path, is_dir, bytes)] of the ring, oldest first."""
    out = []
    for base, in_d in ((root, False), (os.path.join(root, "d"), True)):
        for e in storage.scan_entries(base):
            if e.name.startswith(".") or e.name.endswith(_SIDE) or not in_d and e.name in storage.NAMESPACES:
                continue
            try:
                is_dir = e.is_dir()
                m = _manifest(e.path, is_dir)
                if not _mine(m):
                    continue
                size = sum(f.stat().st_size for f in os.scandir(e.path) if f.is_file()) if is_dir else e.stat().st_size
            except OSError:
                continue
            out.append((m.get("created", 0), e.path, is_dir, size))
    return sorted(out)


@storage.locked("files")
def evict(root):
    """Something bigger than the whole ring goes first, not everything else."""
    if config.PUBLIC_POOL <= 0:
        return []
    units, gone = _units(root), []
    total = sum(u[3] for u in units)
    for _created, path, is_dir, size in sorted(units, key=lambda u: u[3] <= config.PUBLIC_POOL):
        if total <= config.PUBLIC_POOL:
            break
        if not _mine(_manifest(path, is_dir)):       # changed since the scan
            continue
        if is_dir:
            storage.remove_tree(path, root)
        else:
            for side in ("", *_SIDE):
                if os.path.lexists(path + side):
                    os.remove(path + side)
            storage.invalidate_json(path + ".meta")
            storage.bump_gen("files")
        total -= size
        gone.append(path)
    return gone
