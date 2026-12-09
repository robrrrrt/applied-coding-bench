from pathlib import Path
import sys
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
count=out/'count'
count.write_text(str(int(count.read_text())+1 if count.exists() else 1))
(out/'value.h').write_text('#define GENERATED_VALUE 42\n')
(out/'stamp').write_text('generated\n')
