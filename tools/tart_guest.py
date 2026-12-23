"""Manage one disposable Tart guest. No host directories are mounted."""

import contextlib
from pathlib import Path
import subprocess
import threading
import time
import uuid


IMAGES = {
    "darwin": "ghcr.io/cirruslabs/macos-golden-gate-xcode@sha256:d7641b1d985fd53fbac071c663bf249007b9b387e16b7d576144588acb1d93f9",
    "linux": "ghcr.io/cirruslabs/ubuntu@sha256:9e9d40768b0ebc54a2f63077bfd248c69c9f9bf0246539aa3d8668f5d0b35723",
}


class Guest:
    def __init__(self, tart, name):
        self.tart = tart
        self.name = name
        self.prefix = []

    def run(self, *command, data=None, timeout=300, check=True):
        args = [self.tart, "exec"]
        if data is not None:
            args.append("-i")
        args.extend([self.name, *self.prefix, *command])
        return subprocess.run(args, input=data, capture_output=True,
                              timeout=timeout, check=check)

    def unpack(self, archive):
        # The archive is assembled by the controller from trusted fixture inputs.
        self.run("/bin/sh", "-ec", 'mkdir "$HOME/acb" && tar -xf - -C "$HOME/acb"',
                 data=archive)


@contextlib.contextmanager
def running(tart, name, log_dir: Path, internet=True):
    guest = Guest(tart, name)
    log_dir.mkdir(parents=True, exist_ok=True)
    (log_dir / "vm-name").write_text(name + "\n")
    process = None
    try:
        args = [tart, "run", "--no-graphics", "--no-clipboard", "--no-audio"]
        if not internet:
            args.append("--net-host")
        with (log_dir / "boot.log").open("wb") as log:
            process = subprocess.Popen(args + [name], stdout=log, stderr=log)
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"Guest exited before it was ready; see {log_dir / 'boot.log'}")
            try:
                ready = guest.run("/usr/bin/true", timeout=5, check=False)
                if ready.returncode == 0:
                    break
            except subprocess.TimeoutExpired:
                pass
            time.sleep(2)
        else:
            raise TimeoutError(f"Guest agent did not respond in {name}")
        if guest.run("id", "-u").stdout.strip() == b"0":
            guest.run("id", "admin")
            guest.prefix = ["/usr/bin/sudo", "-n", "-H", "-u", "admin", "--"]
        yield guest
    finally:
        if process is not None and process.poll() is None:
            try:
                subprocess.run([tart, "stop", name], timeout=45, check=False)
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=20)


# Set by fixture_tools.using(): the tools each guest started in this thread needs installed first.
CONTEXT = threading.local()

# Disposable guests this process is running: name -> tart executable.
ACTIVE = {}


@contextlib.contextmanager
def disposable(tart, base, log_dir: Path, internet=True):
    name = "acb-" + uuid.uuid4().hex
    subprocess.run([tart, "clone", base, name], check=True)
    ACTIVE[name] = tart
    try:
        with running(tart, name, log_dir, internet) as guest:
            if getattr(CONTEXT, "tools", None):
                import fixture_tools
                fixture_tools.install(guest, CONTEXT.tools)
            yield guest
    finally:
        ACTIVE.pop(name, None)
        subprocess.run([tart, "delete", name], check=True)


def stop_all():
    """Stop this process's disposable guests so their attempts end and clean up."""
    for name, tart in list(ACTIVE.items()):
        subprocess.run([tart, "stop", name], timeout=45, check=False)
