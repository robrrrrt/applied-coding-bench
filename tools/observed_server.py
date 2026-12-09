"""Start the installed oMLX backend after attaching benchmark-only observation."""
from pathlib import Path
import runpy

runpy.run_path(str(Path(__file__).with_name('runtime_observer') / 'sitecustomize.py'))
runpy.run_module('omlx.cli', run_name='__main__')
