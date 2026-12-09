"""Bench-owned disposable storage: runtime caches and retained failed guests.

Preview what can be removed, then delete it with --apply:

    python3.12 tools/storage.py --results runs
    python3.12 tools/storage.py --results runs --apply

Only two kinds of item are ever removed:
- the `cache/` folder of a managed oMLX runtime folder that carries the bench's
  marker file and whose server has exited;
- a stopped disposable guest (acb-<32 hex>) that the bench retained after a
  failure, as recorded in runs/.diagnostic-guests.
Evidence (records, transcripts, patches, replies, logs, diagnostics) is never
removed, nor are model files, guest bases or the oMLX app's own ~/.omlx.
"""

import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

MARKER = ".acb-owned"
CACHE = "cache"


def mark(folder, kind):
    """Record that the bench created this folder, and which process uses it."""
    (folder / MARKER).write_text(json.dumps({"kind": kind, "pid": os.getpid()}) + "\n")


def owner(folder):
    try:
        return json.loads((folder / MARKER).read_text())
    except (OSError, ValueError):
        return None


def size(path):
    """Bytes used by a file tree; symlinks are not followed."""
    path = Path(path)
    if not path.exists():
        return 0
    if path.is_file() or path.is_symlink():
        return path.lstat().st_size
    total = 0
    for root, dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def remove_cache(folder):
    """Delete the cache of a stopped bench runtime and note how much was freed."""
    folder = Path(folder)
    if not owner(folder):
        raise ValueError(f"{folder} was not created by the bench")
    cache = folder / CACHE
    if cache.is_symlink() or not cache.is_dir():
        return 0
    freed = size(cache)
    shutil.rmtree(cache)
    (folder / "cache-removed.json").write_text(json.dumps({"bytes": freed}) + "\n")
    return freed


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _locked(folder):
    """True when a bench run holds the results folder's lock."""
    for parent in (folder, *folder.parents):
        lock = parent / ".lock"
        if lock.is_file():
            with lock.open("a") as handle:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return True
                fcntl.flock(handle, fcntl.LOCK_UN)
            return False
    return False


def caches(results):
    """(cache folder, bytes, refusal or None) for each bench runtime cache under results."""
    found = []
    for marker in sorted(Path(results).rglob(MARKER)):
        folder = marker.parent
        info = owner(folder)
        cache = folder / CACHE
        if not info or cache.is_symlink() or not cache.is_dir():
            continue
        refusal = None
        if info.get("pid") and _alive(info["pid"]):
            refusal = "its run is still active"
        elif _locked(folder):
            refusal = "its results folder is locked by a running bench"
        found.append((cache, size(cache), refusal))
    return found


def retained_guests(tart="tart"):
    """(guest name, attempt folder, refusal or None) for failed guests the bench kept."""
    from guest_diagnostics import REGISTRY, VM_NAME
    if not REGISTRY.is_dir():
        return []
    try:
        listing = json.loads(subprocess.check_output([tart, "list", "--format", "json"]))
    except (OSError, subprocess.CalledProcessError, ValueError):
        listing = None
    states = {v.get("Name"): str(v.get("State", "")).lower() for v in listing or [] if str(v.get("Source", "")).lower() == "local"}
    found = []
    for pointer in sorted(REGISTRY.iterdir()):
        name = pointer.name
        if not VM_NAME.fullmatch(name):
            continue
        refusal = None
        if listing is None:
            refusal = "Tart is unavailable"
        elif name not in states:
            refusal = "no such local guest"
        elif states[name] != "stopped":
            refusal = "guest is running"
        found.append((name, Path(pointer.read_text().strip()), refusal))
    return found


def gib(n):
    return f"{n / 2**30:.1f} GiB"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--results", type=Path, default=Path(__file__).resolve().parents[1] / "runs",
                   help="Folder that holds bench results (default: runs/)")
    p.add_argument("--tart", default="tart")
    p.add_argument("--no-guests", action="store_true", help="Do not look at retained guests")
    p.add_argument("--apply", action="store_true", help="Delete the listed items; without it, only preview")
    a = p.parse_args(argv)
    total = 0
    for cache, n, refusal in caches(a.results):
        if refusal:
            print(f"skip   {cache}  ({gib(n)}): {refusal}")
            continue
        total += n
        if a.apply:
            remove_cache(cache.parent)
            print(f"delete {cache}  ({gib(n)})")
        else:
            print(f"would delete {cache}  ({gib(n)})")
    if not a.no_guests:
        for name, folder, refusal in retained_guests(a.tart):
            if refusal:
                print(f"skip   guest {name} ({folder}): {refusal}")
            elif a.apply:
                subprocess.run([a.tart, "delete", name], check=True)
                from guest_diagnostics import REGISTRY
                (REGISTRY / name).unlink(missing_ok=True)
                print(f"delete guest {name}; diagnostics stay in {folder / 'diagnostics'}")
            else:
                print(f"would delete guest {name}; diagnostics stay in {folder / 'diagnostics'}")
    print(("Freed " if a.apply else "Would free ") + gib(total) + " of runtime caches"
          + ("" if a.apply else ". Run again with --apply to delete."))


if __name__ == "__main__":
    sys.exit(main())
