"""Qualify a known starter and reference on each independently cloned grader."""

import argparse
import json
from pathlib import Path
import time

from fixture import ROOT, TARGETS, REVIEW, archive, digest, prepare, starter_id, write_json
from catalog import catalog
from tart_guest import disposable


def grade(tart, base, platform, name, prepared, patch, directory):
    directory.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    with disposable(tart, base, directory) as guest:
        kernel = guest.run("uname", "-sm").stdout.decode().strip()
        expected = {"darwin": "Darwin arm64", "linux": "Linux aarch64"}[platform]
        if kernel != expected:
            raise RuntimeError(f"Expected {expected}, got {kernel}")
        guest.unpack(archive(name, prepared, grading=True, patch=patch))
        ready = time.monotonic()
        result = guest.run("/bin/sh", "-s", "--", name, data=(ROOT / "tools/grade.sh").read_bytes(),
                           timeout=600, check=False)
        graded = time.monotonic()
        (directory / "stdout.log").write_bytes(result.stdout)
        (directory / "stderr.log").write_bytes(result.stderr)
    end = time.monotonic()
    lines = result.stdout.decode(errors="replace").strip().splitlines()
    try:
        verdict = json.loads(lines[-1])
    except (IndexError, ValueError):
        if result.returncode == 0:
            raise RuntimeError(f"Grader returned success without a verdict; inspect {directory}")
        verdict = {"passed": False, "reason": "build or tests exited before final checks"}
    if not isinstance(verdict, dict) or type(verdict.get("passed")) is not bool:
        raise RuntimeError(f"Invalid grader verdict; inspect {directory}")
    record = {"platform": platform, "kernel": kernel, "base": base, "fixture": name,
              "starter_sha256": starter_id(prepared),
              "patch_sha256": digest(patch or b""), "grade": verdict,
              "exit_status": result.returncode, "setup_seconds": ready - start,
              "grade_seconds": graded - ready, "teardown_seconds": end - graded}
    write_json(directory / "result.json", record)
    return record


def intended_failure(name, record):
    verdict = record["grade"]
    if record["exit_status"] != 1 or verdict.get("passed") is not False:
        return False
    if name == "video-limit":
        failures = verdict.get("failures", [])
        return (not verdict.get("errors") and any("limit=4, length=4" in f for f in failures)
                and all("test_decoded_boundary" in f for f in failures))
    if name in REVIEW:
        checks = verdict.get("checks", {})
        return bool(checks) and checks.get("claim_A") is False and any(
            ok is False for key, ok in checks.items() if not key.startswith("claim_"))
    if name not in ("darwin-usage", "linux-usage"):
        checks = verdict.get("checks", {})
        return checks.get("regression") is False and verdict.get("grader_version") is not None
    expected = ({"footprint_offset", "read_offset", "known_record"} if name == "darwin-usage"
                else {"thread_selector", "thread_record", "child_record",
                      "voluntary_offset", "involuntary_offset"})
    checks = verdict.get("checks", {})
    failed = {key for key, ok in checks.items() if not ok}
    if name == "darwin-usage":
        # A process can have zero disk reads. The starter exposes this counter
        # as its footprint, so its live positive-footprint check can also fail.
        failed.discard("live_self")
    return bool(checks) and failed == expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", choices=TARGETS)
    parser.add_argument("--omlx-source", type=Path)
    parser.add_argument("--results", required=True, type=Path, help="New run directory")
    parser.add_argument("--platform", choices=["darwin", "linux"])
    parser.add_argument("--linux-base", help="Default: the fixture's required guest, else acb-linux")
    parser.add_argument("--darwin-base", help="Default: the fixture's required guest, else acb-darwin")
    parser.add_argument("--tart", default="tart")
    args = parser.parse_args()
    required = next((r["overrides"] for r in catalog()["fixtures"] if r["slug"] == args.fixture), {})
    args.linux_base = args.linux_base or required.get("linux_base", "acb-linux")
    args.darwin_base = args.darwin_base or required.get("darwin_base", "acb-darwin")
    targets = TARGETS[args.fixture]
    if args.platform and args.platform not in targets:
        parser.error(f"{args.fixture} grades on {targets}")
    args.results.mkdir(parents=True, exist_ok=False)
    prepared = args.results / "fixture"
    prepare(args.fixture, prepared, args.omlx_source)
    summary = []
    for platform in ([args.platform] if args.platform else targets):
        base = getattr(args, platform + "_base")
        for case in ("starter", "reference"):
            patch = (prepared / "reference.patch").read_bytes() if case == "reference" else None
            label = platform + "-" + case
            print(f"Starting {label}", flush=True)
            row = grade(args.tart, base, platform, args.fixture, prepared, patch, args.results / label)
            expected = (intended_failure(args.fixture, row) if case == "starter" else
                        row["exit_status"] == 0 and row["grade"].get("passed") is True)
            summary.append(dict(row, case=case, qualified=expected))
            write_json(args.results / "summary.json", summary)
            if not expected:
                raise RuntimeError(f"Unexpected {label} verdict; inspect {args.results / label}")
            print(f"Qualified {label}", flush=True)


if __name__ == "__main__":
    main()
