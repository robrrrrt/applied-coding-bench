"""Read a process-scoped runtime log across date/size rotation boundaries."""
import hashlib
from pathlib import Path


def read_runtime_logs(path):
    path = Path(path)
    # Each benchmark server has a fresh, private runtime directory. Its rotated
    # logs belong to that same process; a midnight rollover is not a new load.
    files = [p for p in sorted(path.parent.glob(path.name + ".*")) if p.is_file()]
    if path.is_file():
        files.append(path)
    if not files:
        raise FileNotFoundError(path)
    chunks, pins = [], {}
    for source in files:
        data = source.read_bytes()
        chunks.append(data.decode(errors="replace"))
        pins[source.name] = hashlib.sha256(data).hexdigest()
    return "\n".join(chunks), pins
