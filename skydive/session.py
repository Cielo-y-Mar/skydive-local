"""Session state: stop flag, status file, frame change detection."""

from __future__ import annotations

import json
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

SESSION_DIR = Path(__file__).resolve().parent.parent / "skydive_session"
STOP_FLAG = SESSION_DIR / "stop.flag"
STATUS_FILE = SESSION_DIR / "state.json"
COMMAND_FILE = SESSION_DIR / "command.txt"
LAST_FRAME = SESSION_DIR / "last_frame.png"
FRAMES_DIR = SESSION_DIR / "frames"

# how different two frames must be (mean abs diff 0-255) to count as "changed"
CHANGE_THRESHOLD = 3.0

# keep only the most recent N full frames on disk (timestamps keep them sorted)
MAX_KEPT_FRAMES = 20


def ensure_dirs() -> None:
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)


def reset_session() -> None:
    """Clear stop flag and start a fresh status for a new task."""
    ensure_dirs()
    if STOP_FLAG.exists():
        STOP_FLAG.unlink()
    save_plan([])
    set_status("armed", "等待智能体接管")
    if COMMAND_FILE.exists():
        COMMAND_FILE.unlink()


def request_stop(reason: str = "") -> None:
    ensure_dirs()
    STOP_FLAG.write_text(reason or "stopped", encoding="utf-8")
    set_status("stopped", f"已停止: {reason}" if reason else "已停止")


def stop_requested() -> bool:
    return STOP_FLAG.exists()


def clear_stop() -> None:
    if STOP_FLAG.exists():
        STOP_FLAG.unlink()


def set_status(status: str, detail: str = "") -> None:
    ensure_dirs()
    STATUS_FILE.write_text(
        json.dumps({"status": status, "detail": detail,
                    "ts": time.strftime("%H:%M:%S")}, ensure_ascii=False),
        encoding="utf-8")


def get_status() -> dict:
    if STATUS_FILE.exists():
        try:
            return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"status": "idle", "detail": "", "ts": ""}


def save_command(text: str) -> None:
    ensure_dirs()
    COMMAND_FILE.write_text(text, encoding="utf-8")


def get_command() -> str:
    return COMMAND_FILE.read_text(encoding="utf-8") if COMMAND_FILE.exists() else ""


def frame_changed(img: Image.Image) -> tuple[bool, Path]:
    """Compare current frame to last saved one. Save + return (changed, path).

    Downscaled grayscale mean-abs-diff; robust to compression noise.
    """
    ensure_dirs()
    small = img.convert("L").resize((160, 100))
    changed = True
    if LAST_FRAME.exists():
        try:
            prev = Image.open(LAST_FRAME).convert("L").resize((160, 100))
            diff = ImageStat.Stat(ImageChops.difference(small, prev)).mean[0]
            changed = diff > CHANGE_THRESHOLD
        except OSError:
            changed = True
    path = FRAMES_DIR / f"frame_{int(time.time() * 1000)}.png"
    img.save(path)
    small.save(LAST_FRAME)
    _prune_frames()
    return changed, path


def _prune_frames() -> None:
    """Delete oldest frames beyond MAX_KEPT_FRAMES (filenames are ts-sorted)."""
    frames = sorted(FRAMES_DIR.glob("frame_*.png"))
    for old in frames[:-MAX_KEPT_FRAMES]:
        old.unlink(missing_ok=True)
def save_plan(steps, current=0):
    ensure_dirs()
    (SESSION_DIR / "plan.json").write_text(json.dumps(
        dict(steps=steps, current=current), ensure_ascii=False), encoding="utf-8")


def get_plan():
    try:
        return json.loads((SESSION_DIR / "plan.json").read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"steps": [], "current": 0}
