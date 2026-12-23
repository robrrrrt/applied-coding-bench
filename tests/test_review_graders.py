import ast
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ("percentile-accounting", "frame-attribution", "death-window")


class ReviewGraders(unittest.TestCase):
    def test_evidence_symbols_match_the_starter_definitions(self):
        for name in REVIEW:
            folder = ROOT / "fixtures" / name
            defined = set()
            for path in (folder / "starter").glob("*.py"):
                if not path.name.startswith("test_"):
                    defined |= {n.name for n in ast.walk(ast.parse(path.read_text()))
                                if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and not n.name.startswith("__")}
            listed = re.search(r"^STARTER_SYMBOLS=(\[.*\])$", (folder / "grade.py").read_text(), re.M).group(1)
            self.assertEqual(set(ast.literal_eval(listed)), defined, name)


if __name__ == "__main__":
    unittest.main()
