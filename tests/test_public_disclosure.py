"""Published files must not contain private source identifiers or local machine details."""

import hashlib
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

# SHA-256 of lower-case identifiers from private source. Hashes keep
# this check from republishing the names it guards against. Adjacent word pairs
# are also checked, so spaced or hyphenated spellings of a two-word name match.
PRIVATE_IDENTIFIERS = {
    '2ffa4f305e471ce27746e97b928a2ab48ea49cc108a206317a17504d4d2f436e',
    '3599de677d4635bd6c4f2936acf2e762aa08d050d4a9d3797647b77c089b1c78',
    '4814e1dedff635109f74daa739c3112b35637d3c71d15e1119a41ddc7aa6a7d3',
    '75f3367cc369a343ba5979d4f51f09bdc7e2c0539a714102b00c3f9a05355e37',
    '80be5ab305331035366973558816a518f79770dc08612e2b2f24553f8a960c2d',
    '8ba3a832b785cd8ed55a9a33c8cf56100d3ed155c24fbe8e500b92ee4aa044a9',
    '8f7c0084f250be946cf904e86567bd4a5aecfd12cff7a2ad62610efa9308d008',
    'c03d01b62a971a91e029f59216b9d9ab31bf283fa787e65322dc1f2a66ed02b0',
    'dcc99c735cab017a683b3c2b8f76464c92a1687bda389fbf167d3c1eda391f1f',
}
# Guest accounts and the shared model folder are generic; any other home directory is personal.
HOME = re.compile(r"/(?:Users|home)/(?!admin\b|Shared\b)[A-Za-z0-9._-]+")
PRIVATE_IP = re.compile(r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})\b")
ALLOWED_EMAIL_DOMAINS = {"users.noreply.github.com", "example.com"}


def published_files():
    try:
        names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
        paths = [ROOT / n for n in names.decode().split("\0") if n]
    except (OSError, subprocess.CalledProcessError):
        paths = [p for p in ROOT.rglob("*") if ".git" not in p.parts]
    paths += [p for p in (ROOT / "site").rglob("*")] if (ROOT / "site").is_dir() else []
    for path in paths:
        if path.is_file() and path.resolve() != Path(__file__).resolve():
            try:
                yield path, path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue


def findings(text):
    found = []
    words = re.findall(r"[a-z0-9]+", text.lower())
    for candidate in {*words, *(a + b for a, b in zip(words, words[1:]))}:
        if hashlib.sha256(candidate.encode()).hexdigest() in PRIVATE_IDENTIFIERS:
            found.append("private identifier")
    found += ["home directory " + m for m in HOME.findall(text)]
    found += ["private address " + m for m in PRIVATE_IP.findall(text)]
    found += ["email domain " + d for d in EMAIL.findall(text) if d.lower() not in ALLOWED_EMAIL_DOMAINS]
    return found


class PublicDisclosure(unittest.TestCase):
    def test_detector_matches_known_forms(self):
        self.assertEqual(findings("/Users/admin/acb and /Users/Shared/Models"), [])
        self.assertTrue(findings("see /Users/someone/project"))
        self.assertTrue(findings("host 192.168.1.20"))
        self.assertTrue(findings("mail me@corp.internal"))
        self.assertEqual(findings("29024288+x@users.noreply.github.com"), [])

    def test_published_files_are_clean(self):
        problems = {}
        for path, text in published_files():
            hits = findings(text)
            if hits:
                problems[path.relative_to(ROOT).as_posix()] = sorted(set(hits))
        self.assertEqual(problems, {})

if __name__ == "__main__":
    unittest.main()
