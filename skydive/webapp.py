"""Local web control panel for skydive.

    python -m skydive.webapp              # serve http://127.0.0.1:8765
    python -m skydive.webapp --port 9000 --open

Endpoints:
    GET  /                control panel UI (web/index.html)
    GET  /api/status      session status json
    GET  /api/command     current saved command text
    GET  /api/preview     fresh full-screen screenshot (image/png)
    POST /api/start       {"command": "..."}  reset + save + spawn guard/overlay
    POST /api/stop        {"reason": "..."}  request emergency stop
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import session, planner

WEB_DIR = Path(__file__).resolve().parent / "web"
DEFAULT_PORT = 8765
DETACHED = 0x08000000


def capture_devices():
    """DirectShow enumeration only. Never open a capture pin."""
    exe = shutil.which("ffmpeg.exe")
    if not exe:
        return {"error":"本机未找到 FFmpeg，显示浏览器列表"}
    try:
        result = subprocess.run([exe, "-nostdin", "-hide_banner", "-list_devices",
                                 "true", "-f", "dshow", "-i", "dummy"],
                                capture_output=True, creationflags=DETACHED, timeout=7)
    except (OSError, subprocess.TimeoutExpired):
        return {"error":"系统设备查询失败，请重试"}
    devices = {"video": [], "audio": []}
    for line in result.stderr.decode("utf8", "replace").splitlines():
        match = re.search(r'"(.+)" \((video|audio)\)', line)
        if match:
            devices[match[2]].append(match[1])
    return devices


def _grab_png() -> bytes:
    """Fresh screenshot as PNG bytes (reuses computer_use.capture)."""
    try:
        from computer_use import capture
    except ImportError:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from computer_use import capture
    buf = io.BytesIO()
    capture.grab().save(buf, format="PNG")
    return buf.getvalue()


_start_lock = threading.Lock()
_runner = None
_run_id = ""
_voice = None
_chat_lock = threading.Lock()
def connected(sid):
    return bool(sid and _voice and _voice.active and _voice.endpoint and
                _voice.sid == sid and not _voice.cancel.is_set())


def busy():
    return _runner is not None and _runner.poll() is None


def _chat_reply(text):
    """Natural-language reply for typed chat (not a computer-use task)."""
    instruction = (
        "你是运行在本机的 Windows 语音/电脑操作助手。现在是打字聊天，不是执行电脑任务。"
        "忽略附带的空白占位图片，不需要输出 JSON 或动作，不要调用工具。"
        "请用自然、简洁的中文直接回答用户，不超过 100 字：\n"
    )
    if _voice and _voice.active:
        if not _voice.endpoint:
            return "语音模型正在加载，请稍候再试。"
        from .minicpm import infer
        from PIL import Image
        port, token = _voice.endpoint
        blank = Image.new("RGB", (64, 64), (255, 255, 255))
        return infer(port, token, instruction + str(text)[:800], blank).strip()
    from .minicpm import chat_standalone
    return chat_standalone(text)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep stdout quiet
        pass

    def _send(self, code: int, body: bytes,
              ctype: str = "application/json; charset=utf-8",
              extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            if k.lower() != "cache-control":
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _payload(self) -> dict:
        length = int(self.headers.get("Content-Length", 0) or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return {}

    def _local(self):
        allowed = {f"{name}:{self.server.server_port}" for name in ("127.0.0.1","localhost")}
        return self.headers.get("Host") in allowed

    def do_GET(self):
        if not self._local():
            return self._json({"error":"invalid host"},403)
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._send(200, (WEB_DIR / "index.html").read_bytes(),
                       "text/html; charset=utf-8")
        elif path == "/favicon.ico":
            self._send(204,b"")
        elif path in ("/talk.js","/pcm.js"):
            self._send(200, (WEB_DIR / path[1:]).read_bytes(),"application/javascript; charset=utf-8")
        elif path == "/api/devices":
            self._json(capture_devices())
        elif path == "/api/talk":
            self._json({"url":_voice.url if _voice else None})
        elif path == "/api/status":
            self._json(dict(session.get_status(), plan=session.get_plan(), running=busy(), run_id=_run_id, voice=bool(_voice and _voice.active)))
        elif path == "/api/command":
            self._json({"command": session.get_command()})
        elif path == "/api/preview":
            try:
                self._send(200, _grab_png(), "image/png",
                           {"Cache-Control": "no-store"})
            except Exception as e:  # capture failure shouldn't kill the server
                self._json({"error": str(e)}, 500)
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if not self._local() or self.headers.get("Origin") not in (None, "http://" + self.headers.get("Host", "")):
            return self._json({"error": "不允许跨站控制"}, 403)
        if path == "/api/route_text":
            payload = self._payload()
            text = str(payload.get("text", "")).strip()
            if not text:
                return self._json({"error": "text required"}, 400)
            from .intent import classify
            intent = classify(text, None)
            if intent in ("act", "review"):
                return self._json({"intent": intent})
            if busy():
                return self._json({"intent": "chat", "reply": "当前正在执行桌面任务，请等任务结束后再聊天。"})
            with _chat_lock:
                try:
                    reply = _chat_reply(text)
                except Exception as exc:
                    return self._json({"intent": "chat", "reply": "本地模型暂时不可用：" + str(exc)[:120]})
            return self._json({"intent": "chat", "reply": reply or "（没有生成回复）"})
        if path == "/api/task-stop":
            sid = self.headers.get("X-Voice")
            turn = self.headers.get("X-Turn", "")
            if not turn.isdecimal() or len(turn) > 12:
                return self._json({"error": "无效语句编号"}, 400)
            turn = int(turn)
            with _start_lock:
                if not connected(sid) or turn <= _voice.turn:
                    return self._json({"intent": "expired"})
                _voice.turn = turn
            session.request_stop("只停止桌面操作")
            if _voice:
                _voice.dialog.clear()
            return self._json({"intent": "stop"})
        payload = self._payload()
        if path == "/api/start":
            with _start_lock:
                return self._start(payload)
        elif path == "/api/stop":
            if _voice:
                _voice.stop()
            session.request_stop(payload.get("reason") or "Web 控制台急停")
            self._json({"ok": True})
        else:
            self._json({"error": "not found"}, 404)


    def _start(self, payload, voice_result=None):
        global _runner, _run_id
        if _runner is not None and _runner.poll() is None:
            return self._json({"error": "任务尚未退出，请先急停并稍候"}, 409)
        if (voice_result is None and payload.get("voice_direct") and _voice and _voice.active
                and payload.get("sid") == _voice.sid):
            # Triggered by the full-duplex model's own structured reply; no ASR
            # transcript is involved.
            voice_result = {"text": payload.get("command", ""), "intent": "act", "raw": ""}
        env = os.environ.copy()
        if payload.get("sid") or (_voice and _voice.active):
            if not connected(payload.get("sid")):
                return self._json({"error":"当前对话未就绪或已结束"},409)
            if payload.get("brain","minicpm") != "minicpm" or not payload.get("auto"):
                return self._json({"error":"对话期间请使用 MiniCPM 模型接管"},409)
            port, token = _voice.endpoint
            env.update(SKYDIVE_LOCAL_SHARED=str(port),SKYDIVE_RPC_TOKEN=token)
            if voice_result:
                env["SKYDIVE_VOICE_ACTION"]="1"
                context=[x["task"] for x in _voice.dialog if time.monotonic()-x["time"]<180]
                if context and context[-1]==payload["command"][:180]:
                    context.pop()
                env["SKYDIVE_DIALOG_CONTEXT"]=json.dumps(context[-2:],ensure_ascii=False) if context else ""
        mode=payload.get("planner","local")
        if mode not in planner.MODES:
            return self._json({"error":"规划模式无效"},400)
        brain = payload.get("brain", "minicpm")
        if brain not in ("minicpm", "strata"):
            return self._json({"error": "未知模型"}, 400)
        dry = payload.get("dry_run", True) is not False
        if payload.get("auto") and brain == "minicpm":
            from .minicpm import check_install
            try:
                if "SKYDIVE_LOCAL_SHARED" not in env:
                    check_install()
            except FileNotFoundError as exc:
                return self._json({"error":str(exc)}, 400)
        command = (payload.get("command") or "").strip()
        if not command:
            self._json({"error": "command required"}, 400)
            return
        if not voice_result and payload.get("auto") and planner.route(command,mode)=="deepseek" and not os.getenv("DEEPSEEK_API_KEY"):
            return self._json({"error":"请设置 DEEPSEEK_API_KEY 或切回仅本地"},400)
        _run_id = uuid.uuid4().hex
        if voice_result:
            _voice.last_run = _run_id
        session.reset_session()
        session.save_command(command)
        pkg_root = Path(__file__).resolve().parent.parent
        subprocess.Popen([sys.executable, "-m", "skydive.cli", "guard"],
                         cwd=str(pkg_root), creationflags=DETACHED)
        if payload.get("frontend") != "desktop":
            subprocess.Popen([sys.executable, "-m", "skydive.cli", "overlay", command],
                             cwd=str(pkg_root), creationflags=DETACHED)
        auto = bool(payload.get("auto"))
        if auto:
            args = [sys.executable, "-m", "skydive.runner", "--planner", mode, "--brain", brain]
            if voice_result:
                args.extend(["--max-steps","20"])
            if dry:
                args.append("--dry-run")
            session.set_status("armed", "单步演练启动中…" if dry else "自动执行启动中…（双击Esc随时急停）")
            _runner = subprocess.Popen(args, cwd=str(pkg_root), creationflags=DETACHED, env=env)
        else:
            session.set_status("armed", "已就绪：智能体可接管 / 双击Esc急停")
        self._json({**(voice_result or {}), "ok": True, "run_id":_run_id, "command": command, "auto": auto, "brain":brain, "dry_run":dry})

def main():
    ap = argparse.ArgumentParser(prog="skydive.webapp", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int,
                    default=int(os.environ.get("SKYDIVE_PORT", DEFAULT_PORT)))
    ap.add_argument("--open", action="store_true", help="open browser after start")
    args = ap.parse_args()
    session.ensure_dirs()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    global _voice
    try:
        from .duplex import VoiceHub
        _voice = VoiceHub(srv.server_port, _start_lock, busy)
    except ImportError:
        print("实时对话需要 websockets 12", flush=True)
    url = f"http://127.0.0.1:{srv.server_port}/"
    print(f"skydive console: {url}", flush=True)
    if args.open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if _voice:
            _voice.close()
        srv.server_close()


if __name__ == "__main__":
    main()
