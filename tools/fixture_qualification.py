"""Fingerprint the inputs that a fixture qualification depends on."""
import hashlib

from fixture import ROOT


def input_pins(slug):
    directory = ROOT / "fixtures" / slug
    files = [path for path in directory.rglob("*")
             if path.is_file() and "__pycache__" not in path.parts
             and path.suffix not in (".pyc", ".pyo")]
    files += [ROOT / "tools" / name for name in ("fixture.py", "preflight.py", "grade.sh")]
    return {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(files)}
