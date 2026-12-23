from collections import OrderedDict
from pathlib import Path
class Cache:
    def __init__(self,root,limit):self.root=Path(root);self.root.mkdir(exist_ok=True);self.limit=limit;self.entries=OrderedDict()
    def put(self,model,key,data):
        if len(data)>self.limit:return False
        identity=(model,key);p=self.root/(model+'-'+key)
        self.entries.pop(identity,None);p.write_bytes(data);self.entries[identity]=(p,len(data))
        while sum(size for (owner,_),(path,size) in self.entries.items() if owner==model)>self.limit:
            victim=next(k for k in self.entries if k[0]==model)
            path,_=self.entries.pop(victim);path.unlink()
        return True
    def get(self,model,key):
        identity=(model,key)
        if identity not in self.entries:return None
        self.entries.move_to_end(identity);return self.entries[identity][0].read_bytes()
