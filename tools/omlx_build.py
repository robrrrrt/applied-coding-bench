"""Prepare the pinned oMLX source (also used to build F001), and optionally build the app bundle."""

import argparse
from pathlib import Path
import shlex
import subprocess
import sys

from deployment import environment, sha256, verify
from fixture import ROOT

PATCH = ROOT / "environment/omlx-patches.patch"


def run(*parts, cwd=None):
    args = [str(p) for p in parts]
    print(shlex.join(args), file=sys.stderr, flush=True)
    subprocess.run(args, cwd=cwd, check=True)


def git_value(path, *args):
    return subprocess.check_output(["git", "-C", path, *args], text=True).strip()


def source_tree(source, spec=None):
    """Clone upstream at the pinned base, apply the published patch series, and verify the result."""
    env = spec or environment()
    pins = env["omlx_source"]
    verify("patch series", pins["backend_patch_sha256"], sha256(PATCH))
    if not source.exists():
        run("git", "clone", "--no-checkout", pins["upstream"], source)
        run("git", "-C", source, "checkout", "--detach", pins["base"])
        run("git", "-C", source, "apply", "--index", PATCH)
    verify("base commit", pins["base"], git_value(source, "rev-parse", "HEAD"))
    tree = git_value(source, "write-tree")
    verify("patched oMLX tree", pins["backend_tree"], git_value(source, "rev-parse", tree + ":omlx"))
    run("git", "-C", source, "diff", "--exit-code", "--quiet", "--", "omlx")
    fixture = env["fixture_source"]
    verify("F001 starter", fixture["portable_starter"], git_value(source, "rev-parse", fixture["reference_fix"] + "^"))
    return source


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("source", "build-app"))
    p.add_argument("--source", type=Path, required=True, help="Folder for the oMLX source checkout")
    a = p.parse_args()
    checkout = source_tree(a.source.resolve())
    if a.stage == "build-app":
        run("make", "web", cwd=checkout)
        run("make", "app", cwd=checkout)
    print(checkout)


if __name__ == "__main__":
    main()
