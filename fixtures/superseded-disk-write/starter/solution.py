import asyncio,os,uuid
from pathlib import Path
class DiskStore:
    def __init__(self,root):self.root=Path(root);self.root.mkdir(exist_ok=True)
    def submit(self,key,data,gate):
        async def write():
            await gate.wait()
            tmp=self.root/(key+'.'+uuid.uuid4().hex+'.tmp')
            tmp.write_bytes(data);os.replace(tmp,self.root/key)
        return asyncio.create_task(write())
    def read(self,key):
        p=self.root/key
        return p.read_bytes() if p.exists() else None
