"""A loopback-only gateway to one model, forwarded to one disposable guest."""

import contextlib
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import thinking


class Endpoint:
    def __init__(self, url, model, key, *, allow_remote=False, auth="bearer"):
        self.url = url.rstrip("/")
        self.model = model
        self.key = key
        parts = urlsplit(self.url)
        if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password
                or parts.query or parts.fragment or (parts.hostname not in ("127.0.0.1", "localhost", "::1")
                and (not allow_remote or parts.scheme != "https"))):
            raise ValueError("Expected a local oMLX HTTP endpoint on the host")
        self.host, self.port = parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)
        self.scheme, self.prefix, self.auth = parts.scheme, parts.path.rstrip("/"), auth
        if auth not in ("bearer", "x-api-key"):
            raise ValueError("Unsupported authentication scheme")

    def headers(self):
        return ({"x-api-key": self.key} if self.auth == "x-api-key" else {"Authorization": "Bearer " + self.key})

    def connection(self, timeout=1800):
        cls = http.client.HTTPSConnection if self.scheme == "https" else http.client.HTTPConnection
        return cls(self.host, self.port, timeout=timeout)

    def request(self, path, method="GET", timeout=60):
        request = Request(self.url + path, method=method,
                          headers=self.headers())
        with urlopen(request, timeout=timeout) as response:
            return json.load(response)

    def status(self):
        models = self.request("/v1/models/status")["models"]
        return next(m for m in models if m["id"] == self.model)


def apply_policy(data, policy):
    data = dict(data)
    mode = policy.get("thinking_mode")
    if mode:
        data["thinking"] = {"type": mode}
        if policy.get("thinking_tokens") is not None:
            data["thinking"]["budget_tokens"] = policy["thinking_tokens"]
    else:
        data.pop("thinking", None)
    output = dict(data.get("output_config", {}))
    if policy.get("effort") is None:
        output.pop("effort", None)
    else:
        output["effort"] = policy["effort"]
    if output: data["output_config"] = output
    else: data.pop("output_config", None)
    for key, default in (("temperature", 1.0), ("top_p", .95), ("top_k", 0)):
        value = policy.get(key, default)
        # top_k 0 means off: send no top_k, since servers differ on whether 0 is accepted.
        if value is None or (key == "top_k" and value == 0): data.pop(key, None)
        else: data[key] = value
    data["max_tokens"] = min(policy["max_output_tokens"], int(data.get("max_tokens", policy["max_output_tokens"])))
    return data


@contextlib.contextmanager
def gateway(endpoint, directory, internet, policy=None, watchdog=None):
    policy = policy or {"max_output_tokens": 32768, "thinking_tokens": None, "thinking_mode": "adaptive", "effort": "high"}
    token = secrets.token_hex(24)
    log_lock = threading.Lock()
    # Request slots shared by everything using this model, so the guest agent can
    # have several requests in flight up to the run's concurrency.
    slots = getattr(endpoint, "slots", None) or threading.BoundedSemaphore(policy.get("concurrency", 1))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_POST(self):
            path = urlsplit(self.path).path
            allowed = ("/v1/messages", "/v1/messages/count_tokens")
            if self.headers.get("x-api-key") != token and self.headers.get("Authorization") != "Bearer " + token:
                self.send_error(403)
                return
            if path not in allowed:
                self.send_error(404)
                return
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 32 * 1024 * 1024:
                    raise ValueError("invalid body length")
                data = json.loads(self.rfile.read(size))
            except (ValueError, TypeError):
                self.send_error(400, "invalid JSON request")
                return
            if data.get("model") != endpoint.model:
                self.send_error(400, "model routing mismatch")
                return
            if not internet and any(
                str(t.get("type", "")).startswith(("web_search", "web_fetch"))
                for t in data.get("tools", [])
            ):
                self.send_error(403, "remote web tools disabled for offline run")
                return
            if watchdog is not None and watchdog.stopped.is_set():
                # The watchdog ended this sample; refuse the agent's further requests.
                self.send_error(503, "sample stopped by the watchdog")
                return
            agent_max_tokens = data.get("max_tokens")
            if path == "/v1/messages":
                data = apply_policy(data, policy)
            body = json.dumps(data, ensure_ascii=False).encode()
            started = time.monotonic()
            record = {"model": data["model"], "endpoint": path, "agent_max_tokens": agent_max_tokens,
                      "issue_input_sha256": hashlib.sha256(json.dumps(
                          data.get("messages", []), ensure_ascii=False, sort_keys=True
                      ).encode()).hexdigest(),
                      "request_sha256": hashlib.sha256(body).hexdigest(),
                      "sampling": {k: data.get(k) for k in ("temperature", "top_p", "top_k", "max_tokens",
                                                            "thinking", "output_config")},
                      "tools": [tool.get("name", tool.get("type")) for tool in data.get("tools", [])]}
            connection = endpoint.connection(timeout=policy.get("transport_timeout_seconds", 1800))
            sent = False
            slot = slots if path == "/v1/messages" else contextlib.nullcontext()
            slot.__enter__()
            try:
                record["queue_seconds"] = time.monotonic() - started
                headers = {"Content-Type": "application/json", **endpoint.headers(),
                           "anthropic-version": self.headers.get("anthropic-version", "2023-06-01")}
                if self.headers.get("anthropic-beta"):
                    headers["anthropic-beta"] = self.headers["anthropic-beta"]
                connection.request("POST", endpoint.prefix + path, body, headers)
                response = connection.getresponse()
                if watchdog is not None and watchdog.enforcing and connection.sock is not None:
                    # A stream that sends nothing for this long is treated as stalled.
                    connection.sock.settimeout(watchdog.stall_seconds)
                stream = watchdog.stream(record["tools"]) if watchdog is not None and path == "/v1/messages" else None
                record["status"] = response.status
                self.send_response(response.status)
                self.send_header("Content-Type", response.getheader("Content-Type", "application/json"))
                self.send_header("Connection", "close")
                self.end_headers()
                sent = True
                record["server_request_id"] = response.getheader("x-omlx-request-id")
                record["response_file"] = f"response-{time.time_ns()}.sse"
                capture = (directory / record["response_file"]).open("wb")
                while chunk := response.read1(65536):
                    capture.write(chunk)
                    capture.flush()
                    # With a watchdog, whole events only, so a reply it cuts ends on an event boundary.
                    self.wfile.write(chunk if stream is None else stream.feed(chunk))
                    self.wfile.flush()
                    if stream is not None:
                        if stream.cut:
                            # The reply is looping. Stop the server's generation and end the reply the
                            # way the output cap would have, so the agent carries on from here.
                            connection.close()
                            tokens = thinking.count(endpoint, stream.text(), timeout=15)  # None when the server has no tokenizer route
                            ending = stream.closing(tokens or 0)
                            capture.write(b": reply cut by the watchdog (loop); the events below came from the gateway\n\n" + ending)
                            self.wfile.write(ending)
                            self.wfile.flush()
                            record["loop_cut"] = {"output_tokens": tokens, "output_chars": stream.size["words"]}
                        if watchdog.stopped.is_set():
                            record["watchdog_stopped"] = watchdog.reason
                        if stream.cut or watchdog.stopped.is_set():
                            break
                else:
                    if stream is not None:
                        self.wfile.write(stream.rest())
                        self.wfile.flush()
            except (OSError, http.client.HTTPException) as exc:
                record["transport_error"] = type(exc).__name__
                if isinstance(exc, TimeoutError) and watchdog is not None and watchdog.enforcing and sent:
                    watchdog.fire("stall", {"silent_seconds": watchdog.stall_seconds})
                if not sent:
                    self.send_error(502, "local inference unavailable")
            finally:
                if "capture" in locals():
                    capture.close()
                if locals().get("stream") is not None:
                    stream.close()
                connection.close()
                slot.__exit__(None, None, None)
                record["elapsed_seconds"] = time.monotonic() - started
                with log_lock, (directory / "inference.jsonl").open("a") as log:
                    log.write(json.dumps(record) + "\n")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port, token
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@contextlib.contextmanager
def guest_tunnel(guest, host_port, directory):
    """SSH reverse forward; the guest only receives a single-run gateway token."""
    with tempfile.TemporaryDirectory() as keys:
        keys = Path(keys)
        key = keys / "identity"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
        guest.run("/bin/sh", "-ec",
                  'umask 077; mkdir -p "$HOME/.ssh"; cat >> "$HOME/.ssh/authorized_keys"',
                  data=key.with_suffix(".pub").read_bytes())
        ip = subprocess.check_output([guest.tart, "ip", "--resolver", "agent", guest.name],
                                     text=True, timeout=20).strip()
        user = guest.run("id", "-un").stdout.decode().strip()
        host_key = guest.run("cat", "/etc/ssh/ssh_host_ed25519_key.pub").stdout.decode().split()
        known = keys / "known_hosts"
        known.write_text(f"{ip} {host_key[0]} {host_key[1]}\n")
        args = ["ssh", "-NT", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
                "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={known}",
                "-o", "ConnectTimeout=15", "-o", "ExitOnForwardFailure=yes",
                "-i", key, "-R", f"127.0.0.1:18777:127.0.0.1:{host_port}", f"{user}@{ip}"]
        with (directory / "tunnel.log").open("wb") as log:
            process = subprocess.Popen(args, stdout=log, stderr=log)
        try:
            for _ in range(20):
                if process.poll() is not None:
                    raise RuntimeError(f"Guest tunnel failed; inspect {directory / 'tunnel.log'}")
                probe = guest.run("/usr/bin/curl", "-s", "--max-time", "2", "-o", "/dev/null",
                                  "http://127.0.0.1:18777/", check=False, timeout=5)
                if probe.returncode == 0:
                    break
                time.sleep(0.5)
            else:
                raise TimeoutError("Guest could not reach local inference gateway")
            yield "http://127.0.0.1:18777"
        finally:
            process.terminate()
            process.wait(timeout=15)
