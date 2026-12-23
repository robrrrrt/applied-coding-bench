"""Create a named reusable Tart base for Applied Coding Bench."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
import uuid

from tart_guest import IMAGES, running
from deployment import verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=IMAGES)
    parser.add_argument("--name", required=True, help="New local prepared image name")
    parser.add_argument("--results", required=True, type=Path, help="New provisioning record directory")
    parser.add_argument("--tart", default="tart")
    parser.add_argument("--memory-mib", type=int, default=4096)
    args = parser.parse_args()
    args.results.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    script = Path(__file__).with_name("provision.sh").read_bytes()
    stage = "acb-build-" + uuid.uuid4().hex
    base = IMAGES[args.platform]
    subprocess.run([args.tart, "clone", base, stage], check=True)
    try:
        subprocess.run([args.tart, "set", stage, "--cpu", "4", "--memory", str(args.memory_mib)], check=True)
        with running(args.tart, stage, args.results) as guest:
            result = guest.run("/bin/sh", "-se", data=script, timeout=2700, check=False)
            (args.results / "stdout.log").write_bytes(result.stdout)
            (args.results / "stderr.log").write_bytes(result.stderr)
            if result.returncode:
                raise RuntimeError(f"Guest provisioning failed; see {args.results}")
            inventory = Path(__file__).with_name("guest_versions.py").read_bytes()
            measured = guest.run("/bin/sh", "-ec",
                                 'export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"; '
                                 'exec "$HOME/.acb/venv/bin/python" -', data=inventory)
            toolchain = json.loads(measured.stdout)
            (args.results / "toolchain.json").write_text(json.dumps(toolchain, indent=2) + "\n")
            spec = json.loads((Path(__file__).resolve().parents[1]/"environment/platforms.json").read_text())
            baseline = spec["platforms"][args.platform]
            verify(args.platform + " toolchain", baseline["toolchain"], toolchain)
            guest.run("sync")
        subprocess.run([args.tart, "clone", stage, args.name], check=True)
        record = {"name": args.name, "upstream_image": base, "vcpus": 4,
                  "memory_mib": args.memory_mib, "claude_version": "2.1.332",
                  "toolchain": toolchain,
                  "script_sha256": hashlib.sha256(script).hexdigest(),
                  "elapsed_seconds": time.monotonic() - start}
        (args.results / "image.json").write_text(json.dumps(record, indent=2) + "\n")
    finally:
        subprocess.run([args.tart, "delete", stage], check=True)


if __name__ == "__main__":
    main()
