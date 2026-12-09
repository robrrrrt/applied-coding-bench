"""Materialize a history-free starter and a separate known-good patch."""

import argparse
from pathlib import Path
import shutil
import subprocess


HERE = Path(__file__).resolve().parent
START = "c6b306bfc1ec86c628d8e5c6ba7b04fc7235403e"
FIX = "2b70b3327f52045a8fe2e5de458a24cd282797e3"
MODULE = "omlx/utils/video.py"


def prepare(source, output):
    def git(*args):
        return subprocess.check_output(["git", "-C", source, *args])

    if git("rev-parse", FIX + "^").decode().strip() != START:
        raise ValueError("Reference fix does not have the pinned starter parent")
    output.mkdir(parents=True, exist_ok=False)
    starter = output / "starter"
    for name in (MODULE, "omlx/exceptions.py", "LICENSE"):
        path = starter / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(git("show", f"{START}:{name}"))
    # Limit imports to the upload slice. The upstream package initializers
    # load unrelated inference utilities unavailable on the Linux guest.
    for name in ("omlx/__init__.py", "omlx/utils/__init__.py"):
        (starter / name).touch()
    (starter / "tests").mkdir()
    shutil.copyfile(HERE / "smoke.py", starter / "tests/test_upload.py")
    shutil.copyfile(HERE / "issue.md", starter / "ISSUE.md")
    (output / "reference.patch").write_bytes(
        git("diff", "--binary", START, FIX, "--", MODULE)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Local jundot/omlx Git clone")
    parser.add_argument("output", type=Path, help="New fixture directory")
    args = parser.parse_args()
    prepare(args.source, args.output)
