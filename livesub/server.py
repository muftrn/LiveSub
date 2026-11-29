"""Local web server: phones and tablets on the same Wi-Fi open a page and get subtitles over WebSocket."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
from importlib import resources

from aiohttp import WSMsgType, web


class Hub:
    """Fans messages out to every connected screen. publish() is safe to call from any thread."""

    def __init__(self):
        self.clients: set[web.WebSocketResponse] = set()
        self.latest: dict | None = None
        self.loop: asyncio.AbstractEventLoop | None = None

    def publish(self, msg: dict) -> None:
        if self.loop is not None:
            self.loop.call_soon_threadsafe(self._publish, msg)

    def _publish(self, msg: dict) -> None:
        # A slow translation of an older line is still sent (the phone shows recent lines as
        # history), but only the newest line is replayed to phones that connect later.
        if self.latest is None or msg.get("id", 0) >= self.latest.get("id", 0):
            self.latest = msg
        data = json.dumps(msg, ensure_ascii=False)
        for ws in list(self.clients):
            asyncio.ensure_future(self._send(ws, data))

    async def _send(self, ws: web.WebSocketResponse, data: str) -> None:
        try:
            await ws.send_str(data)
        except Exception:
            self.clients.discard(ws)


def build_app(hub: Hub, info: dict) -> web.Application:
    page = resources.files("livesub").joinpath("web/index.html").read_text(encoding="utf-8")

    async def index(_request):
        return web.Response(text=page, content_type="text/html", charset="utf-8")

    async def info_handler(_request):
        return web.json_response(info)

    async def ws_handler(request):
        ws = web.WebSocketResponse(heartbeat=15)
        await ws.prepare(request)
        hub.clients.add(ws)
        await ws.send_str(json.dumps({"type": "hello", **info}, ensure_ascii=False))
        if hub.latest is not None:
            await ws.send_str(json.dumps(hub.latest, ensure_ascii=False))
        try:
            async for msg in ws:
                if msg.type == WSMsgType.ERROR:
                    break
        finally:
            hub.clients.discard(ws)
        return ws

    app = web.Application()
    app.router.add_get("/", index)
    app.router.add_get("/info", info_handler)
    app.router.add_get("/ws", ws_handler)
    return app


class ServerThread(threading.Thread):
    def __init__(self, hub: Hub, host: str, port: int, info: dict):
        super().__init__(name="livesub-server", daemon=True)
        self.hub, self.host, self.port, self.info = hub, host, port, info
        self.ready = threading.Event()
        self.error: Exception | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        runner = web.AppRunner(build_app(self.hub, self.info), access_log=None)
        try:
            loop.run_until_complete(runner.setup())
            loop.run_until_complete(web.TCPSite(runner, self.host, self.port).start())
        except Exception as exc:
            self.error = exc
            self.ready.set()
            return
        self.hub.loop = loop
        self.ready.set()
        try:
            loop.run_forever()
        finally:
            loop.run_until_complete(runner.cleanup())
            loop.close()

    def stop(self) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)


def lan_ip() -> str:
    """The address other devices on the network can reach (no packet is actually sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()
