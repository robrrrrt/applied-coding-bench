from pathlib import Path
def apply_event(root,index,relative_path,flags):
    result=dict(index);p=Path(root)/relative_path
    if p.is_file() and not p.is_symlink():result[relative_path]=p.read_text()
    else:result.pop(relative_path,None)
    return result
