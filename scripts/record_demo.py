"""Record docs/demo.gif: the demo 'game' on the left, the real phone page on the right.

Nothing on your screen is captured. The game frames are rendered in memory, run
through the real LiveSub pipeline (OCR -> tracker -> translation -> web server),
and the phone side is the real page, rendered by headless Chrome at phone size.

    python scripts/record_demo.py --seconds 27 --out docs/demo.gif
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from livesub.demo import SUBTITLE_REGION, SyntheticSource  # noqa: E402
from livesub.engine import Engine  # noqa: E402
from livesub.ocr import OcrEngine  # noqa: E402
from livesub.server import Hub, ServerThread  # noqa: E402
from livesub.translate import make_translator  # noqa: E402

PHONE_W, PHONE_H = 390, 844
BG = (13, 17, 23)


def find_chrome() -> str:
    candidates = [
        os.environ.get("CHROME_PATH", ""),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        shutil.which("google-chrome") or "",
        shutil.which("chromium") or "",
    ]
    for path in candidates:
        if path and Path(path).exists():
            return path
    raise SystemExit("Chrome/Edge not found; set CHROME_PATH")


class Phone:
    """Headless Chrome driven over the DevTools protocol, emulating a phone."""

    def __init__(self, url: str, port: int = 9333):
        import aiohttp

        self._aiohttp = aiohttp
        self.url, self.port = url, port
        self.profile = tempfile.mkdtemp(prefix="livesub-chrome-")
        self.proc = subprocess.Popen(
            [find_chrome(), "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={self.profile}",
             "--no-first-run", "--hide-scrollbars", f"--window-size={PHONE_W},{PHONE_H}", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self._id = 0

    async def start(self) -> None:
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json") as r:
                    targets = json.load(r)
                page = next(t for t in targets if t.get("type") == "page")
                break
            except Exception:
                await asyncio.sleep(0.2)
        else:
            raise RuntimeError("headless Chrome did not start")
        self.session = self._aiohttp.ClientSession()
        self.ws = await self.session.ws_connect(page["webSocketDebuggerUrl"], max_msg_size=0)
        await self.call("Emulation.setDeviceMetricsOverride",
                        {"width": PHONE_W, "height": PHONE_H, "deviceScaleFactor": 2, "mobile": True})
        await self.call("Page.enable")
        await self.call("Page.navigate", {"url": self.url})
        await asyncio.sleep(2)

    async def call(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        my_id = self._id
        await self.ws.send_str(json.dumps({"id": my_id, "method": method, "params": params or {}}))
        while True:
            msg = json.loads((await self.ws.receive()).data)
            if msg.get("id") == my_id:
                return msg.get("result", {})

    async def screenshot(self) -> Image.Image:
        res = await self.call("Page.captureScreenshot", {"format": "png"})
        return Image.open(io.BytesIO(base64.b64decode(res["data"]))).convert("RGB")

    async def close(self) -> None:
        await self.ws.close()
        await self.session.close()
        self.proc.terminate()
        self.proc.wait(5)
        shutil.rmtree(self.profile, ignore_errors=True)


def font(size: int, bold: bool = False):
    for name in (("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def compose(game: Image.Image, phone: Image.Image, src: str, tgt: str) -> Image.Image:
    gw, gh = 880, int(880 * game.height / game.width)  # 880 x 495
    ph = gh + 60
    pw = int(ph * PHONE_W / PHONE_H)
    W, H = 24 + gw + 40 + pw + 24, 56 + ph + 20
    out = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(out)
    label = font(20, bold=True)
    d.text((24, 16), f"Game on your TV  ·  {src.upper()} subtitles", fill=(230, 237, 243), font=label)
    px = 24 + gw + 40
    d.text((px, 16), f"Your phone  ·  {tgt.upper()}", fill=(34, 211, 238), font=label)
    out.paste(game.resize((gw, gh), Image.LANCZOS), (24, 56 + (ph - gh) // 2))
    # phone body
    d.rounded_rectangle([px - 8, 48, px + pw + 8, 56 + ph + 8], radius=28, fill=(40, 44, 52))
    screen = phone.resize((pw, ph), Image.LANCZOS)
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, pw - 1, ph - 1], radius=22, fill=255)
    out.paste(screen, (px, 56), mask)
    return out


async def record(args) -> None:
    print("Loading OCR and translator...")
    ocr = OcrEngine(language=args.src)
    translator = make_translator(args.translator, args.src, args.tgt)
    hub = Hub()
    server = ServerThread(hub, "127.0.0.1", args.port, {"from": args.src, "to": args.tgt, "version": "demo"})
    server.start()
    server.ready.wait(10)
    if server.error:
        raise SystemExit(server.error)

    phone = Phone(f"http://127.0.0.1:{args.port}/")
    await phone.start()

    source = SyntheticSource()
    engine = Engine(source, SUBTITLE_REGION, ocr, translator, hub.publish, 0.25, log=lambda m: None)
    engine.start()
    print("Recording...")

    frames: list[tuple[Image.Image, float]] = []
    started = time.monotonic()
    while time.monotonic() - started < args.seconds:
        t0 = time.monotonic()
        game = source.render()
        shot = await phone.screenshot()
        frames.append((compose(game, shot, args.src, args.tgt), t0))
        await asyncio.sleep(max(0.0, 1 / args.fps - (time.monotonic() - t0)))

    engine.stop()
    await phone.close()
    server.stop()
    save_gif(frames, Path(args.out), args.width)


def save_gif(frames, out: Path, width: int) -> None:
    # Merge identical consecutive frames into longer ones; use real timing.
    images, durations = [], []
    for i, (img, t) in enumerate(frames):
        nxt = frames[i + 1][1] if i + 1 < len(frames) else t + 0.2
        if width and img.width != width:
            img = img.resize((width, int(img.height * width / img.width)), Image.LANCZOS)
        ms = int((nxt - t) * 1000)
        if images and img.tobytes() == images[-1].tobytes():
            durations[-1] += ms
        else:
            images.append(img)
            durations.append(ms)
    palette_src = images[len(images) // 2].quantize(colors=128, method=Image.MEDIANCUT)
    quantized = [im.quantize(palette=palette_src, dither=Image.Dither.NONE) for im in images]
    out.parent.mkdir(parents=True, exist_ok=True)
    quantized[0].save(out, save_all=True, append_images=quantized[1:], duration=durations, loop=0, optimize=True)
    print(f"Saved {out} ({len(images)} frames, {out.stat().st_size / 1e6:.1f} MB)")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--seconds", type=float, default=27)
    p.add_argument("--fps", type=float, default=6)
    p.add_argument("--width", type=int, default=1100)
    p.add_argument("--from", dest="src", default="en")
    p.add_argument("--to", dest="tgt", default="tr")
    p.add_argument("--translator", default="opus")
    p.add_argument("--port", type=int, default=8799)
    p.add_argument("--out", default=str(ROOT / "docs" / "demo.gif"))
    asyncio.run(record(p.parse_args()))


if __name__ == "__main__":
    main()
