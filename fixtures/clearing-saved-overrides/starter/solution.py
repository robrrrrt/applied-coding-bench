import json
from pathlib import Path
def save_patch(path, model, patch):
    p=Path(path); data=json.loads(p.read_text()) if p.exists() else {'models':{}}
    saved=data['models'].setdefault(model,{})
    for key,value in patch.items():
        if value is not None: saved[key]=value
    p.write_text(json.dumps(data))
def effective(path, model, defaults):
    data=json.loads(Path(path).read_text())
    return dict(defaults,**data['models'].get(model,{}))
