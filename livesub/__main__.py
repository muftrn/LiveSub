"""Command line entry point: `livesub run`, `livesub select`, `livesub demo`."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from . import __version__
from .config import Config, default_config_path


def log(msg: str) -> None:
    print(msg, flush=True)


def add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--config", type=Path, default=None, help="settings file (default: ~/.livesub/config.json)")
    p.add_argument("--source", help="screen | screen:N (monitor) | device:N (capture card / OBS virtual camera)")
    p.add_argument("--from", dest="src_lang", help="language of the game's subtitles, e.g. en, ja, de")
    p.add_argument("--to", dest="tgt_lang", help="language to show on your phone, e.g. tr, pt, es, ar")
    p.add_argument("--translator", choices=["opus", "argos", "deepl", "none"],
                   help="opus = free & offline (default); deepl = best quality, needs a key")
    p.add_argument("--deepl-key", dest="deepl_key", help="DeepL API key (saved to your local config for next time)")
    p.add_argument("--port", type=int)
    p.add_argument("--interval", type=float, help="seconds between screen reads (default 0.25)")


def load(args) -> tuple[Config, Path]:
    path = args.config or default_config_path()
    cfg = Config.load(path)
    for key in ("source", "src_lang", "tgt_lang", "translator", "deepl_key", "port", "interval"):
        value = getattr(args, key, None)
        if value is not None:
            if key == "source" and value != cfg.source:
                cfg.region = None  # a region only makes sense for the source it was picked on
            setattr(cfg, key, value)
    return cfg, path


def pick_region(source) -> dict | None:
    from .region import select_region

    log("Select the subtitle area in the window that just opened...")
    return select_region(source.grab_full())


def start_server(cfg: Config):
    from .server import Hub, ServerThread, lan_ip

    hub = Hub()
    info = {"from": cfg.src_lang, "to": cfg.tgt_lang, "version": __version__}
    server = ServerThread(hub, cfg.host, cfg.port, info)
    server.start()
    server.ready.wait(10)
    if server.error is not None:
        raise SystemExit(f"Could not start the web server on port {cfg.port}: {server.error}\nTry --port 8766")
    url = f"http://{lan_ip()}:{cfg.port}"
    log("")
    log("=" * 60)
    log(f"  Open this on your phone or tablet (same Wi-Fi):  {url}")
    log("=" * 60)
    try:
        import qrcode

        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.print_ascii(invert=True)
    except Exception:
        pass
    log("If the phone can't connect, allow Python through Windows Firewall (private networks).")
    return hub, server


def build_pipeline(cfg: Config):
    from .ocr import OcrEngine
    from .translate import make_translator

    log("Loading OCR...")
    ocr = OcrEngine(cfg.min_confidence, cfg.src_lang)
    log(f"Loading translator ({cfg.translator}, {cfg.src_lang} -> {cfg.tgt_lang})...")
    try:
        translator = make_translator(cfg.translator, cfg.src_lang, cfg.tgt_lang, log, cfg.deepl_key or None)
    except RuntimeError as exc:
        raise SystemExit(f"Translator error: {exc}")
    return ocr, translator


def cmd_select(args) -> int:
    from .capture import open_source

    cfg, path = load(args)
    region = pick_region(open_source(cfg.source))
    if region is None:
        log("Cancelled.")
        return 1
    cfg.region = region
    cfg.save(path)
    log(f"Saved subtitle area {region} to {path}")
    return 0


def cmd_run(args) -> int:
    from .capture import open_source
    from .engine import Engine

    cfg, path = load(args)
    source = open_source(cfg.source)
    if args.reselect or not cfg.region:
        region = pick_region(source)
        if region is None:
            log("No subtitle area selected.")
            return 1
        cfg.region = region
    cfg.save(path)

    ocr, translator = build_pipeline(cfg)
    hub, server = start_server(cfg)
    engine = Engine(source, cfg.region, ocr, translator, hub.publish, cfg.interval, log)
    engine.start()
    log("Running. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        log("Stopping...")
    finally:
        engine.stop()
        server.stop()
        source.close()
    return 0


def cmd_demo(args) -> int:
    from .capture import ScreenSource
    from .demo import run_demo_window
    from .engine import Engine

    cfg, _ = load(args)
    ocr, translator = build_pipeline(cfg)
    hub, server = start_server(cfg)

    if args.headless:  # no window, no screen capture: frames are rendered in memory
        from .demo import SUBTITLE_REGION, SyntheticSource

        engine = Engine(SyntheticSource(), SUBTITLE_REGION, ocr, translator, hub.publish, cfg.interval, log)
        engine.start()
        log("Headless demo running. Press Ctrl+C to stop.")
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            engine.stop()
            server.stop()
        return 0

    source = ScreenSource(0)  # all monitors; the demo window reports absolute coordinates
    holder: dict = {}

    def on_ready(abs_region: dict) -> None:
        mon = source.monitor
        region = dict(abs_region, left=abs_region["left"] - mon["left"], top=abs_region["top"] - mon["top"])
        engine = Engine(source, region, ocr, translator, hub.publish, cfg.interval, log)
        engine.start()
        holder["engine"] = engine
        log("Demo running - close the demo window to stop.")

    def on_close() -> None:
        if "engine" in holder:
            holder["engine"].stop()
        server.stop()

    try:
        run_demo_window(on_ready, on_close)
    except KeyboardInterrupt:
        on_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    from .region import enable_dpi_awareness

    enable_dpi_awareness()

    parser = argparse.ArgumentParser(prog="livesub", description="Live translated subtitles for any game, on your phone.")
    parser.add_argument("--version", action="version", version=f"livesub {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_run = sub.add_parser("run", help="start live subtitles (asks for the subtitle area the first time)")
    add_common(p_run)
    p_run.add_argument("--reselect", action="store_true", help="pick the subtitle area again")
    p_run.set_defaults(func=cmd_run)

    p_sel = sub.add_parser("select", help="pick the subtitle area and save it")
    add_common(p_sel)
    p_sel.set_defaults(func=cmd_select)

    p_demo = sub.add_parser("demo", help="try it with a fake game window - no game needed")
    add_common(p_demo)
    p_demo.add_argument("--headless", action="store_true", help="no demo window; render frames in memory")
    p_demo.set_defaults(func=cmd_demo)

    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
