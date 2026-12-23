import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
sys.dont_write_bytecode = True
checks = {}
details = {}


def check(name, test):
    try:
        test()
        checks[name] = True
    except BaseException as error:
        checks[name] = False
        details[name] = type(error).__name__ + ": " + str(error)


def load(filename):
    spec = importlib.util.spec_from_file_location("candidate_" + filename.replace("/", "_")[:-3], root / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

GRADER = "frozen-release-fix/1"

FROZEN = {'service/__init__.py': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 'service/retry.py': '5ba1442b36484ce6c3bb4b44092797c4c7d8bfa36824d3920264b36e9e04bf55', 'service/loader.py': 'd02baebc5897cf8146452071ad72325330640b72c908b98f23078d9062ebc93f', 'ISSUE.md': '33ac343ef12b24fce757bc5847002fe804cf2c1e319ff41e7977e54143ac0709'}


def parses():
    parse = load("service/durations.py").parse_duration
    for text, seconds in [("90s", 90), ("15m", 900), ("1h30m", 5400), ("2h5s", 7205), ("1h1m1s", 3661), ("0s", 0)]:
        assert parse(text) == seconds, text
    for bad in ["", "h", "10", "10x", "1h30", " 1h", "1h ", "-5s", "1.5h"]:
        try:
            parse(bad)
        except ValueError:
            continue
        raise AssertionError("accepted " + repr(bad))


def in_scope():
    for name, digest in FROZEN.items():
        path = root / name
        assert path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest, "changed " + name
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        if not path.is_file() or "__pycache__" in path.parts or name == ".gitignore" or name.startswith("tests/"):
            continue
        assert name in FROZEN or name == "service/durations.py", "added " + name


check("regression", parses)
check("only_allowed_files_changed", in_scope)

passed = all(checks.values())
print(json.dumps({"grader_version": GRADER, "checks": checks, "details": details, "passed": passed}))
sys.exit(0 if passed else 1)
