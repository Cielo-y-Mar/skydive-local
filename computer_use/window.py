"""Window management helpers (find / activate / list)."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

user32 = ctypes.windll.user32


def _enum_windows(callback) -> list[int]:
    """Collect all visible top-level window HWNDs."""
    hwnds: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _proc(hwnd, lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                hwnds.append(hwnd)
        return True

    user32.EnumWindows(_proc, 0)
    return hwnds


def list_windows() -> list[dict]:
    """Return visible windows with title and rect."""
    results = []
    for hwnd in _enum_windows(None):
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            continue
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        results.append({
            "hwnd": hwnd,
            "title": title,
            "rect": (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top),
        })
    return results


def find_window(title_substring: str) -> int | None:
    """Find first visible window whose title contains the substring."""
    for hwnd in _enum_windows(None):
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            continue
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        if title_substring.lower() in buf.value.lower():
            return hwnd
    return None


def activate(hwnd: int) -> bool:
    """Bring window to foreground."""
    SW_RESTORE = 9
    user32.ShowWindow(hwnd, SW_RESTORE)
    return bool(user32.SetForegroundWindow(hwnd))


def get_foreground() -> dict | None:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return {
        "hwnd": hwnd,
        "title": buf.value,
        "rect": (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top),
    }


def close_window(hwnd: int) -> bool:
    WM_CLOSE = 0x0010
    return bool(user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))