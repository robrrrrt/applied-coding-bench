import subprocess
from pathlib import Path
def build(destination):
    root=Path(destination).resolve();(root/'bin').mkdir(parents=True);(root/'lib').mkdir()
    source=Path(__file__).parent
    lib=root/'lib/libanswer.dylib'
    subprocess.run(['xcrun','clang','-dynamiclib',str(source/'answer.c'),'-install_name',str(lib),'-o',str(lib)],check=True)
    subprocess.run(['xcrun','clang',str(source/'main.c'),str(lib),'-o',str(root/'bin/demo')],check=True)
