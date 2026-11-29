"""Clean up common OCR mistakes in subtitle text before it is translated.

The recognizer sometimes drops spaces on serif or widely spaced game fonts
("Oh,T'mscaredofyou,Hopkins."), which machine translation then gets wrong.
"""

from __future__ import annotations

import re

_PUNCT_THEN_LETTER = re.compile(r"([,!?;:]|(?<!\.)\.(?!\.))(?=[A-Za-z])")
_LETTER_RUN = re.compile(r"[A-Za-z]+")
_T_FOR_I = re.compile(r"\bT'(m|ll|ve|d)\b")

_wordcost: dict | None = None


def _wordninja():
    global _wordcost
    try:
        import wordninja
    except ImportError:
        return None
    if _wordcost is None:
        _wordcost = getattr(wordninja.DEFAULT_LANGUAGE_MODEL, "_wordcost", {})
    return wordninja


def fix_english(text: str) -> str:
    text = _PUNCT_THEN_LETTER.sub(r"\1 ", text)
    ninja = _wordninja()
    if ninja is not None:
        def split_run(m: re.Match) -> str:
            run = m.group(0)
            if len(run) < 6 or run.lower() in _wordcost:
                return run
            parts = ninja.split(run)
            return " ".join(parts) if len(parts) > 1 else run

        text = _LETTER_RUN.sub(split_run, text)
    text = _T_FOR_I.sub(r"I'\1", text)
    return " ".join(text.split())


def fix_text(text: str, language: str) -> str:
    if language == "en":
        return fix_english(text)
    return text
