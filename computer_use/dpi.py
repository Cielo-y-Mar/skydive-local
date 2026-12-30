"""DPI awareness + coordinate scaling helpers.

Windows virtual-screen coordinates are in "device pixels" only when the process
is DPI-aware. Without awareness, coordinates are virtualized (scaled) and
SendInput clicks land on the wrong spot on high-DPI screens. We set
per-monitor DPI awareness so screenshot pixels == input coordinates 1:1.
"""

import ctypes

user32 = ctypes.windll.user32


def set_dpi_awareness() -> None:
    """Make this process per-monitor DPI aware (call once at startup)."""
    # PROCESS_PER_MONITOR_DPI_AWARE = 2
    try:
        hr = ctypes.windll.shcore.SetProcessDpiAwareness(2)
        if hr != 0:
            raise OSError(hr)
        return
    except (AttributeError, OSError):
        pass
    # Fallback for older Windows: SYSTEM_DPI_AWARE = 1
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def get_scale_factor() -> float:
    """Return current DPI scale factor (1.0 = 96 DPI)."""
    set_dpi_awareness()
    hdc = user32.GetDC(0)
    try:
        LOGPIXELSX = 88
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, LOGPIXELSX)
        return dpi / 96.0
    finally:
        user32.ReleaseDC(0, hdc)


def screen_size() -> tuple[int, int]:
    """Virtual screen size in physical pixels (after DPI awareness)."""
    set_dpi_awareness()
    return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)