"""Record what a run used: the installed oMLX app and the controller sources. Nothing is pinned."""

import hashlib
import json
from pathlib import Path
import plistlib
import sys

from fixture import ROOT

ENVIRONMENT = ROOT / "environment/environment.json"


def environment():
    return json.loads(ENVIRONMENT.read_text())


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        # Avoid populating the host file cache when checking large weights or guest disks.
        if sys.platform == "darwin" and path.stat().st_size > 64 * 1024**2:
            import fcntl
            fcntl.fcntl(stream, fcntl.F_NOCACHE, 1)
        for chunk in iter(lambda: stream.read(4 * 1024**2), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_hash(base, files):
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(p.relative_to(base).as_posix().encode() + b"\0" + bytes.fromhex(sha256(p)))
    return h.hexdigest()


def source_pins():
    """Hash every controller source file, so a run records the harness it used."""
    return {str(path.relative_to(ROOT / "tools")): sha256(path)
            for path in sorted((ROOT / "tools").rglob("*"))
            if path.is_file() and "__pycache__" not in path.parts
            and (path.suffix in (".py", ".sh") or path.name in ("tart_author", "pinned_guest_tools"))}


def app_fingerprint(omlx_cli):
    """Hash the whole installed oMLX app: launcher, native binary, backend and bundled packages."""
    contents = Path(omlx_cli).resolve().parents[1]
    files = [p for p in contents.rglob("*") if p.is_file() and "__pycache__" not in p.parts
             and p.suffix not in (".pyc", ".pyo")]
    return tree_hash(contents, files)


def app_identity(omlx_cli):
    """The installed oMLX app as found: its version, build and a hash of its files."""
    contents = Path(omlx_cli).resolve().parents[1]
    with (contents / "Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    return {"omlx_version": info["CFBundleShortVersionString"], "omlx_build": info["CFBundleVersion"],
            "app_sha256": app_fingerprint(omlx_cli)}
