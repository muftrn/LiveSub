"""Text recognition tuned for subtitle bands.

Subtitles are high-contrast lines of text, so finding the rows with plain image
processing takes about a millisecond, and each row is then read in one piece by
the RapidOCR recognizer (PaddleOCR models on ONNX Runtime). Reading a whole row
at once is also more accurate: the neural detector tends to split long lines
into overlapping boxes, which doubles letters at the seams ("The b bridge").

If the fast path finds nothing readable (busy background, unusual font), the
neural text detector is used instead.
"""

from __future__ import annotations

import cv2
import numpy as np

Box = tuple[int, int, int, int]  # x0, y0, x1, y1


class OcrEngine:
    def __init__(self, min_confidence: float = 0.6, language: str = "en"):
        from rapidocr_onnxruntime import RapidOCR

        self._engine = RapidOCR(det_limit_side_len=480)
        self.min_confidence = min_confidence
        self.language = language

    def read_lines(self, image: np.ndarray) -> list[str]:
        if image.size == 0:
            return []
        rows = find_text_rows(image)
        if not rows:
            return []
        lines = self._read_rows(image, rows)
        if lines:
            return lines
        return self._read_rows(image, self._detect_rows(image))

    def read(self, image: np.ndarray) -> str:
        """All subtitle rows joined into one sentence-friendly string."""
        from .textfix import fix_text

        return fix_text(" ".join(self.read_lines(image)), self.language)

    def _read_rows(self, image: np.ndarray, rows: list[list[Box]]) -> list[str]:
        lines = []
        for segments in rows:
            parts = []
            for x0, y0, x1, y1 in segments:
                text, score = self._recognize(image[y0:y1, x0:x1])
                if text and score >= self.min_confidence:
                    parts.append(text)
            if parts:
                lines.append(" ".join(parts))
        return lines

    def _recognize(self, crop: np.ndarray) -> tuple[str, float]:
        if crop.size == 0 or crop.shape[0] < 6 or crop.shape[1] < 6:
            return "", 0.0
        result, _ = self._engine(crop, use_det=False, use_cls=False, use_rec=True)
        if not result:
            return "", 0.0
        text, score = result[0][0], float(result[0][1])
        return " ".join(str(text).split()), score

    def _detect_rows(self, image: np.ndarray) -> list[list[Box]]:
        """Slow path: neural detector, boxes merged per row so each row is read once."""
        boxes, _ = self._engine(image, use_det=True, use_cls=False, use_rec=False)
        if not boxes:
            return []
        h, w = image.shape[:2]
        rects = []
        for box in boxes:
            pts = np.asarray(box)
            rects.append((float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max())))
        rows: list[list[float]] = []
        for x0, y0, x1, y1 in sorted(rects, key=lambda r: (r[1] + r[3]) / 2):
            cy, bh = (y0 + y1) / 2, y1 - y0
            if rows and abs(cy - (rows[-1][1] + rows[-1][3]) / 2) < max(bh, rows[-1][3] - rows[-1][1]) * 0.5:
                r = rows[-1]
                r[0], r[1], r[2], r[3] = min(r[0], x0), min(r[1], y0), max(r[2], x1), max(r[3], y1)
            else:
                rows.append([x0, y0, x1, y1])
        out = []
        for x0, y0, x1, y1 in rows:
            pad = int((y1 - y0) * 0.15) + 2
            out.append([(max(0, int(x0) - pad), max(0, int(y0) - pad), min(w, int(x1) + pad), min(h, int(y1) + pad))])
        return out


def find_text_rows(image: np.ndarray, min_height: int = 8) -> list[list[Box]]:
    """Find horizontal bands of high-contrast detail (text rows) and their horizontal extent.

    Returns one list of segments per row; segments are pieces of the same row separated
    by wide gaps (e.g. a speaker name placed apart from the line).
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    h, w = gray.shape
    grad = cv2.morphologyEx(gray, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    if int(grad.max()) < 60:  # flat frame: no text
        return []
    otsu, _ = cv2.threshold(grad, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    mask = grad > max(60.0, otsu)

    profile = mask.sum(axis=1)
    on = profile > max(3, int(0.01 * w))
    bands = _runs(on, max_gap=2, min_len=min_height)

    rows = []
    for y0, y1 in bands:
        band_h = y1 - y0
        cols = mask[y0:y1].any(axis=0)
        segments = _runs(cols, max_gap=max(8, int(band_h * 1.5)), min_len=max(4, band_h // 2))
        if not segments:
            continue
        pad = max(3, band_h // 4)
        rows.append([
            (max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad))
            for x0, x1 in segments
        ])
    return rows


def _runs(flags: np.ndarray, max_gap: int, min_len: int) -> list[tuple[int, int]]:
    """Contiguous True runs as (start, end), joining runs separated by <= max_gap Falses."""
    idx = np.flatnonzero(flags)
    if idx.size == 0:
        return []
    runs = []
    start = prev = int(idx[0])
    for i in idx[1:]:
        i = int(i)
        if i - prev > max_gap + 1:
            runs.append((start, prev + 1))
            start = i
        prev = i
    runs.append((start, prev + 1))
    return [(a, b) for a, b in runs if b - a >= min_len]
