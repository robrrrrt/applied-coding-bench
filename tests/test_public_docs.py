from pathlib import Path
import re
import unittest
ROOT=Path(__file__).resolve().parents[1]
class PublicDocs(unittest.TestCase):
    def test_documentation_links_resolve(self):
        paths=[ROOT/'README.md',ROOT/'FIXTURES.md',ROOT/'results/README.md',*list((ROOT/'docs').glob('*.md'))]
        for p in paths:
            for target in re.findall(r'\]\(([^)]+)\)',p.read_text()):
                if '://' in target or target.startswith('#'):continue
                target=target.split('#')[0]
                self.assertTrue((p.parent/target).exists(),f'{p.relative_to(ROOT)} -> {target}')
