import asyncio
import json

from aiohttp import ClientSession

from livesub.server import Hub, ServerThread


def test_late_translation_of_older_line_still_reaches_phone():
    hub = Hub()
    server = ServerThread(hub, "127.0.0.1", 8798, {"from": "en", "to": "tr", "version": "test"})
    server.start()
    assert server.ready.wait(10) and server.error is None

    async def run():
        async with ClientSession() as s, s.ws_connect("http://127.0.0.1:8798/ws") as ws:
            assert json.loads((await ws.receive()).data)["type"] == "hello"
            hub.publish({"type": "subtitle", "id": 1, "original": "Hello", "translated": None})
            hub.publish({"type": "clear", "id": 2})
            hub.publish({"type": "subtitle", "id": 1, "original": "Hello", "translated": "Merhaba"})
            got = [json.loads((await ws.receive(timeout=5)).data) for _ in range(3)]
            return got

    try:
        got = asyncio.run(run())
    finally:
        server.stop()
    assert got[-1]["translated"] == "Merhaba"
    assert hub.latest["id"] == 2  # late phones only get the newest state
