"""A fake 'game' window with cycling subtitles, so anyone can try LiveSub in seconds."""

from __future__ import annotations

from typing import Callable

LINES = [
    "We have to reach the old lighthouse before nightfall.",
    "Stay close. The bridge won't hold both of us.",
    "I told you this map was a bad idea.",
    "Keep your torch low. Something is moving down there.",
    "If we make it back, the first round is on me.",
    "Listen. Do you hear the bells?",
]

WIDTH, HEIGHT = 960, 540
SUB_BAND = 120  # height of the subtitle band at the bottom


class SyntheticSource:
    """Renders the demo subtitles in memory - no screen capture. Used by `demo --headless` and tests."""

    def __init__(self, show_s: float = 3.5, gap_s: float = 0.9):
        import time

        from PIL import ImageFont

        self._time = time
        self._t0 = time.monotonic()
        self.show_s, self.gap_s = show_s, gap_s
        try:
            self._font = ImageFont.truetype("arialbd.ttf", 30)
        except OSError:
            self._font = ImageFont.load_default()

    def current_line(self) -> str:
        t = self._time.monotonic() - self._t0
        cycle = self.show_s + self.gap_s
        index, phase = divmod(t, cycle)
        return LINES[int(index) % len(LINES)] if phase < self.show_s else ""

    def grab_full(self):
        import numpy as np
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (WIDTH, SUB_BAND), (18, 26, 43))
        line = self.current_line()
        if line:
            draw = ImageDraw.Draw(img)
            w = draw.textlength(line, font=self._font)
            x, y = (WIDTH - w) / 2, SUB_BAND / 2 - 18
            draw.text((x + 2, y + 2), line, fill=(0, 0, 0), font=self._font)
            draw.text((x, y), line, fill=(255, 255, 255), font=self._font)
        return np.asarray(img)[:, :, ::-1].copy()

    def grab(self, region):
        return self.grab_full()

    def close(self) -> None:
        pass


def run_demo_window(on_ready: Callable[[dict], None], on_close: Callable[[], None], show_ms: int = 3500, gap_ms: int = 900) -> None:
    import tkinter as tk

    root = tk.Tk()
    root.title("LiveSub demo - pretend this is a game")
    root.geometry(f"{WIDTH}x{HEIGHT}+60+60")
    root.resizable(False, False)
    root.attributes("-topmost", True)

    c = tk.Canvas(root, width=WIDTH, height=HEIGHT, highlightthickness=0, bg="#0b1220")
    c.pack()
    # A simple night scene.
    for i, color in enumerate(["#0b1220", "#0f1a2e", "#14233d", "#1b2e4d"]):
        c.create_rectangle(0, i * 90, WIDTH, (i + 1) * 90, fill=color, outline="")
    c.create_oval(720, 60, 800, 140, fill="#e8e4c9", outline="")
    c.create_polygon(0, 380, 180, 250, 330, 360, 520, 220, 700, 350, 860, 270, 960, 330, 960, 420, 0, 420, fill="#22314d", outline="")
    c.create_rectangle(0, 420, WIDTH, HEIGHT, fill="#121a2b", outline="")
    c.create_rectangle(140, 300, 160, 420, fill="#d9d4bf", outline="")
    c.create_polygon(130, 300, 170, 300, 150, 275, fill="#c2412d", outline="")
    c.create_text(20, 20, anchor="nw", fill="#64748b", font=("Segoe UI", 11), text="LiveSub demo window - subtitles below are read by OCR")

    font = ("Segoe UI", 24, "bold")
    cx, cy = WIDTH // 2, HEIGHT - SUB_BAND // 2
    shadow = c.create_text(cx + 2, cy + 2, fill="#000000", font=font, width=WIDTH - 80, justify="center")
    text = c.create_text(cx, cy, fill="#ffffff", font=font, width=WIDTH - 80, justify="center")

    state = {"i": 0}

    def show_next():
        line = LINES[state["i"] % len(LINES)]
        state["i"] += 1
        c.itemconfigure(shadow, text=line)
        c.itemconfigure(text, text=line)
        root.after(show_ms, hide)

    def hide():
        c.itemconfigure(shadow, text="")
        c.itemconfigure(text, text="")
        root.after(gap_ms, show_next)

    def close():
        on_close()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", close)
    root.update()
    on_ready({
        "left": c.winfo_rootx(),
        "top": c.winfo_rooty() + HEIGHT - SUB_BAND,
        "width": WIDTH,
        "height": SUB_BAND,
    })
    root.after(500, show_next)
    root.mainloop()
