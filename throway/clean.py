"""throway/clean.py — restart the service with an empty throwaway store (1.93.0).

A normal restart keeps every live object. This command is the deliberate other
way: stop the service, delete all disposable files, bundles and dirs, start it.

  cd /var/www/store
  sudo python3 -m throway.clean /srv/storage2/throway            # only shows
  sudo python3 -m throway.clean /srv/storage2/throway --empty    # asks, then empties

Kept: retained objects, all galleries (pics/), every dotfile (accounts, views),
symlinks, and anything without a readable manifest — that is reported, never
guessed. Only what was shown before the question is deleted."""
import argparse
import os
import subprocess
import sys

if __package__ in (None, ""):
    sys.exit("run it as a module: cd <app folder> && python3 -m throway.clean <store folder>")

from throway import config
from throway import storage as _storage

SIDECARS = (".meta", ".history", ".thumb")


def plan(root):
    """(disposable, retained, unclear): lists of (kind, path)."""
    disposable, retained, unclear = [], [], []
    places = [(root, False)]
    dirs = os.path.join(root, "d")
    if os.path.isdir(dirs) and not os.path.islink(dirs):
        places.append((dirs, True))
    for base, in_d in places:
        for e in sorted(os.scandir(base), key=lambda e: e.name):
            if e.name.startswith(".") or (not in_d and e.name in _storage.NAMESPACES):
                continue
            if any(e.name.endswith(s) and os.path.exists(e.path[:-len(s)]) for s in SIDECARS):
                continue                                   # belongs to the file next to it
            is_dir = e.is_dir(follow_symlinks=False)
            kind = "dir" if in_d else "bundle" if is_dir else "file"
            mp = os.path.join(e.path, e.name + ".meta") if is_dir else e.path + ".meta"
            m = None if e.is_symlink() or os.path.islink(mp) or (in_d and not is_dir) else _storage.read_json(mp)
            (unclear if not m else retained if m.get("retain") or config.endless(m.get("expires")) else disposable).append((kind, e.path))
    return disposable, retained, unclear


def empty(root, chosen):
    """Delete the chosen objects that are still disposable. Returns the count."""
    still = set(plan(root)[0])
    n = 0
    for kind, path in chosen:
        if (kind, path) not in still:
            continue
        if kind == "file":
            for p in (path, *(path + s for s in SIDECARS)):
                if os.path.lexists(p):
                    os.remove(p)
        else:
            _storage.remove_tree(path, root)
        n += not os.path.exists(path)
    return n


def main(argv=None, ask=input, run=subprocess.run):
    ap = argparse.ArgumentParser(prog="python3 -m throway.clean", description="Empty the throwaway store and restart.")
    ap.add_argument("root", help="the store folder (THROWAWAY_ROOT of the service)")
    ap.add_argument("--empty", action="store_true", help="really delete, after a question")
    ap.add_argument("--service", default="throway-store", help="systemd unit to stop and start")
    a = ap.parse_args(argv)
    root = os.path.realpath(a.root)
    if not os.path.isdir(root):
        print(f"no such folder: {root}")
        return 2
    disposable, retained, unclear = plan(root)
    kinds = [k for k, _ in disposable]
    print(f"{root}\n  to delete: {len(disposable)} (" + ", ".join(
        f"{kinds.count(k)} {k}s" for k in ("file", "bundle", "dir")) + ")"
        f"\n  kept: {len(retained)} retained objects, all galleries and accounts")
    for _, p in unclear:
        print(f"  kept, no readable manifest: {os.path.relpath(p, root)}")
    if not a.empty:
        print("Nothing changed. Add --empty to delete.")
        return 0
    if not disposable:
        print("Nothing to delete, no restart.")
        return 0
    try:
        answer = ask(f"All {len(disposable)} links stop working, there is no undo. Type {len(disposable)} to go on: ")
    except EOFError:
        answer = ""
    if answer.strip() != str(len(disposable)):
        print("Cancelled, nothing changed.")
        return 1
    run(["systemctl", "stop", a.service], check=True)
    try:
        n = empty(root, disposable)
    finally:
        run(["systemctl", "start", a.service], check=True)
    print(f"Deleted {n} of {len(disposable)}, {a.service} is running again.")
    return 0 if n == len(disposable) else 1


if __name__ == "__main__":
    sys.exit(main())
