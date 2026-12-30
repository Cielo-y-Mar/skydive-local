"""Mouse / keyboard input injection via Windows SendInput (ctypes, zero deps).

All coordinates are physical screen pixels (call dpi.set_dpi_awareness() first).
"""

from __future__ import annotations

import ctypes
import time

user32 = ctypes.windll.user32

# --- SendInput structures -------------------------------------------------
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_ABSOLUTE = 0x8000
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", ctypes.c_ulong), ("wParamL", ctypes.c_short),
                ("wParamH", ctypes.c_short)]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("union", _INPUT_UNION)]


def _send(inputs: list[INPUT]) -> None:
    sent = user32.SendInput(len(inputs), (INPUT * len(inputs))(*inputs), ctypes.sizeof(INPUT))
    if sent != len(inputs):
        raise OSError(f"SendInput failed: sent {sent}/{len(inputs)}")


def _mi(dx: int, dy: int, flags: int, data: int = 0) -> INPUT:
    return INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(
        mi=MOUSEINPUT(dx, dy, data, flags, 0, None)))


def _ki(vk: int, flags: int = 0, scan: int = 0) -> INPUT:
    return INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(
        ki=KEYBDINPUT(vk, scan, flags, 0, None)))


# --- helpers ---------------------------------------------------------------

def _to_absolute(x: int, y: int) -> tuple[int, int]:
    """Convert physical pixels to the 0..65535 absolute coordinate space."""
    w = user32.GetSystemMetrics(0)
    h = user32.GetSystemMetrics(1)
    return (int(x * 65535 / (w - 1)), int(y * 65535 / (h - 1)))


def move_to(x: int, y: int) -> None:
    ax, ay = _to_absolute(x, y)
    _send([_mi(ax, ay, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE)])


def _click(button_down: int, button_up: int, x: int | None, y: int | None) -> None:
    if x is not None and y is not None:
        move_to(x, y)
    time.sleep(0.05)
    _send([_mi(0, 0, button_down), _mi(0, 0, button_up)])


def click(x: int | None = None, y: int | None = None, button: str = "left",
          double: bool = False) -> None:
    down = {"left": MOUSEEVENTF_LEFTDOWN, "right": MOUSEEVENTF_RIGHTDOWN,
            "middle": MOUSEEVENTF_MIDDLEDOWN}[button]
    up = {"left": MOUSEEVENTF_LEFTUP, "right": MOUSEEVENTF_RIGHTUP,
          "middle": MOUSEEVENTF_MIDDLEUP}[button]
    _click(down, up, x, y)
    if double:
        time.sleep(0.08)
        _click(down, up, None, None)


def scroll(amount: int, x: int | None = None, y: int | None = None) -> None:
    """amount > 0 scrolls up, < 0 scrolls down (wheel deltas of 120 per notch)."""
    if x is not None and y is not None:
        move_to(x, y)
    _send([_mi(0, 0, MOUSEEVENTF_WHEEL, amount * 120)])


def drag(x1: int, y1: int, x2: int, y2: int, duration: float = 0.4) -> None:
    move_to(x1, y1)
    time.sleep(0.05)
    _send([_mi(0, 0, MOUSEEVENTF_LEFTDOWN)])
    steps = max(int(duration * 60), 5)
    for i in range(1, steps + 1):
        t = i / steps
        ax, ay = _to_absolute(int(x1 + (x2 - x1) * t), int(y1 + (y2 - y1) * t))
        _send([_mi(ax, ay, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE)])
        time.sleep(duration / steps)
    _send([_mi(0, 0, MOUSEEVENTF_LEFTUP)])


# --- keyboard ---------------------------------------------------------------

def press_key(vk: int) -> None:
    """Press and release a virtual key code (use VK_* constants or ord of char)."""
    _send([_ki(vk), _ki(vk, KEYEVENTF_KEYUP)])


def hotkey(*vks: int) -> None:
    """Press multiple keys together, e.g. hotkey(VK_CONTROL, 0x43) = Ctrl+C."""
    down = [_ki(vk) for vk in vks]
    up = [_ki(vk, KEYEVENTF_KEYUP) for vk in reversed(vks)]
    _send(down + up)


def type_text(text: str, interval: float = 0.02) -> None:
    """Type text via Unicode events (handles CJK and any layout)."""
    for ch in text:
        code = ord(ch)
        _send([_ki(0, KEYEVENTF_UNICODE, code),
               _ki(0, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, code)])
        time.sleep(interval)


def press_keys(*keys: str) -> None:
    """Press named keys: 'ctrl', 'alt', 'del', 'shift', 'enter', 'tab', 'win', ..."""
    names = {
        "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "shift": 0x10,
        "ctrl": 0x11, "alt": 0x12, "pause": 0x13, "capslock": 0x14,
        "esc": 0x1B, "space": 0x20, "pageup": 0x21, "pagedown": 0x22,
        "end": 0x23, "home": 0x24, "left": 0x25, "up": 0x26, "right": 0x27,
        "down": 0x28, "del": 0x2E, "win": 0x5B,
        "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74,
        "f6": 0x75, "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79,
        "f11": 0x7A, "f12": 0x7B,
    }
    names.update({"return":0x0D, "escape":0x1B, "delete":0x2E,
                  "windows":0x5B, "control":0x11, "insert":0x2D})
    vks = []
    for key in keys:
        k = key.lower()
        if k in names:
            vks.append(names[k])
        elif len(k) == 1 and k.isascii() and k.isalnum():
            vks.append(ord(k.upper()))
        else:
            raise ValueError(f"Unsupported key: {key!r}")
    if not vks:
        raise ValueError("Expected at least one key")
    hotkey(*vks) if len(vks) > 1 else press_key(vks[0])


# Common VK constants for direct use
VK_CONTROL = 0x11
VK_SHIFT = 0x10
VK_ALT = 0x12
VK_WIN = 0x5B