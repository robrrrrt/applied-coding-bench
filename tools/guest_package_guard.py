"""Runs as root inside a Linux clone before any scored author starts."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys

SERVICES = ("apt-daily.service", "apt-daily-upgrade.service")
TIMERS = ("apt-daily.timer", "apt-daily-upgrade.timer")
LOCKS = ("/var/lib/dpkg/lock-frontend", "/var/lib/dpkg/lock",
         "/var/lib/apt/lists/lock", "/var/cache/apt/archives/lock")


def property_value(unit, name):
    return subprocess.check_output(
        ["systemctl", "show", unit, "--property=" + name, "--value"], text=True).strip()


def require_quiet(states, cgroups, root=Path("/sys/fs/cgroup")):
    if any(value not in ("inactive", "failed") for value in states.values()):
        raise RuntimeError("Automatic package service is not quiescent: " + repr(states))
    for group in cgroups:
        if not group:
            continue
        path = (root / group.lstrip("/")).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("Invalid service cgroup")
        for procs in path.rglob("cgroup.procs"):
            if procs.read_text().strip():
                raise RuntimeError("Automatic package service left running descendants")


def main(packages):
    before = {unit: property_value(unit, "ActiveState") for unit in SERVICES}
    groups = [property_value(unit, "ControlGroup") or "/system.slice/" + unit for unit in SERVICES]
    # Stopping timers does not stop an already activating service. Stop and
    # mask both, then reject remaining descendants or held package locks.
    subprocess.run(["systemctl", "mask", "--runtime", "--now", *TIMERS, *SERVICES],
                   check=True, capture_output=True, timeout=90)
    after = {unit: property_value(unit, "ActiveState") for unit in SERVICES}
    require_quiet(after, groups)
    handles = []
    try:
        for name in LOCKS:
            descriptor = os.open(name, os.O_RDWR | os.O_CREAT, 0o640)
            handles.append(descriptor)
            fcntl.lockf(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        audit = subprocess.check_output(["dpkg", "--audit"], text=True)
        if audit.strip():
            raise RuntimeError("Incomplete package transaction: " + audit[-4000:])
        raw = subprocess.check_output(
            ["dpkg-query", "-W", "-f=${Package}\t${Version}\n", *packages], text=True)
        require_quiet({unit: property_value(unit, "ActiveState") for unit in SERVICES}, groups)
        print(json.dumps({"version": 2, "before": before, "after": after,
                          "packages": dict(line.split("\t", 1) for line in raw.splitlines())}))
    finally:
        for descriptor in handles:
            os.close(descriptor)


if __name__ == "__main__":
    main(sys.argv[1:])
