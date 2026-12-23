"""Run one Claude Code authoring attempt in a disposable guest and capture its evidence."""

import json
from pathlib import Path
import re
import threading
import time

from fixture import ROOT, archive, digest, starter_id, write_json
from inference import gateway, guest_tunnel
from tart_guest import disposable
from watchdog import Watchdog


def author(args, endpoint, directory, name, prepared, platform, seconds):
    internet = args.internet == "on"
    start = time.monotonic()
    with disposable(args.tart, getattr(args, platform + "_base"), directory, internet) as guest:
        guest.unpack(archive(name, prepared, grading=False))
        identity = guest.run("/bin/sh", "-ec",
                             'uname -srm; id -un; sudo -n true; "$HOME/.acb/bin/claude" --version')
        (directory / "guest.txt").write_bytes(identity.stdout)
        base_rev = guest.run("/bin/sh", "-ec", 'cd "$HOME/acb/starter"; git init -q; git add -A; '
                             'export GIT_AUTHOR_DATE=2000-01-01T00:00:00Z GIT_COMMITTER_DATE=2000-01-01T00:00:00Z; '
                             'git -c user.name=fixture -c user.email=fixture@localhost '
                             'commit -qm starter; git rev-parse HEAD').stdout.decode().strip()
        if not re.fullmatch(r"[a-f0-9]{40,64}", base_rev):
            raise RuntimeError("Missing baseline commit in guest")
        guest.run("/bin/sh", "-ec", 'cat > "$HOME/acb/author.py"', data=(ROOT / "tools/author.py").read_bytes())
        policy = getattr(args, "fixture_policy", None) or {}
        dog = Watchdog(policy.get("watchdog", "enforce"), policy.get("stall_seconds", 1800))
        with gateway(endpoint, directory, internet, getattr(args, "fixture_policy", None), dog) as (port, token), guest_tunnel(guest, port, directory) as url:
            network = guest.run("/usr/bin/curl", "-fsS", "-o", "/dev/null", "--max-time", "10",
                                "https://example.com/", timeout=15, check=False)
            if (network.returncode == 0) != internet:
                raise RuntimeError("Guest public internet check disagrees with run setting")
            config = {"model": endpoint.model, "endpoint": url, "token": token, "seconds": seconds,
                      "context": args.context, "internet": args.internet,
                      "max_output_tokens": (getattr(args, "fixture_policy", None) or {}).get("max_output_tokens", 32768)}
            setup_end = time.monotonic()
            write_json(directory / "started.json", {"fixture": name, "base_revision": base_rev,
                       "internet": args.internet, "deadline_seconds": seconds})
            finished = threading.Event()

            def stop_agent():
                # Ends the agent when the watchdog stops the sample; author.py then reports its exit.
                while not finished.is_set():
                    if dog.stopped.wait(5):
                        guest.run("/bin/sh", "-c", 'pkill -TERM -f "\\.acb/bin/claude -p" || true', timeout=60, check=False)
                        return

            watcher = threading.Thread(target=stop_agent, daemon=True)
            watcher.start()
            try:
                result = guest.run("/bin/sh", "-ec", 'exec "$HOME/.acb/venv/bin/python" "$HOME/acb/author.py"',
                                   data=json.dumps(config).encode(), timeout=seconds + 60, check=False)
            finally:
                finished.set()
                watcher.join(timeout=90)
            if result.returncode:
                (directory / "worker-error.log").write_bytes(result.stderr)
                raise RuntimeError("Guest author worker failed; a new first attempt must not be inferred")
            record = json.loads(result.stdout)
            for filename in ("transcript.jsonl", "cli.stderr"):
                data = guest.run("/bin/sh", "-ec", f'cat "$HOME/acb/{filename}"').stdout
                (directory / filename).write_bytes(data.replace(token.encode(), b"[run token]"))
            patch = guest.run("/bin/sh", "-ec", 'cd "$HOME/acb/starter"; '
                              'git -c core.hooksPath=/dev/null add -A; '
                              f'git diff --cached --binary --no-ext-diff --no-textconv {base_rev} --').stdout
            (directory / "submission.patch").write_bytes(patch)
            event = None
            used = []
            rejected = 0  # tool results the agent marked as errors (is_error), whatever the reason
            shell_network = False
            for line in (directory / "transcript.jsonl").read_text(errors="replace").splitlines():
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if isinstance(item, dict) and item.get("type") == "result":
                    event = item
                if isinstance(item, dict) and item.get("type") == "user":
                    content = (item.get("message") or {}).get("content")
                    rejected += sum(1 for block in content if isinstance(block, dict) and block.get("type") == "tool_result"
                                    and block.get("is_error")) if isinstance(content, list) else 0
                if isinstance(item, dict) and item.get("type") == "assistant":
                    for block in item.get("message", {}).get("content", []):
                        if isinstance(block, dict) and block.get("type") == "tool_use":
                            used.append(block.get("name"))
                            if block.get("name") == "Bash":
                                command = block.get("input", {}).get("command", "")
                                if re.search(r"\b(curl|wget)\b|https?://|git\s+(clone|fetch|pull)\b", command):
                                    shell_network = True
            record["tool_calls"] = used
            record["tool_result_errors"] = rejected
            record["web_tool_used"] = bool({"WebSearch", "WebFetch"}.intersection(used))
            record["shell_network_indicator"] = shell_network
            if event:
                record["usage"] = event.get("usage")
                record["cli_result_type"] = event.get("subtype")
            if record["outcome"] == "submitted":
                if not event or event.get("is_error") or event.get("subtype") != "success":
                    record["outcome"] = "agent_error"
                elif not patch:
                    record["outcome"] = "empty_patch"
            record["watchdog"] = dog.summary()
            if dog.reason:
                record["outcome"] = dog.reason
            record.update(fixture=name, platform=platform, setup_seconds=setup_end - start,
                          starter_sha256=starter_id(prepared), patch_sha256=digest(patch))
    record["capture_and_teardown_seconds"] = time.monotonic() - start - record["setup_seconds"] - record["author_seconds"]
    log = directory / "inference.jsonl"
    requests = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    record["successful_model_requests"] = sum(r["endpoint"] == "/v1/messages" and r.get("status") == 200
                                               for r in requests)
    if record["outcome"] != "timeout" and record["successful_model_requests"] == 0:
        record["outcome"] = "infrastructure_error"
    write_json(directory / "attempt.json", record)
    return record
