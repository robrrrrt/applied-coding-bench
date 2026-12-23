"""Prepare public worktrees and assemble separate author and grader inputs."""

import difflib
import hashlib
import io
import json
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile


ROOT = Path(__file__).resolve().parents[1]
TARGETS = {"video-limit": ("linux", "darwin"), "darwin-usage": ("darwin",),
           "linux-usage": ("linux",)}
REVIEW = ("percentile-accounting", "frame-attribution", "death-window")
TARGETS.update({name: ("linux", "darwin") for name in REVIEW})
GRADERS = {"video-limit": ("grade.py",), "darwin-usage": ("grade.py", "oracle.c"),
           "linux-usage": ("Grade.cs", "Grade.csproj", "oracle.c")}

GRADERS.update({name: ("grade.py",) for name in REVIEW})
_registry = ROOT / "fixtures/catalog.json"
if _registry.exists():
    for _row in json.loads(_registry.read_text())["fixtures"]:
        if _row["kind"] == "coding" and _row["status"] != "blocked":
            TARGETS.setdefault(_row["slug"], tuple(_row.get("targets", ("linux", "darwin"))))
            GRADERS.setdefault(_row["slug"], ("grade.py",))

def prepare(name, output, source=None):
    here = ROOT / "fixtures" / name
    if name == "video-limit":
        if source is None:
            raise ValueError("The portable fixture needs --omlx-source")
        subprocess.run([sys.executable, here / "prepare.py", source, output], check=True)
    else:
        output.mkdir(parents=True, exist_ok=False)
        shutil.copytree(here / "starter", output / "starter",
                        ignore=shutil.ignore_patterns("__pycache__", "bin", "obj"))
        if (here / "reference.patch").exists():
            shutil.copyfile(here / "reference.patch", output / "reference.patch")
            (output / "starter/.gitignore").write_text("__pycache__/\n*.pyc\n")
            return
        if name == "darwin-usage":
            filename = "usage.py"
            changes = [("resident read_bytes start", "resident footprint start"),
                       ("footprint written_bytes", "read_bytes written_bytes")]
        else:
            filename = "UsageReader.cs"
            changes = [("long Involuntary, Voluntary;", "long Voluntary, Involuntary;"),
                       ("Thread(Query? query = null)\n        => Read(-1,",
                        "Thread(Query? query = null)\n        => Read(1,")]
        original = (output / "starter" / filename).read_text()
        repaired = original
        for old, new in changes:
            if repaired.count(old) != 1:
                raise ValueError(f"Reference repair drift in {filename}")
            repaired = repaired.replace(old, new)
        diff = difflib.unified_diff(original.splitlines(True), repaired.splitlines(True),
                                    fromfile="a/" + filename, tofile="b/" + filename)
        (output / "reference.patch").write_text("".join(diff))
    (output / "starter/.gitignore").write_text("__pycache__/\n*.pyc\n[Bb]in/\n[Oo]bj/\n")


def archive(name, prepared, *, grading, patch=None):
    content = io.BytesIO()
    with tarfile.open(fileobj=content, mode="w") as tar:
        tar.add(prepared / "starter", arcname="starter")
        if grading:
            for filename in GRADERS[name]:
                tar.add(ROOT / "fixtures" / name / filename, arcname="grader/" + filename)
        if patch is not None and patch:
            info = tarfile.TarInfo("submission.patch")
            info.size = len(patch)
            tar.addfile(info, io.BytesIO(patch))
    return content.getvalue()


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    tmp.replace(path)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def starter_id(prepared):
    root = prepared / "starter"
    files = [(p.relative_to(root).as_posix(), digest(p.read_bytes()))
             for p in sorted(root.rglob("*")) if p.is_file()]
    return digest(json.dumps(files, separators=(",", ":")).encode())
