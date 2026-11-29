import time

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from livesub.ocr import find_text_rows


def _font(size=34):
    try:
        return ImageFont.truetype("arialbd.ttf", size)
    except OSError:
        return ImageFont.load_default()


def render(lines, size=(960, 120), shadow=True, background=None) -> np.ndarray:
    if isinstance(lines, str):
        lines = [lines] if lines else []
    img = background.copy() if background is not None else Image.new("RGB", size, (18, 26, 43))
    draw = ImageDraw.Draw(img)
    font = _font()
    for i, line in enumerate(lines):
        w = draw.textlength(line, font=font)
        x, y = (img.width - w) / 2, 20 + i * 46
        if shadow:  # like most game subtitles
            draw.text((x + 2, y + 2), line, fill=(0, 0, 0), font=font)
        draw.text((x, y), line, fill=(255, 255, 255), font=font)
    return np.asarray(img)[:, :, ::-1].copy()  # RGB -> BGR


def noisy_background(size=(960, 140), seed=1) -> Image.Image:
    rng = np.random.default_rng(seed)
    base = np.linspace(30, 110, size[0], dtype=np.float32)[None, :, None].repeat(size[1], 0).repeat(3, 2)
    base += rng.normal(0, 12, base.shape)
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))


@pytest.fixture(scope="module")
def ocr():
    from livesub.ocr import OcrEngine

    return OcrEngine()


@pytest.mark.parametrize("line", [
    "Stay close. The bridge won't hold both of us.",
    "Keep your torch low. Something is moving down there.",
    "Listen. Do you hear the bells?",
])
def test_reads_shadowed_subtitle_exactly(ocr, line):
    assert ocr.read(render(line)) == line


def test_reads_two_line_subtitle_in_order(ocr):
    img = render(["We have to reach the old lighthouse", "before nightfall."], size=(960, 120))
    assert ocr.read(img) == "We have to reach the old lighthouse before nightfall."


def test_reads_on_noisy_background(ocr):
    img = render("I told you this map was a bad idea.", background=noisy_background())
    assert ocr.read(img) == "I told you this map was a bad idea."


def test_empty_frame_gives_no_text(ocr):
    assert ocr.read(render("")) == ""
    assert find_text_rows(render("")) == []


def test_fast_enough_for_live_use(ocr):
    img = render("Stay close. The bridge won't hold both of us.")
    ocr.read(img)
    started = time.monotonic()
    for _ in range(5):
        ocr.read(img)
    assert (time.monotonic() - started) / 5 < 0.3
