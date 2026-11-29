"""The capture -> OCR -> track -> translate loop, running in a background thread."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

import cv2
import numpy as np

from .tracker import SubtitleTracker


def thumbnail(frame: np.ndarray, width: int = 96) -> np.ndarray:
    h, w = frame.shape[:2]
    if w == 0 or h == 0:
        return np.zeros((1, 1), dtype=np.float32)
    height = max(1, int(h * width / w))
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return cv2.resize(gray, (width, height), interpolation=cv2.INTER_AREA).astype(np.float32)


def frame_changed(a: np.ndarray | None, b: np.ndarray, threshold: float = 1.5) -> bool:
    if a is None or a.shape != b.shape:
        return True
    return float(np.mean(np.abs(a - b))) > threshold


class Engine:
    def __init__(
        self,
        source,
        region: dict | None,
        ocr,
        translator,
        publish: Callable[[dict], None],
        interval: float = 0.25,
        log: Callable[[str], None] = print,
    ):
        self.source = source
        self.region = region
        self.ocr = ocr
        self.translator = translator
        self.publish = publish
        self.interval = interval
        self.log = log
        self.tracker = SubtitleTracker()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="livesub-translate")
        self._next_id = 0
        self._id_lock = threading.Lock()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="livesub-engine", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _new_id(self) -> int:
        with self._id_lock:
            self._next_id += 1
            return self._next_id

    def _loop(self) -> None:
        last_thumb = None
        last_text = ""
        errors = 0
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                frame = self.source.grab(self.region)
                thumb = thumbnail(frame)
                if frame_changed(last_thumb, thumb):  # skip OCR while the picture is static
                    last_text = self.ocr.read(frame)
                    last_thumb = thumb
                errors = 0
            except Exception as exc:  # keep running through a lost capture device, etc.
                errors += 1
                if errors == 1 or errors % 20 == 0:
                    self.log(f"[capture] {exc}")
                self._stop.wait(1.0)
                continue

            event = self.tracker.feed(last_text)
            if event is not None:
                self._handle(event)

            self._stop.wait(max(0.0, self.interval - (time.monotonic() - started)))

    def _handle(self, event) -> None:
        msg_id = self._new_id()
        if event.kind == "clear":
            self.publish({"type": "clear", "id": msg_id})
            return
        text = event.text
        self.publish({"type": "subtitle", "id": msg_id, "original": text, "translated": None})
        self._pool.submit(self._translate, msg_id, text)

    def _translate(self, msg_id: int, text: str) -> None:
        started = time.monotonic()
        try:
            translated = self.translator.translate(text)
        except Exception as exc:
            self.log(f"[translate] {exc}")
            translated = None
        ms = int((time.monotonic() - started) * 1000)
        self.log(f"  {text}\n  -> {translated}  ({ms} ms)")
        self.publish({"type": "subtitle", "id": msg_id, "original": text, "translated": translated})
