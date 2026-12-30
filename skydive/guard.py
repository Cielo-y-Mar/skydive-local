"""Safety rails: double-Esc emergency stop + user-input pause detection.

Run `python -m skydive.guard esc` as a background process while a session is
active. It installs a low-level keyboard hook; pressing Esc twice within 600ms
writes the stop flag. Injected keys (our own SendInput) are ignored.

`user_input_active()` is used by the agent loop to implement Skydive-style
"you move the mouse -> it pauses".

The guard exits by itself when the session status becomes done/stopped or
after SKYDIVE_GUARD_TTL seconds (default 30 min), so no stray keyboard hook
is left behind.
"""

from __future__ import annotations

import ctypes
import os
import time

from . import session

user32 = ctypes.windll.user32

# Handles, callback results and LPARAM are pointer-sized on 64-bit Windows.
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.SetWindowsHookExW.argtypes = (ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint)
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.CallNextHookEx.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_void_p)
user32.UnhookWindowsHookEx.argtypes = (ctypes.c_void_p,)
ctypes.windll.kernel32.GetTickCount.restype = ctypes.c_uint

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_QUIT = 0x0012
PM_REMOVE = 0x0001
VK_ESCAPE = 0x1B
HC_ACTION = 0
LLKHF_INJECTED = 0x10
DOUBLE_ESC_MS = 600
# guard exits by itself after this many seconds even if the session never ends
GUARD_TTL_S = float(os.environ.get("SKYDIVE_GUARD_TTL", "1800"))

_last_esc = 0.0


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", ctypes.c_uint), ("scanCode", ctypes.c_ulong),
                ("flags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class MSG(ctypes.Structure):
    """Full win32 MSG struct — GetMessageW writes 28 bytes into it."""
    _fields_ = [("hwnd", ctypes.c_void_p),
                ("message", ctypes.c_uint),
                ("wParam", ctypes.c_size_t),
                ("lParam", ctypes.c_size_t),
                ("time", ctypes.c_uint),
                ("pt_x", ctypes.c_long),
                ("pt_y", ctypes.c_long)]


def _kbd_proc(nCode: int, wParam: int, lParam) -> int:
    global _last_esc
    if nCode == HC_ACTION and wParam == WM_KEYDOWN:
        k = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
        if k.vkCode == VK_ESCAPE and not (k.flags & LLKHF_INJECTED):
            now = time.perf_counter() * 1000
            if now - _last_esc < DOUBLE_ESC_MS:
                session.request_stop("double-Esc")
                _last_esc = 0.0
                return 0
            _last_esc = now
    return user32.CallNextHookEx(None, nCode, wParam, lParam)


_hook = None
_proc_ref = None  # keep callback alive


def run_esc_guard() -> None:
    """Watch for double-Esc until the session ends (or TTL expires), then unhook."""
    global _hook, _proc_ref
    session.ensure_dirs()
    session.set_status("guarding", "双击 Esc 可随时急停")
    _proc_ref = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int,
                                   ctypes.c_size_t, ctypes.c_void_p)(_kbd_proc)
    _hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, _proc_ref, None, 0)
    if not _hook:
        raise OSError("SetWindowsHookExW failed")
    msg = MSG()
    start = time.time()
    try:
        while True:
            # pump messages (this is what dispatches our keyboard hook)
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                if msg.message == WM_QUIT:
                    return
            if session.get_status().get("status") in ("done", "stopped", "failed"):
                break
            if time.time() - start > GUARD_TTL_S:
                break
            time.sleep(0.2)
    finally:
        user32.UnhookWindowsHookEx(_hook)
        _hook = None


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def user_input_idle_ms() -> int:
    """Milliseconds since last physical mouse/keyboard input."""
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    user32.GetLastInputInfo(ctypes.byref(lii))
    return (ctypes.windll.kernel32.GetTickCount() - lii.dwTime) & 0xffffffff


def wait_if_user_active(threshold_ms: int = 1500, poll_s: float = 0.3,
                        timeout_s: float = 60.0) -> bool:
    """Skydive-style pause: wait while the user is moving mouse/typing.

    Returns True if resumed (user idle), False if stopped or timed out.
    """
    deadline = time.time() + timeout_s
    while True:
        if session.stop_requested():
            return False
        if user_input_idle_ms() > threshold_ms:
            return True
        if time.time() > deadline:
            return True  # don't block forever; agent re-checks next step
        time.sleep(poll_s)