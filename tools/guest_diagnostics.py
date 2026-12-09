"""Collect local evidence before stopping an interrupted scored Tart guest."""

import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys


REGISTRY = Path(__file__).resolve().parents[1] / "runs/.diagnostic-guests"
# Set by `bench.py run --keep-failed-guests`; otherwise a failed guest is deleted
# once its diagnostics are saved.
KEEP_ENV = "ACB_KEEP_FAILED_GUESTS"


def keep_failed():
    return os.environ.get(KEEP_ENV) == "1"
VM_NAME = re.compile(r"acb-[0-9a-f]{32}")

def graded_directory(path):
    return path.name.startswith("grade-") or re.fullmatch(r"(darwin|linux)-(starter|reference)", path.name) is not None


GUEST_PROBE = """
uname -srm
uptime
if test -r /proc/meminfo; then
    cat /proc/meminfo
    cat /proc/pressure/memory 2>/dev/null
    dmesg 2>/dev/null | tail -60
else
    vm_stat
fi
for state in /home/admin/acb/.author-transport /Users/admin/acb/.author-transport; do
    if test -d "$state"; then
        ls -l "$state"
        test ! -f "$state/status" || cat "$state/status"
    fi
done
exit 0
"""


def register(directory):
    directory = directory.resolve()
    if directory.name != "author" and not graded_directory(directory):
        raise ValueError("Expected an author or grader artifact directory")
    name = (directory / "vm-name").read_text().strip()
    if not VM_NAME.fullmatch(name):
        raise ValueError("Expected a disposable benchmark VM")
    REGISTRY.mkdir(mode=0o700, parents=True, exist_ok=True)
    pointer = REGISTRY / name
    tmp = pointer.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(str(directory))
    tmp.replace(pointer)


def register_boot(name):
    # The controller sends the Tart run process's stdout directly to boot.log.
    if not VM_NAME.fullmatch(name):
        return
    try:
        if sys.platform == "darwin":
            path = fcntl.fcntl(1, fcntl.F_GETPATH, bytes(1024)).split(b"\0", 1)[0]
            boot = Path(os.fsdecode(path))
        else:
            boot = Path(os.readlink("/proc/self/fd/1"))
    except OSError:
        return
    if boot.name != "boot.log" or (boot.parent.name != "author" and not graded_directory(boot.parent)):
        return
    if (boot.parent / "vm-name").read_text().strip() == name:
        register(boot.parent)


def interruption(directory):
    if directory.name == "author":
        if (directory / "worker-error.log").exists():
            return "author worker reported a transport or execution error"
        if not all((directory / f).is_file() for f in ("submission.patch", "transcript.jsonl", "cli.stderr")):
            return "authoring or patch capture incomplete"
    if graded_directory(directory):
        if not all((directory / f).is_file() for f in ("stdout.log", "stderr.log")):
            return "grader output capture incomplete"
        err = (directory / "stderr.log").read_bytes()[-4096:]
        if b"Transport became inactive" in err or b"Error: unavailable (14)" in err:
            return "grader transport interrupted"
    return None


def probe(target, filename, command, seconds=5):
    # Diagnostic output is local and bounded. stderr is captured even if the
    # guest is unreachable or the host denies access to its unified log.
    try:
        result = subprocess.run(command, capture_output=True, timeout=seconds)
        status, data = str(result.returncode), result.stdout + result.stderr
    except subprocess.TimeoutExpired as exc:
        status, data = "timed out", (exc.stdout or b"") + (exc.stderr or b"")
    except OSError as exc:
        status, data = "unavailable", str(exc).encode()
    (target / filename).write_bytes(data[-65536:])
    return status


def before_cleanup(tart, action, name):
    """Save diagnostics for an interrupted guest. Return True only when its delete should be suppressed."""
    if not VM_NAME.fullmatch(name):
        return False
    pointer = REGISTRY / name
    try:
        directory = Path(pointer.read_text())
    except FileNotFoundError:
        return False
    try:
        if (directory / "vm-name").read_text().strip() != name:
            raise ValueError("attempt directory now belongs to a different guest")
        reason = interruption(directory)
        target = directory / "diagnostics"
        if reason or target.exists():
            target.mkdir(mode=0o700, exist_ok=True)
            record = target / "incident.json"
            if not record.exists():
                incident = {"guest": name, "reason": reason, "first_cleanup_action": action,
                            "capture_utc": datetime.now(timezone.utc).isoformat(),
                            "disposition": "retain guest disk for inspection" if keep_failed() else "delete guest after diagnostics"}
                # Persist the decision first in case a diagnostic probe fails.
                record.write_text(json.dumps(incident, indent=2) + "\n")
                incident["probes"] = {
                    "host_memory": probe(target, "host-memory.log", ["vm_stat"]),
                    "host_swap": probe(target, "host-swap.log", ["sysctl", "vm.swapusage"]),
                    "guest": probe(target, "guest.log", [tart, "exec", name, "/bin/sh", "-c", GUEST_PROBE]),
                    "host_log": probe(target, "host.log", ["log", "show", "--last", "3m", "--style", "compact",
                        "--predicate", 'process == "tart" OR process == "com.apple.Virtualization.VirtualMachine" OR '
                        '(process == "kernel" AND (eventMessage CONTAINS[c] "jetsam" OR eventMessage CONTAINS[c] "vsock"))']),
                }
                record.write_text(json.dumps(incident, indent=2) + "\n")
            if action == "delete" and keep_failed():
                print(f"Retained failed guest {name}. Diagnostics: {target}", file=sys.stderr)
                return True
            if action == "delete":
                print(f"Deleting failed guest {name}. Diagnostics: {target}", file=sys.stderr)
                pointer.unlink(missing_ok=True)
        elif action == "delete":
            pointer.unlink(missing_ok=True)
    except (OSError, ValueError) as exc:
        if not keep_failed():
            print(f"Could not finish diagnostics for {name}: {exc}. Deleting guest disk.", file=sys.stderr)
            return False
        print(f"Could not finish diagnostics for {name}: {exc}. Preserving guest disk.", file=sys.stderr)
        return action == "delete"
    return False


def manage(action, directory, tart="tart"):
    directory = directory.resolve()
    name = (directory / "vm-name").read_text().strip()
    incident = json.loads((directory / "diagnostics/incident.json").read_text())
    if not VM_NAME.fullmatch(name) or incident.get("guest") != name:
        raise ValueError("Incident does not identify this disposable guest")
    if action == "show":
        print(json.dumps(incident, indent=2))
        print(f"Local probe logs: {directory / 'diagnostics'}")
        return
    if action == "boot":
        subprocess.run([tart, "run", "--no-graphics", "--no-clipboard", "--no-audio", "--net-host", name], check=True)
    elif action == "stop":
        subprocess.run([tart, "stop", name], check=True)
    elif action == "release":
        entries = json.loads(subprocess.check_output([tart, "list", "--format", "json"]))
        rows = [v for v in entries if v.get("Name") == name and v.get("Source", "").lower() == "local"]
        if len(rows) != 1 or str(rows[0].get("State")).lower() != "stopped":
            raise ValueError("Release requires the retained local VM to be stopped")
        subprocess.run([tart, "delete", name], check=True)
        pointer = REGISTRY / name
        if pointer.exists() and Path(pointer.read_text()) == directory:
            pointer.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    for action, help_text in (
        ("attach", "Register an existing attempt using tart_author"),
        ("show", "Print the retained guest's incident and local log directory"),
        ("boot", "Boot the retained disk for host-only inspection"),
        ("stop", "Stop an inspection guest"),
        ("release", "Permanently delete the stopped retained guest disk after inspection"),
    ):
        actions.add_argument("--" + action, metavar="ATTEMPT_DIR", type=Path, help=help_text)
    opts = parser.parse_args()
    action, directory = next((a, d) for a, d in vars(opts).items() if d is not None)
    if action == "attach":
        register(directory)
    else:
        manage(action, directory)
