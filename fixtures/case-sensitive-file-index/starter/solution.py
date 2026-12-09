from pathlib import Path
def index_files(directory):
    root=Path(directory)
    return {p.relative_to(root).as_posix().casefold():p.read_bytes() for p in root.rglob('*') if p.is_file() and not p.is_symlink()}
