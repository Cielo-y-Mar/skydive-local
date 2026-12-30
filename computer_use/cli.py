"""CLI for the computer-use toolkit.

Usage examples:
    python -m computer_use.cli screenshot [-o out.png] [--region L T W H]
    python -m computer_use.cli windows
    python -m computer_use.cli click X Y [--button left|right|middle] [--double]
    python -m computer_use.cli type "hello world"
    python -m computer_use.cli key enter
    python -m computer_use.cli hotkey ctrl s
    python -m computer_use.cli scroll AMOUNT [X Y]
    python -m computer_use.cli activate "window title"
    python -m computer_use.cli demo            # safe smoke test: notepad round-trip
"""

from __future__ import annotations

import argparse
import sys
import time


def cmd_screenshot(args):
    from . import capture, dpi
    dpi.set_dpi_awareness()
    region = None
    if args.region:
        l, t, w, h = args.region
        region = (l, t, w, h)
    img = capture.grab(region)
    out = args.output or f"screenshot_{int(time.time())}.png"
    path = capture.save(img, out)
    print(f"saved {path} ({img.width}x{img.height})")


def cmd_windows(_args):
    from . import window
    for w in window.list_windows():
        l, t, wd, h = w["rect"]
        print(f"hwnd={w['hwnd']:<10} rect=({l},{t},{wd}x{h})  {w['title']}")


def cmd_click(args):
    from . import dpi, input as inp
    dpi.set_dpi_awareness()
    inp.click(args.x, args.y, button=args.button, double=args.double)
    print(f"clicked ({args.x},{args.y}) button={args.button} double={args.double}")


def cmd_type(args):
    from . import input as inp
    inp.type_text(args.text)
    print(f"typed {len(args.text)} chars")


def cmd_key(args):
    from . import input as inp
    inp.press_keys(*args.keys)
    print(f"pressed: {'+'.join(args.keys)}")


def cmd_hotkey(args):
    from . import input as inp
    inp.press_keys(*args.keys)
    print(f"hotkey: {'+'.join(args.keys)}")


def cmd_scroll(args):
    from . import dpi, input as inp
    dpi.set_dpi_awareness()
    x = args.x if len(args.coords) > 0 else None
    y = args.y if len(args.coords) > 1 else None
    inp.scroll(args.amount, x, y)
    print(f"scrolled {args.amount} notches")


def cmd_activate(args):
    from . import window
    hwnd = window.find_window(args.title)
    if hwnd is None:
        print(f"window not found: {args.title}", file=sys.stderr)
        sys.exit(1)
    window.activate(hwnd)
    print(f"activated hwnd={hwnd}")


def cmd_demo(_args):
    """Safe smoke test: open Notepad, type text, screenshot, close without saving."""
    import subprocess
    from . import capture, dpi, input as inp, window

    dpi.set_dpi_awareness()
    print("[demo] launching notepad...")
    proc = subprocess.Popen(["notepad.exe"])
    time.sleep(2.0)

    hwnd = None
    for pattern in ("Notepad", "记事本", "Untitled", "无标题"):
        hwnd = window.find_window(pattern)
        if hwnd:
            break
    if hwnd is None:
        # Fall back to the most recently foregrounded window (notepad just opened)
        time.sleep(1.0)
        fg = window.get_foreground()
        if fg and ("notepad" in fg["title"].lower() or "记事本" in fg["title"]):
            hwnd = fg["hwnd"]
    if hwnd is None:
        print(f"[demo] notepad window not found (foreground={window.get_foreground()})", file=sys.stderr)
        proc.kill()
        sys.exit(1)

    window.activate(hwnd)
    time.sleep(0.5)

    marker = f"computer-use demo {time.strftime('%H:%M:%S')}"
    print(f"[demo] typing: {marker}")
    inp.type_text(marker)
    time.sleep(0.5)

    # Screenshot the notepad window as proof
    img = capture.grab_window(hwnd)
    path = capture.save(img, "screenshots/demo_notepad.png")
    print(f"[demo] screenshot saved: {path}")

    # Close without saving
    window.close_window(hwnd)
    time.sleep(1.0)
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        proc.kill()
    print("[demo] done — notepad closed (no save dialog expected)")


def main():
    parser = argparse.ArgumentParser(prog="computer_use", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("screenshot", help="capture screen")
    p.add_argument("-o", "--output")
    p.add_argument("--region", nargs=4, type=int, metavar=("L", "T", "W", "H"))
    p.set_defaults(func=cmd_screenshot)

    p = sub.add_parser("windows", help="list visible windows")
    p.set_defaults(func=cmd_windows)

    p = sub.add_parser("click", help="click at coordinates")
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)
    p.add_argument("--button", choices=["left", "right", "middle"], default="left")
    p.add_argument("--double", action="store_true")
    p.set_defaults(func=cmd_click)

    p = sub.add_parser("type", help="type text (unicode, CJK ok)")
    p.add_argument("text")
    p.set_defaults(func=cmd_type)

    p = sub.add_parser("key", help="press key(s): enter, tab, ctrl+alt+del ...")
    p.add_argument("keys", nargs="+")
    p.set_defaults(func=cmd_key)

    p = sub.add_parser("hotkey", help="alias of key for combos")
    p.add_argument("keys", nargs="+")
    p.set_defaults(func=cmd_hotkey)

    p = sub.add_parser("scroll", help="scroll wheel")
    p.add_argument("amount", type=int, help="notches; positive=up")
    p.add_argument("coords", nargs="*", type=int)
    p.add_argument("-x", dest="x", type=int)
    p.add_argument("-y", dest="y", type=int)
    p.set_defaults(func=cmd_scroll)

    p = sub.add_parser("activate", help="focus window by title substring")
    p.add_argument("title")
    p.set_defaults(func=cmd_activate)

    p = sub.add_parser("demo", help="safe smoke test with notepad")
    p.set_defaults(func=cmd_demo)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()