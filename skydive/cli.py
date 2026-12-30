"""CLI entry points for the Skydive replica.

    python -m skydive.cli say "打开记事本"   # text command (no mic needed)
    python -m skydive.cli start "任务"       # reset session + open overlay + esc guard
    python -m skydive.cli stop "原因"        # request stop
    python -m skydive.cli status            # print session status
    python -m skydive.cli frame             # screenshot w/ change detection
    python -m skydive.cli paused            # user-input idle check
    python -m skydive.cli tick              # frame + paused + stop in one JSON
    python -m skydive.cli guard             # run esc-guard in foreground (background job)
    python -m skydive.cli overlay "任务"     # floating window only
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path




def cmd_say(args):
    from . import session
    session.reset_session()
    session.save_command(args.text)
    print(f"command saved: {args.text}")


def cmd_start(args):
    """Reset session, spawn esc-guard + overlay as detached processes."""
    from . import session
    session.reset_session()
    if args.command:
        session.save_command(args.command)
    pkg_root = Path(__file__).resolve().parent.parent
    # esc guard (background)
    subprocess.Popen([sys.executable, "-m", "skydive.cli", "guard"],
                     cwd=str(pkg_root), creationflags=0x08000000)  # DETACHED
    time.sleep(0.5)
    # overlay window
    task = args.command or args.task or "（等待指令）"
    subprocess.Popen([sys.executable, "-m", "skydive.cli", "overlay", task],
                     cwd=str(pkg_root), creationflags=0x08000000)
    session.set_status("armed", "已就绪：智能体可接管 / 双击Esc急停")
    print(f"session ready. task: {task}")


def cmd_stop(args):
    from . import session
    session.request_stop(args.reason)
    print("stop requested")


def cmd_status(_args):
    from . import session
    import json
    print(json.dumps(session.get_status(), ensure_ascii=False))


def cmd_frame(args):
    try:
        from computer_use import capture
    except ImportError:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from computer_use import capture
    from . import session
    img = capture.grab()
    changed, path = session.frame_changed(img)
    print(str(path) if changed else "NOCHANGE")


def cmd_paused(_args):
    from . import guard
    idle = guard.user_input_idle_ms()
    print("PAUSED" if idle < 1500 else "IDLE", f"{idle}ms")


def cmd_tick(_args):
    """One call per agent-loop step: frame change + pause + stop state as JSON."""
    try:
        from computer_use import capture
    except ImportError:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from computer_use import capture
    import json
    from . import session, guard
    stopped = session.stop_requested()
    img = capture.grab()
    changed, path = session.frame_changed(img)
    idle = guard.user_input_idle_ms()
    print(json.dumps({
        "stopped": stopped,
        "changed": changed,
        "frame": str(path),
        "paused": idle < 1500,
        "idle_ms": idle,
    }, ensure_ascii=False))


def cmd_guard(_args):
    from . import guard
    guard.run_esc_guard()


def cmd_overlay(args):
    from . import overlay
    overlay.main()


def main():
    parser = argparse.ArgumentParser(prog="skydive", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)


    p = sub.add_parser("say", help="submit a text command")
    p.add_argument("text")
    p.set_defaults(func=cmd_say)

    p = sub.add_parser("start", help="start session: guard + overlay")
    p.add_argument("task", nargs="?", default="")
    p.add_argument("--command", default="")
    p.set_defaults(func=cmd_start)

    p = sub.add_parser("stop", help="request stop")
    p.add_argument("reason", nargs="?", default="")
    p.set_defaults(func=cmd_stop)

    p = sub.add_parser("status", help="print session status json")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("frame", help="screenshot with change detection")
    p.set_defaults(func=cmd_frame)

    p = sub.add_parser("paused", help="check if user is actively inputting")
    p.set_defaults(func=cmd_paused)

    p = sub.add_parser("tick", help="one-step agent loop check (frame+paused+stop) as JSON")
    p.set_defaults(func=cmd_tick)

    p = sub.add_parser("guard", help="run double-Esc guard (foreground)")
    p.set_defaults(func=cmd_guard)

    p = sub.add_parser("overlay", help="show floating window")
    p.add_argument("task", nargs="?", default="")
    p.set_defaults(func=cmd_overlay)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()