"""Qualify a fixture's starter and reference like preflight.py, installing the fixture's tools first if it needs any.

Takes the same arguments as preflight.py.
"""
import runpy
import sys

from catalog import catalog
from fixture import ROOT
import fixture_tools

if __name__ == "__main__":
    slug = sys.argv[1] if len(sys.argv) > 1 else None
    row = next((r for r in catalog()["fixtures"] if r["slug"] == slug), None)
    with fixture_tools.using(row["id"] if row else None):
        runpy.run_path(str(ROOT / "tools/preflight.py"), run_name="__main__")
