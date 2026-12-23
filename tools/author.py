"""Runs inside the disposable authoring guest as its ordinary user."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def main():
    config = json.load(sys.stdin)
    root = Path.home() / "acb"
    checkout = root / "starter"
    home = Path.home() / ".acb"
    cli = home / "bin/claude"
    env = dict(os.environ, PATH=f"{home}/venv/bin:/opt/homebrew/bin:/usr/local/bin:" + os.environ["PATH"],
               ANTHROPIC_BASE_URL=config["endpoint"], ANTHROPIC_AUTH_TOKEN=config["token"],
               ANTHROPIC_API_KEY="", DISABLE_AUTOUPDATER="1", CLAUDE_CODE_ATTRIBUTION_HEADER="0",
               CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", CLAUDE_CODE_AUTO_MODE_SERVER="0",
               CLAUDE_CODE_MAX_CONTEXT_TOKENS=str(config["context"]),
               CLAUDE_CODE_AUTO_COMPACT_WINDOW=str(config["context"]),
               CLAUDE_CODE_MAX_OUTPUT_TOKENS=str(config.get("max_output_tokens", 32768)), DOTNET_NOLOGO="1",
               DOTNET_CLI_TELEMETRY_OPTOUT="1")
    for name in ("ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
                 "ANTHROPIC_DEFAULT_HAIKU_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL"):
        env[name] = config["model"]
    if subprocess.check_output([cli, "--version"], text=True, env=env).strip() != "2.1.332 (Claude Code)":
        raise RuntimeError("Unexpected Claude Code build")
    args = [cli, "-p", "--model", config["model"], "--permission-mode", "bypassPermissions",
            "--output-format", "stream-json", "--verbose", "--no-session-persistence"]
    if config.get("internet") == "off":
        args.extend(["--disallowedTools", "WebSearch", "WebFetch"])
    with (
        (checkout / "ISSUE.md").open("rb") as prompt,
        (root / "transcript.jsonl").open("wb") as out,
        (root / "cli.stderr").open("wb") as err,
    ):
        start = time.monotonic()
        proc = subprocess.Popen(args, cwd=checkout, stdin=prompt, stdout=out,
                                stderr=err, start_new_session=True, env=env)
        try:
            code = proc.wait(timeout=config["seconds"])
            status = "submitted" if code == 0 else "agent_error"
        except subprocess.TimeoutExpired:
            status = "timeout"
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            code = proc.returncode
        elapsed = time.monotonic() - start
    print(json.dumps({"outcome": status, "cli_exit": code, "author_seconds": elapsed}))


if __name__ == "__main__":
    main()
