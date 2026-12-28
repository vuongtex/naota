"""A server that dies for real. `python webhook_child.py <folder> <hook> <where>`: sends one event, prints a line, hangs to be killed."""
import asyncio
import sys

from webhook_lab import Lab


async def main(folder, where):
    async def hang(*_):
        print("at the point", flush=True)
        await asyncio.sleep(600)
    async with Lab(folder, with_runner=False) as l:
        async def reply(request):
            await hang()
        import httpx
        l.hub.attach(transport=httpx.MockTransport(reply), run_ai=hang)
        if where == "before":
            l.hub.attach(resolve=hang)
        if where == "accepted":
            hook = l.sql("SELECT id FROM hooks")[0][0]
            await l.call(hook, sys.argv[3])
            await hang()
        await l.hub.start()
        await hang() if where == "idle" else await asyncio.sleep(600)

asyncio.run(main(sys.argv[1], sys.argv[2]))
