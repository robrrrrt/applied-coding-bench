"""Fingerprint the inference runtime, checkpoints, host and controller sources."""

import hashlib
import json
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import sys

from fixture import ROOT

ENVIRONMENT = ROOT / "environment/environment.json"
CHECKPOINTS = ROOT / "environment/checkpoints.json"
SITE = Path("Resources/Python/framework-mlx-base/lib/python3.11/site-packages")
PACKAGES = ("mlx", "mlx_metal", "mlx_lm", "mlx_vlm", "transformers", "tokenizers",
            "safetensors", "numpy", "jinja2", "tiktoken", "openai_harmony", "huggingface_hub",
            "xgrammar", "fastapi", "uvicorn")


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


def output(*cmd):
    return subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT).strip()


def host(omlx_cli, tart):
    contents = Path(omlx_cli).resolve().parents[1]
    backend = contents / "Resources/omlx"
    site = contents / SITE
    with (contents / "Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    packages = {}
    for name in PACKAGES:
        meta, = site.glob(name + "-*.dist-info/METADATA")
        packages[name] = next(line[9:] for line in meta.read_text().splitlines() if line.startswith("Version: "))
    files = [Path(omlx_cli).resolve(), contents / "Resources/Python/__venvstacks__/venvstacks.json",
             (contents / "Resources/Python/cpython-3.11/bin/python3").resolve()]
    files.extend(backend.rglob("*.so"))
    files.extend(p for p in (site / "mlx").rglob("*") if p.suffix in (".so", ".dylib", ".metallib"))
    softnet = shutil.which("softnet")
    return {
        "omlx": {"version": info["CFBundleShortVersionString"], "build": info["CFBundleVersion"],
                 "bundled_python": output(contents / "Resources/Python/cpython-3.11/bin/python3", "-V"),
                 "backend_python_sha256": tree_hash(backend, backend.rglob("*.py")),
                 "context_corpora_sha256": tree_hash(backend, (backend / "admin/bench_corpora").glob("*.*")),
                 "binary_sha256": {p.relative_to(contents).as_posix(): sha256(p) for p in files},
                 "packages": packages},
        "host": {"macos": output("sw_vers", "-productVersion"), "build": output("sw_vers", "-buildVersion"),
                 "kernel": platform.release(), "arch": platform.machine(), "controller_python": platform.python_version(),
                 "openssh": output("ssh", "-V"), "git": output("git", "--version")},
        "virtualization": {"tart": output(tart, "--version"), "tart_sha256": sha256(Path(shutil.which(tart))),
                           "softnet": output(softnet, "--version"), "softnet_sha256": sha256(Path(softnet))}}


def inference_dependencies(cli):
    site = Path(cli).resolve().parents[1] / SITE
    dirs = ("mlx", "mlx_lm", "mlx_vlm", "transformers", "tokenizers", "safetensors",
            "openai_harmony", "tiktoken", "jinja2", "xgrammar")
    result = {}
    for name in dirs:
        root = site / name
        if not root.is_dir():
            raise FileNotFoundError(root)
        files = (p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                 and p.suffix not in (".pyc", ".pyo"))
        result[name] = tree_hash(root, files)
    return result


def hardware():
    values = {key: output("sysctl", "-n", key) for key in
              ("machdep.cpu.brand_string", "hw.memsize", "hw.physicalcpu", "iogpu.wired_limit_mb")}
    info = json.loads(output("system_profiler", "SPDisplaysDataType", "-json"))["SPDisplaysDataType"]
    gpu, = [entry for entry in info if entry.get("spdisplays_vendor") == "sppci_vendor_Apple"]
    values["gpu_cores"] = gpu["sppci_cores"]
    values["metal"] = gpu.get("spdisplays_mtlgpufamilysupport", gpu.get("spdisplays_metal"))
    return values


def model_files(path):
    extensions = {".json", ".txt", ".jinja", ".safetensors", ".py", ".model", ".tiktoken"}
    return {p.name: sha256(p) for p in sorted(path.iterdir()) if p.is_file() and p.suffix in extensions}


def verify(label, expected, actual):
    if isinstance(expected, dict) and isinstance(actual, dict):
        if expected.keys() != actual.keys():
            raise ValueError(f"{label} file or field set differs: {sorted(expected.keys() ^ actual.keys())}")
        for key in expected:
            verify(f"{label}.{key}", expected[key], actual[key])
    elif expected != actual:
        raise ValueError(f"{label} differs: expected {expected}, found {actual}")


def source_pins():
    """Hash every controller source file, so a run records the harness it used."""
    return {str(path.relative_to(ROOT / "tools")): sha256(path)
            for path in sorted((ROOT / "tools").rglob("*"))
            if path.is_file() and "__pycache__" not in path.parts
            and (path.suffix in (".py", ".sh") or path.name in ("tart_author", "pinned_guest_tools"))}


def runtime_epoch(omlx_cli):
    """The pinned runtime epoch when the app is the pinned build, else `unpinned:<version>`.

    The version string names the build (for example `0.8.6rc2+local.r2`); the full app
    fingerprint is recorded separately in each deployment receipt.
    """
    contents = Path(omlx_cli).resolve().parents[1]
    with (contents / "Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    found = f'{info["CFBundleShortVersionString"]} (build {info["CFBundleVersion"]})'
    pinned = environment()["reference_runtime"]["omlx"]
    if (pinned["version"], pinned["build"]) == (info["CFBundleShortVersionString"], info["CFBundleVersion"]):
        return pinned["epoch"]
    return "unpinned:" + found


def app_fingerprint(omlx_cli):
    """Hash the whole installed oMLX app: launcher, native binary, backend and bundled packages."""
    contents = Path(omlx_cli).resolve().parents[1]
    files = [p for p in contents.rglob("*") if p.is_file() and "__pycache__" not in p.parts
             and p.suffix not in (".pyc", ".pyo")]
    return tree_hash(contents, files)
