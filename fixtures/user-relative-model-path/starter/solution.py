import json
from pathlib import Path
def configured_path(value, home): return value
def find_draft(candidates, home):
    for candidate in candidates:
        p=Path(candidate)
        try:
            if json.loads((p/'config.json').read_text()).get('draft') is True: return str(p)
        except (OSError,ValueError): pass
    return None
