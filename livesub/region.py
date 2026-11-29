"""Full-screen picker: drag a box around the area where the game shows subtitles."""

from __future__ import annotations

import numpy as np


def enable_dpi_awareness() -> None:
    """On Windows, make Tk and screen capture agree on real pixel coordinates."""
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def select_region(frame: np.ndarray) -> dict | None:
    import tkinter as tk

    from PIL import Image, ImageTk

    root = tk.Tk()
    root.title("LiveSub - select subtitle area")
    root.attributes("-fullscreen", True)
    root.attributes("-topmost", True)
    root.configure(bg="black")
    root.update_idletasks()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()

    fh, fw = frame.shape[:2]
    scale = min(sw / fw, sh / fh)
    dw, dh = int(fw * scale), int(fh * scale)
    ox, oy = (sw - dw) // 2, (sh - dh) // 2
    image = ImageTk.PhotoImage(Image.fromarray(frame[:, :, ::-1]).resize((dw, dh)))

    canvas = tk.Canvas(root, width=sw, height=sh, bg="black", highlightthickness=0, cursor="crosshair")
    canvas.pack()
    canvas.create_image(ox, oy, image=image, anchor="nw")
    canvas.create_rectangle(0, 0, sw, 64, fill="#000000", stipple="gray50", outline="")
    canvas.create_text(
        sw // 2, 32, fill="white", font=("Segoe UI", 16, "bold"),
        text="Drag a box around where the subtitles appear   |   Enter = save   |   Esc = cancel",
    )

    state: dict = {"start": None, "rect": None, "box": None, "result": None}

    def on_press(e):
        state["start"] = (e.x, e.y)
        if state["rect"]:
            canvas.delete(state["rect"])
        state["rect"] = canvas.create_rectangle(e.x, e.y, e.x, e.y, outline="#22d3ee", width=3)

    def on_drag(e):
        if state["start"]:
            x0, y0 = state["start"]
            canvas.coords(state["rect"], x0, y0, e.x, e.y)

    def on_release(e):
        if state["start"]:
            x0, y0 = state["start"]
            state["box"] = (min(x0, e.x), min(y0, e.y), max(x0, e.x), max(y0, e.y))

    def confirm(_e=None):
        box = state["box"]
        if box is None:
            return
        x0, y0, x1, y1 = box
        left = max(0, int((x0 - ox) / scale))
        top = max(0, int((y0 - oy) / scale))
        right = min(fw, int((x1 - ox) / scale))
        bottom = min(fh, int((y1 - oy) / scale))
        if right - left >= 20 and bottom - top >= 10:
            state["result"] = {"left": left, "top": top, "width": right - left, "height": bottom - top}
            root.quit()

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    root.bind("<Return>", confirm)
    root.bind("<Escape>", lambda _e: root.quit())
    root.focus_force()
    root.mainloop()
    root.destroy()
    return state["result"]
