"""Stable fixture IDs and effective policies shared by planning, execution and reports."""
import json
from pathlib import Path
from fixture import ROOT, digest

CATALOG = ROOT / "fixtures/catalog.json"


def catalog():
    return json.loads(CATALOG.read_text())


def select(ids=None, groups=None):
    rows = catalog()["fixtures"]
    ids = {str(int(str(i).removeprefix("F"))).zfill(3) for i in (ids or [])}
    groups = set(groups or [])
    known_ids = {r["id"] for r in rows}
    known_groups = {r["group"] for r in rows}
    if ids - known_ids or groups - known_groups:
        raise ValueError(f"Unknown fixture IDs/groups: {sorted(ids-known_ids)}, {sorted(groups-known_groups)}")
    return [r for r in rows if (not ids and not groups) or r["id"] in ids or r["group"] in groups]


def policy(row, internet="on", passes=3):
    if passes < 1:
        raise ValueError("Passes must be positive")
    result = dict(catalog()["defaults"])
    result.update(row.get("overrides", {}))
    result.update(fixture_id=row["id"], fixture_version=row["version"], kind=row["kind"], group=row["group"], passes=passes)
    # An offline fixture is a hard prohibition, never relaxed by a CLI flag.
    result["internet"] = "off" if result["internet"] == "off" or internet == "off" else "on"
    if result["thinking_tokens"] is not None and result["thinking_tokens"] >= result["max_output_tokens"]:
        raise ValueError("Thinking budget must leave room for the answer")
    return result


def policy_id(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())
