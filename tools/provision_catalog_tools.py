"""Derive a pinned build-tool guest without modifying its base guest."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
import uuid

from fixture import ROOT, write_json
from reserve_port import reserve
from tart_guest import running
from deployment import ENVIRONMENT, environment, sha256, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=["darwin", "linux"])
    parser.add_argument("--name", required=True)
    parser.add_argument("--results", required=True, type=Path)
    parser.add_argument("--tart", default=str(ROOT / "tools/pinned_guest_tools"))
    parser.add_argument("--base", help="Locally provisioned base; pins its own guest bytes")
    args = parser.parse_args()
    if not args.name or "/" in args.name:
        parser.error("Use a local guest name")
    standard = "acb-" + args.platform
    base = args.base or standard
    baseline = environment()["guests"][standard]
    guest_root = Path(os.environ.get("TART_HOME", str(Path.home() / ".tart"))) / "vms"
    if (guest_root / args.name).exists():
        raise FileExistsError("Refusing to replace a guest: " + args.name)
    spec_path = ROOT / "environment/catalog-toolchains.json"
    spec = json.loads(spec_path.read_text())
    installer = ROOT / "tools/install_catalog_tools.py"
    script = installer.read_bytes() + b"\nmain(" + repr(spec).encode() + b")\n"
    inventory = (ROOT / "tools/guest_versions.py").read_bytes()
    shell = 'export PATH="$HOME/.acb/venv/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"; exec "$HOME/.acb/venv/bin/python" -'
    with reserve(8000):
        args.results.mkdir(parents=True, exist_ok=False)
        actual_base = {name: sha256(guest_root / base / name) for name in baseline["files_sha256"]}
        if not args.base:
            verify("original guest", baseline["files_sha256"], actual_base)
        start = time.monotonic()
        stage = "acb-tools-" + uuid.uuid4().hex
        subprocess.run([args.tart, "clone", base, stage], check=True)
        try:
            with running(args.tart, stage, args.results / "guest") as guest:
                before = json.loads(guest.run("/bin/sh", "-ec", shell, data=inventory).stdout)
                verify("original toolchain", baseline["toolchain"], before)
                result = guest.run("/bin/sh", "-ec", shell, data=script, timeout=2700, check=False)
                (args.results / "stdout.log").write_bytes(result.stdout)
                (args.results / "stderr.log").write_bytes(result.stderr)
                if result.returncode:
                    raise RuntimeError("Toolchain provisioning failed; inspect " + str(args.results))
                tools = json.loads(result.stdout)
                after = json.loads(guest.run("/bin/sh", "-ec", shell, data=inventory).stdout)
                verify("preserved toolchain", before, after)
                guest.run("sync")
            subprocess.run([args.tart, "clone", stage, args.name], check=True)
            record = {"name": args.name, "derived_from": base, "base_environment_sha256": sha256(ENVIRONMENT), "base_files_sha256": actual_base,
                      "vcpus": baseline["vcpus"], "memory_mib": baseline["memory_mib"],
                      "toolchain": after, "additional_tools": tools,
                      "toolchain_manifest_sha256": sha256(spec_path), "installer_sha256": sha256(installer),
                      "files_sha256": {name: sha256(guest_root / args.name / name)
                                       for name in baseline["files_sha256"]},
                      "elapsed_seconds": time.monotonic() - start}
            write_json(args.results / "image.json", record)
        finally:
            subprocess.run([args.tart, "delete", stage], check=True)
    print(f"Prepared {args.name}; receipt: {args.results / 'image.json'}")


if __name__ == "__main__":
    main()
