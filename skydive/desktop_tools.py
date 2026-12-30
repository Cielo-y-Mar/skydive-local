"""Local application tools for the computer-use agent.

Registered targets get deterministic launch + foreground verification. Any
other installed application can be opened through its Start-Menu shortcut;
that path is generic while still refusing paths/executables supplied by the
vision model.
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

from . import session
from .taskflow import TARGETS

_SHORTCUTS: dict[str, Path] | None = None
_SHORTCUTS_AT = 0.0
_BAD_SHORTCUT = re.compile(r"uninstall|卸载|readme|read me|help|帮助|说明|documentation|manual|release note|官网|网站|website|license|许可|repair|修复工具", re.I)


def launch(key):
    dest = TARGETS[key][1]
    if key == "browser":
        paths = [Path(os.getenv(base, "C:/Program Files")) / rel
                 for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
                 for rel in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")]
        exe = next((path for path in paths if path.is_file()), None)
        if not exe:
            raise FileNotFoundError("未找到 Edge 或 Chrome")
        os.startfile(str(exe))
    elif key == "bilibili":
        os.startfile(dest)
    else:
        os.startfile(str(Path(os.environ["SystemRoot"]) / "System32" / dest))


def probe(key):
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        result = subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-File",
                                 str(Path(__file__).with_name("verify_window.ps1")), key],
                                creationflags=subprocess.CREATE_NO_WINDOW,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=7)
        return result.returncode
    except subprocess.TimeoutExpired:
        return 7


def perform(key, log):
    for attempt in range(2):
        if session.stop_requested():
            raise InterruptedError()
        try:
            launch(key)
            log("已调用启动工具 " + key)
            return
        except OSError:
            if attempt:
                raise
            log("系统拒绝启动，稍后重试一次 " + key)
            time.sleep(.7)


def verify(key, log):
    label = TARGETS[key][0] + ("首页" if key == "bilibili" else "窗口")
    for wait in (.7, 1.5, 2.5):
        time.sleep(wait)
        if session.stop_requested():
            raise InterruptedError()
        code = probe(key)
        if session.stop_requested():
            raise InterruptedError()
        log(f"核验 {key} · 返回码 {code}")
        if code == 0:
            return "已确认" + label + "在前台显示"
        session.set_status("running", "等待" + label + "，重新核验，不重复打开")
    raise RuntimeError("已请求打开，但未核实" + label + "。请检查网络或前台窗口（核验码 " + str(code) + "）")


# --------------------------------------------------------------------------
# Generic Start-Menu application lookup (no shell, no model-supplied path)
# --------------------------------------------------------------------------

def _compact(text: str) -> str:
    return re.sub(r"[\W_]+", "", str(text)).lower()


def _start_menu_roots() -> list[Path]:
    roots = []
    for env, rel in (("APPDATA", "Microsoft/Windows/Start Menu/Programs"),
                     ("ProgramData", "Microsoft/Windows/Start Menu/Programs")):
        base = os.getenv(env)
        if base:
            roots.append(Path(base) / rel)
    return roots


def shortcuts(refresh: bool = False) -> dict[str, Path]:
    """Index visible Start-Menu shortcuts. Read-only and cached for 60 s."""
    global _SHORTCUTS, _SHORTCUTS_AT
    now = time.monotonic()
    if _SHORTCUTS is not None and not refresh and now - _SHORTCUTS_AT < 60:
        return _SHORTCUTS
    found: dict[str, Path] = {}
    for root in _start_menu_roots():
        try:
            if not root.is_dir():
                continue
            for path in root.rglob("*.lnk"):
                stem = path.stem.strip()
                if not stem or _BAD_SHORTCUT.search(stem):
                    continue
                key = _compact(stem)
                if key and key not in found:
                    found[key] = path
        except OSError:
            continue
    _SHORTCUTS, _SHORTCUTS_AT = found, now
    return found


def resolve_app(name: str):
    """Return ("known", key) or ("shortcut", Path). None if not installed."""
    compact = _compact(name)
    if not compact:
        return None
    for key, (label, _) in TARGETS.items():
        if compact in (_compact(key), _compact(label)) or _compact(label) == compact:
            return ("known", key)
    apps = shortcuts()
    if compact in apps:
        return ("shortcut", apps[compact])
    # Model may say "微信电脑版" while shortcut is "微信"; prefer containment.
    candidates = []
    for key, path in apps.items():
        if compact in key or key in compact:
            candidates.append((abs(len(key) - len(compact)), len(str(path)), path))
    if candidates:
        candidates.sort(key=lambda item: (item[0], item[1]))
        return ("shortcut", candidates[0][2])
    return None


def _window_titles() -> set[str]:
    try:
        from computer_use import window
        return {str(w.get("title", "")).strip() for w in window.list_windows()}
    except Exception:
        return set()


def _foreground_title() -> str:
    try:
        from computer_use import window
        fg = window.get_foreground() or {}
        return str(fg.get("title", ""))
    except Exception:
        return ""


def launch_any(name: str, log) -> str:
    """Launch a registered target or installed Start-Menu app.

    Returns a short verification sentence. Permission (that the target is
    allowed by the current task) is enforced by the caller (runner).
    """
    if session.stop_requested():
        raise InterruptedError()
    resolved = resolve_app(name)
    if resolved is None:
        raise FileNotFoundError(f"未找到已安装应用「{name}」")
    kind, value = resolved
    if kind == "known":
        perform(value, log)
        try:
            detail = verify(value, log)
            return "已调用启动工具：" + TARGETS[value][0] + "；" + detail
        except InterruptedError:
            raise
        except Exception as exc:
            log("启动后暂未确认窗口：" + str(exc)[:100])
            return "已调用启动工具：" + TARGETS[value][0] + "；暂未确认窗口，请观察屏幕"
    before = _window_titles()
    for attempt in range(2):
        try:
            os.startfile(str(value))
            log("已通过开始菜单启动：" + name)
            break
        except OSError:
            if attempt:
                raise
            log("系统拒绝启动，稍后重试一次 " + name)
            time.sleep(.6)
    # Best-effort confirmation: a new visible window or matching foreground title.
    query = _compact(name)
    deadline = time.monotonic() + 4.0
    while time.monotonic() < deadline:
        if session.stop_requested():
            raise InterruptedError()
        time.sleep(.35)
        fg = _foreground_title()
        if query and query in _compact(fg):
            log("已确认应用在前台：" + fg[:60])
            return "已打开" + name + "，前台窗口：" + fg[:60]
        new = [t for t in (_window_titles() - before) if t and _compact(t)]
        if new:
            log("检测到新窗口：" + new[0][:60])
            return "已调用启动工具：" + name + "，检测到新窗口：" + new[0][:60]
    return "已调用启动工具：" + name + "（窗口可能仍在加载）"
