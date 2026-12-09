"""Hold the managed oMLX port unused for the lifetime of a local benchmark command."""

import argparse
import contextlib
import errno
import os
import signal
import socket
import subprocess
import sys


@contextlib.contextmanager
def reserve(port):
    with contextlib.ExitStack() as stack:
        for family, address in ((socket.AF_INET6, "::"), (socket.AF_INET, "0.0.0.0")):
            sock = stack.enter_context(socket.socket(family, socket.SOCK_STREAM))
            if family == socket.AF_INET6:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            try:
                sock.bind((address, port))
            except OSError as exc:
                if exc.errno == errno.EADDRINUSE:
                    raise RuntimeError(f"TCP port {port} is in use. Stop the managed server before starting.") from exc
                raise
        # Bound, non-listening sockets reserve both address families and refuse clients.
        yield


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    cmd = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not cmd:
        parser.error("Supply the benchmark command after --")
    with reserve(args.port):
        print(f"Reserved TCP {args.port} on IPv4 and IPv6 for this command.", flush=True)
        if os.name == "posix":
            # A supervisor signal reaches the worker before the reservation is released.
            def terminate(signum, frame):
                raise KeyboardInterrupt
            signal.signal(signal.SIGTERM, terminate)
            signal.signal(signal.SIGHUP, terminate)
        with subprocess.Popen(cmd, start_new_session=True) as proc:
            try:
                return proc.wait()
            except KeyboardInterrupt:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait()
                return 130


if __name__ == "__main__":
    sys.exit(main())
