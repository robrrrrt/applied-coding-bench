from pathlib import Path
def validate(build,donor,directory):
    if build.get('implementation')!=donor.get('implementation'):raise ValueError('different implementation')
    if not list(Path(directory).rglob('_ext*.so')):raise ValueError('missing extensions')
