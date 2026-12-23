import asyncio
class StoreQueue:
    def __init__(self):self.pending=[]
    def submit(self,work):
        task=asyncio.ensure_future(work);self.pending.append(task);return task
    async def drain(self):
        batch=self.pending;self.pending=[]
        await asyncio.gather(*batch,return_exceptions=True)
