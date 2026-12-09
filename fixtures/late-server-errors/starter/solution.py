import asyncio,json
async def stream_json(work, handlers, interval=0.01):
    task=asyncio.ensure_future(work)
    try:
        while not task.done():
            done,_=await asyncio.wait({task},timeout=interval)
            if not done:yield ' '
        yield json.dumps(task.result())
    finally:
        if not task.done():task.cancel()
