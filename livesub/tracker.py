"""Decides when OCR output is a new, settled subtitle.

OCR runs several times a second and the raw text flickers: one frame misreads
a letter, typewriter-style subtitles grow word by word, fades leave half a line.
The tracker only emits a line once it has been read the same way a few times in
a row, and clears the screen once the subtitle area has been empty for a while.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

_NON_WORD = re.compile(r"[\W_]+", re.UNICODE)


def normalize(text: str) -> str:
    return _NON_WORD.sub(" ", text.lower()).strip()


def similar(a: str, b: str, threshold: float) -> bool:
    # Ignore spacing: OCR may read the same line with and without some spaces.
    na, nb = normalize(a).replace(" ", ""), normalize(b).replace(" ", "")
    if na == nb:
        return True
    if not na or not nb:
        return False
    return SequenceMatcher(None, na, nb).ratio() >= threshold


@dataclass
class Event:
    kind: str  # "show" | "clear"
    text: str = ""


class SubtitleTracker:
    def __init__(self, stable_reads: int = 2, same_threshold: float = 0.92, clear_after: int = 3):
        self.stable_reads = stable_reads
        self.same_threshold = same_threshold
        self.clear_after = clear_after
        self.shown: str | None = None
        self._candidate: str | None = None
        self._candidate_count = 0
        self._empty_count = 0

    def feed(self, text: str) -> Event | None:
        text = " ".join(text.split())
        if len(normalize(text)) < 2:  # nothing, or a lone stray glyph
            self._candidate, self._candidate_count = None, 0
            self._empty_count += 1
            if self.shown is not None and self._empty_count >= self.clear_after:
                self.shown = None
                return Event("clear")
            return None

        self._empty_count = 0
        if self.shown is not None and similar(text, self.shown, self.same_threshold):
            self._candidate, self._candidate_count = None, 0
            return None

        if self._candidate is not None and similar(text, self._candidate, self.same_threshold):
            self._candidate_count += 1
            self._candidate = text  # keep the latest reading
        else:
            self._candidate, self._candidate_count = text, 1

        if self._candidate_count >= self.stable_reads:
            self.shown = self._candidate
            self._candidate, self._candidate_count = None, 0
            return Event("show", self.shown)
        return None
