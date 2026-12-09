"""Pinned fixture toolchains: fetched once on the host, installed into a guest when a fixture needs them.

The tools are listed in environment/catalog-toolchains.json with sizes and SHA-256 hashes. A guest
gets them without network access: the host sends each verified archive through the guest channel.
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import urllib.request

from fixture import ROOT
import tart_guest

SPEC = ROOT / "environment/catalog-toolchains.json"
INSTALLER = ROOT / "tools/install_catalog_tools.py"
SHELL = 'export PATH="$HOME/.acb/venv/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"; exec "$HOME/.acb/venv/bin/python" -'


def spec():
    return json.loads(SPEC.read_text())


def needs(fixture_id):
    """Tool names a fixture needs (the same set for every listed fixture), or an empty list."""
    data = spec()
    return sorted(next(iter(data["platforms"].values()))) if str(fixture_id) in data["fixtures"] else []


def cache_dir():
    return Path(os.environ.get("ACB_TOOLCHAIN_CACHE") or Path.home() / ".cache/applied-coding-bench/toolchains")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch(pin):
    """Path of a verified copy of one archive, downloaded to the host cache if it is not there yet."""
    folder = cache_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (pin["sha256"] + "-" + pin["filename"])
    if not (path.exists() and path.stat().st_size == pin["size"] and sha256(path) == pin["sha256"]):
        partial = path.with_suffix(path.suffix + ".part")
        with urllib.request.urlopen(pin["url"], timeout=600) as reply, partial.open("wb") as out:
            while chunk := reply.read(1 << 20):
                out.write(chunk)
        if partial.stat().st_size != pin["size"] or sha256(partial) != pin["sha256"]:
            partial.unlink()
            raise ValueError("Archive does not match the release pin: " + pin["filename"])
        partial.replace(path)
    return path


def install(guest, names):
    """Install the named tools in a running guest, from the host's verified copies."""
    system = {"Darwin": "darwin", "Linux": "linux"}[guest.run("uname", "-s").stdout.decode().strip()]
    data = spec()
    pins = {name: data["platforms"][system][name] for name in names}
    guest.run("/bin/sh", "-ec", 'mkdir -p "$HOME/.acb/catalog-toolchains"')
    for pin in pins.values():
        guest.run("/bin/sh", "-ec", 'cat > "$HOME/.acb/catalog-toolchains/$0"', pin["filename"],
                  data=fetch(pin).read_bytes(), timeout=600)
    script = INSTALLER.read_bytes() + b"\nmain(" + repr(data).encode() + b", names=" + repr(sorted(names)).encode() + b", staged=True)\n"
    result = guest.run("/bin/sh", "-ec", SHELL, data=script, timeout=900, check=False)
    if result.returncode:
        raise RuntimeError("Installing fixture tools failed: " + result.stderr.decode(errors="replace")[-400:])
    return json.loads(result.stdout)


@contextlib.contextmanager
def using(fixture_id):
    """Guests started in this thread get the fixture's tools installed before it runs."""
    previous = getattr(tart_guest.CONTEXT, "tools", None)
    tart_guest.CONTEXT.tools = needs(fixture_id) or None
    try:
        yield
    finally:
        tart_guest.CONTEXT.tools = previous
