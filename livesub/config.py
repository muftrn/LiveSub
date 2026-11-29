"""Settings, stored as JSON so a region picked once is reused next time."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path


def default_config_path() -> Path:
    base = os.environ.get("LIVESUB_HOME")
    root = Path(base) if base else Path.home() / ".livesub"
    return root / "config.json"


@dataclass
class Config:
    # "screen", "screen:2" (monitor number) or "device:0" (capture card / OBS virtual camera)
    source: str = "screen:1"
    # Subtitle area inside the source frame: {"left", "top", "width", "height"} in pixels.
    region: dict | None = None
    src_lang: str = "en"
    tgt_lang: str = "tr"
    translator: str = "opus"  # opus | argos | deepl | none
    deepl_key: str = ""  # or set DEEPL_API_KEY; stored only in your local config file
    interval: float = 0.25  # seconds between captures
    min_confidence: float = 0.6  # drop OCR text below this score
    host: str = "0.0.0.0"
    port: int = 8765

    @classmethod
    def load(cls, path: Path) -> "Config":
        if not path.exists():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
