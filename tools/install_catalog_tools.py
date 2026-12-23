"""Install pinned fixture toolchains inside a guest. Run in the guest by tools/fixture_tools.py."""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import tarfile
import zipfile


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main(spec, names=None, staged=False):
    """Install `names` (default all). With `staged`, the archives are already in place and nothing is downloaded."""
    system = {"Darwin": "darwin", "Linux": "linux"}[platform.system()]
    if platform.machine() not in ("arm64", "aarch64"):
        raise ValueError("Expected an ARM64 guest")
    home = Path.home() / ".acb"
    destination = home / "catalog-toolchains"
    destination.mkdir(exist_ok=staged)
    commands = home / "venv/bin"
    measured = {}
    for name, pin in spec["platforms"][system].items():
        if names is not None and name not in names:
            continue
        archive = destination / pin["filename"]
        if not staged:
            subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "2",
                            "--output", str(archive), pin["url"]], check=True, timeout=600)
        if archive.stat().st_size != pin["size"] or sha256(archive) != pin["sha256"]:
            raise ValueError("Archive does not match the release pin: " + name)
        target = destination / name
        target.mkdir()
        if name == "ninja":
            with zipfile.ZipFile(archive) as package:
                (target / "ninja").write_bytes(package.read("ninja"))
            (target / "ninja").chmod(0o755)
            binaries = {"ninja": target / "ninja"}
        else:
            with tarfile.open(archive) as package:
                package.extractall(target, filter="data")
            if name == "go":
                binary_dir = target / "go/bin"
                binaries = {tool: binary_dir / tool for tool in ("go", "gofmt")}
            else:
                roots = list(target.iterdir())
                if len(roots) != 1:
                    raise ValueError("Unexpected CMake archive layout")
                binary_dir = roots[0] / ("CMake.app/Contents/bin" if system == "darwin" else "bin")
                binaries = {tool: binary_dir / tool for tool in ("cmake", "ctest", "cpack")}
        for tool, binary in binaries.items():
            if not binary.is_file():
                raise ValueError("Missing installed binary: " + tool)
            os.symlink(binary, commands / tool)
        version_command = [str(commands / name), "version" if name == "go" else "--version"]
        version = subprocess.check_output(version_command, text=True).splitlines()[0]
        expected = {"cmake": "cmake version " + pin["version"], "ninja": pin["version"],
                    "go": f"go version go{pin['version']} {system}/arm64"}[name]
        if version != expected:
            raise ValueError(f"Unexpected {name} version: {version}")
        measured[name] = {**pin, "reported_version": version,
                          "binaries_sha256": {tool: sha256(binary) for tool, binary in binaries.items()}}
        archive.unlink()
    receipt = {"platform": system, "tools": measured}
    (home / "catalog-toolchains.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, sort_keys=True))
