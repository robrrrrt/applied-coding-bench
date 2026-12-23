class Resource:
    def __init__(self,release):self.release=release;self.closed=False
    async def close(self):
        if self.closed:return
        await self.release()
        self.closed=True
