"""Frame sources.

* ScreenSource: grabs part of a monitor. Works for PC games, emulators, and the
  preview window of OBS or any capture-card app.
* DeviceSource: reads a video device directly (HDMI capture card, OBS virtual camera).

Both return BGR numpy arrays.
"""

from __future__ import annotations

import sys
import threading

import numpy as np


class ScreenSource:
    def __init__(self, monitor: int = 1):
        self.monitor_index = monitor
        self._local = threading.local()  # mss handles are not shareable across threads

    def _sct(self):
        sct = getattr(self._local, "sct", None)
        if sct is None:
            import mss

            sct = mss.mss()
            self._local.sct = sct
        return sct

    @property
    def monitor(self) -> dict:
        monitors = self._sct().monitors
        if not 0 <= self.monitor_index < len(monitors):
            raise ValueError(
                f"Monitor {self.monitor_index} not found (available: 0..{len(monitors) - 1}, 0 = all monitors)"
            )
        return monitors[self.monitor_index]

    def grab_full(self) -> np.ndarray:
        return _bgra_to_bgr(self._sct().grab(self.monitor))

    def grab(self, region: dict | None) -> np.ndarray:
        if region is None:
            return self.grab_full()
        mon = self.monitor
        box = {
            "left": mon["left"] + int(region["left"]),
            "top": mon["top"] + int(region["top"]),
            "width": int(region["width"]),
            "height": int(region["height"]),
        }
        return _bgra_to_bgr(self._sct().grab(box))

    def close(self) -> None:
        pass


class DeviceSource:
    def __init__(self, index: int = 0, width: int = 1920, height: int = 1080):
        import cv2

        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        self._cap = cv2.VideoCapture(index, backend)
        if not self._cap.isOpened():
            raise RuntimeError(f"Could not open video device {index}. Is the capture card / virtual camera connected?")
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # keep latency low
        self._lock = threading.Lock()

    def grab_full(self) -> np.ndarray:
        with self._lock:
            ok, frame = self._cap.read()
        if not ok or frame is None:
            raise RuntimeError("Could not read a frame from the video device")
        return frame

    def grab(self, region: dict | None) -> np.ndarray:
        frame = self.grab_full()
        return crop(frame, region)

    def close(self) -> None:
        self._cap.release()


def crop(frame: np.ndarray, region: dict | None) -> np.ndarray:
    if region is None:
        return frame
    h, w = frame.shape[:2]
    x0 = max(0, min(w, int(region["left"])))
    y0 = max(0, min(h, int(region["top"])))
    x1 = max(x0, min(w, x0 + int(region["width"])))
    y1 = max(y0, min(h, y0 + int(region["height"])))
    return frame[y0:y1, x0:x1]


def open_source(spec: str):
    kind, _, arg = spec.partition(":")
    kind = kind.strip().lower()
    if kind == "screen":
        return ScreenSource(int(arg) if arg else 1)
    if kind == "device":
        return DeviceSource(int(arg) if arg else 0)
    raise ValueError(f"Unknown source '{spec}'. Use 'screen', 'screen:N' or 'device:N'.")


def _bgra_to_bgr(shot) -> np.ndarray:
    return np.ascontiguousarray(np.asarray(shot)[:, :, :3])
