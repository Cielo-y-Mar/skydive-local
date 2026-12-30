"""Screen capture via mss (fast, multi-monitor aware)."""

from __future__ import annotations

import io
from pathlib import Path

import mss
from PIL import Image


def grab(region: tuple[int, int, int, int] | None = None) -> Image.Image:
    """Capture screen. region = (left, top, width, height); None = full virtual screen."""
    with mss.mss() as sct:
        if region is None:
            mon = sct.monitors[1]  # primary monitor
            box = {"left": mon["left"], "top": mon["top"],
                   "width": mon["width"], "height": mon["height"]}
        else:
            l, t, w, h = region
            box = {"left": l, "top": t, "width": w, "height": h}
        shot = sct.grab(box)
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")


def grab_window(hwnd: int) -> Image.Image | None:
    """Capture a specific window by HWND (including its title bar)."""
    import ctypes
    user32 = ctypes.windll.user32

    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    rect = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    w = rect.right - rect.left
    h = rect.bottom - rect.top
    if w <= 0 or h <= 0:
        return None
    return grab((rect.left, rect.top, w, h))


def save(img: Image.Image, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG")
    return path


def to_base64(img: Image.Image, max_width: int = 1568) -> str:
    """Downscale large screenshots and encode as base64 PNG for vision models."""
    import base64
    if img.width > max_width:
        ratio = max_width / img.width
        img = img.resize((max_width, int(img.height * ratio)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")