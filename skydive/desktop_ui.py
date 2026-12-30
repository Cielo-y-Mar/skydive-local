"""Desktop floating front-end for the local full-duplex computer-use agent.

Web console remains available. This module adds a lightweight always-on-top
desktop bar:

    [ drag ][ text input.............................. ][ 语音 ][ 发送 ]

and a separate non-intrusive output panel in a corner. Voice uses the same
WebSocket/full-duplex session as the web console; typed tasks go to the same
runner HTTP API. No Whisper is involved.
"""
from __future__ import annotations

import base64
import json
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import tkinter as tk

PORT = int(os.environ.get("SKYDIVE_PORT", "8765"))
BASE = f"http://127.0.0.1:{PORT}"
BG = "#1e1e2e"
PANEL = "#27273a"
FG = "#cdd6f4"
DIM = "#a6adc8"
GREEN = "#3dae5e"
RED = "#d94a4a"
AMBER = "#e8a33d"
BLUE = "#4a90d9"
FONT = ("Microsoft YaHei", 10)
FONT_BOLD = ("Microsoft YaHei", 10, "bold")


def _get_json(path, timeout=2.0):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(BASE + path, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _post_json(path, payload, timeout=20.0):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _speak_async(text):
    """Best-effort Windows SAPI speech for short task-completion notices."""
    if os.environ.get("SKYDIVE_UI_TTS", "1").lower() in ("0", "false", "off", "no"):
        return

    def run():
        try:
            import pyttsx3
            engine = pyttsx3.init()
            try:
                for voice in engine.getProperty("voices"):
                    blob = (voice.id + " " + voice.name).lower()
                    if "zh" in blob or "huihui" in blob or "chinese" in blob:
                        engine.setProperty("voice", voice.id)
                        break
            except Exception:
                pass
            engine.setProperty("rate", 185)
            engine.say(text)
            engine.runAndWait()
        except Exception:
            pass

    threading.Thread(target=run, daemon=True).start()


class DesktopUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Skydive Desktop")
        self.root.configure(bg=BG)
        # keep the console window hidden; only the two floating panels show.
        self.root.withdraw()
        self.sw = self.root.winfo_screenwidth()
        self.sh = self.root.winfo_screenheight()

        self.sid = None
        self.sent_turn = 0
        self.voice_stop = threading.Event()
        self.voice_thread = None
        self.ws = None
        self.audio_q = queue.Queue(maxsize=80)
        self.audio_thread = None
        self.run_id = None
        self.last_state = None
        self.reply_open = False
        self.drag_offset = None
        self.output_lines = 0

        self._build_output_panel()
        self._build_bar()
        self._bind_shortcuts()
        self._set_state("待命 · 点击「语音」开始说话，或输入文字后点「发送」", DIM)
        self.root.after(600, self._poll_status)

    # ---------------- layout ----------------
    def _build_bar(self):
        w, h = 980, 56
        x = max(0, (self.sw - w) // 2)
        y = 14
        self.bar = tk.Toplevel(self.root)
        self.bar.title("Skydive 输入")
        self.bar.overrideredirect(True)
        self.bar.attributes("-topmost", True)
        self.bar.geometry(f"{w}x{h}+{x}+{y}")
        self.bar.configure(bg=BG, highlightthickness=1, highlightbackground="#383850")

        drag = tk.Label(self.bar, text="⋮⋮", bg=BG, fg=DIM, font=("Segoe UI", 12), width=3, cursor="fleur")
        drag.pack(side="left", fill="y")
        drag.bind("<Button-1>", self._bar_press)
        drag.bind("<B1-Motion>", self._bar_drag)

        self.entry_var = tk.StringVar()
        self.entry = tk.Entry(
            self.bar, textvariable=self.entry_var, font=("Microsoft YaHei", 12),
            bg="#181828", fg=FG, insertbackground=FG,
            relief="flat", highlightthickness=1, highlightbackground="#383850",
            highlightcolor=BLUE,
        )
        self.entry.pack(side="left", fill="both", expand=True, padx=(2, 8), pady=9)
        self.entry.bind("<Return>", lambda _e: self.send_typed())

        self.voice_btn = tk.Button(
            self.bar, text="● 语音", command=self.toggle_voice,
            bg="#33334a", fg="#9ccfff", activebackground="#444466", activeforeground="white",
            font=FONT_BOLD, relief="flat", cursor="hand2", width=9, height=2,
        )
        self.voice_btn.pack(side="left", padx=(0, 6), pady=7)

        self.send_btn = tk.Button(
            self.bar, text="发送", command=self.send_typed,
            bg=GREEN, fg="white", activebackground="#2f8f4b", activeforeground="white",
            font=FONT_BOLD, relief="flat", cursor="hand2", width=7, height=2,
        )
        self.send_btn.pack(side="left", padx=(0, 8), pady=7)

        self.exit_btn = tk.Button(
            self.bar, text="退出", command=self.quit,
            bg="#5a2d33", fg="#ffd6d6", activebackground="#7a3941", activeforeground="white",
            font=FONT_BOLD, relief="flat", cursor="hand2", width=6, height=2,
        )
        self.exit_btn.pack(side="left", padx=(0, 8), pady=7)

        # right click anywhere on the bar -> quit
        menu = tk.Menu(self.bar, tearoff=0)
        menu.add_command(label="退出桌面前端", command=self.quit)
        self._menu = menu
        for widget in (self.bar, drag, self.entry, self.voice_btn, self.send_btn, self.exit_btn):
            widget.bind("<Button-3>", lambda e: self._menu.tk_popup(e.x_root, e.y_root), add="+")

    def _build_output_panel(self):
        w, h = 390, 230
        x = max(0, self.sw - w - 18)
        y = max(80, self.sh - h - 64)
        self.out = tk.Toplevel(self.root)
        self.out.title("Skydive 输出")
        self.out.overrideredirect(True)
        self.out.attributes("-topmost", True)
        self.out.attributes("-alpha", 0.94)
        self.out.geometry(f"{w}x{h}+{x}+{y}")
        self.out.configure(bg=BG, highlightthickness=1, highlightbackground="#383850")

        head = tk.Frame(self.out, bg=PANEL, height=28)
        head.pack(fill="x")
        tk.Label(head, text="Skydive 输出", bg=PANEL, fg=DIM, font=("Microsoft YaHei", 9, "bold")).pack(side="left", padx=8)
        self.state_lbl = tk.Label(head, text="", bg=PANEL, fg=DIM, font=("Microsoft YaHei", 8))
        self.state_lbl.pack(side="right", padx=8)

        body = tk.Frame(self.out, bg=BG)
        body.pack(fill="both", expand=True)
        self.text = tk.Text(
            body, bg=BG, fg=FG, font=("Microsoft YaHei", 9),
            relief="flat", wrap="word", padx=8, pady=6,
            height=10, highlightthickness=0,
        )
        self.text.pack(side="left", fill="both", expand=True)
        sb = tk.Scrollbar(body, command=self.text.yview)
        sb.pack(side="right", fill="y")
        self.text.configure(yscrollcommand=sb.set)
        self.text.tag_configure("system", foreground="#9ccfff")
        self.text.tag_configure("dim", foreground=DIM)
        self.text.tag_configure("done", foreground="#86d6a0")
        self.text.tag_configure("fail", foreground="#f38b8b")
        self._out_append("等待语音或文字任务。\n", "dim")

        head.bind("<Button-1>", self._out_press)
        head.bind("<B1-Motion>", self._out_drag)
        self._out_drag_offset = None

    def _bind_shortcuts(self):
        self.root.bind_all("<Control-q>", lambda _e: self.quit())
        self.root.bind_all("<Control-Q>", lambda _e: self.quit())

    # ---------------- window dragging ----------------
    def _bar_press(self, e):
        self.drag_offset = (e.x_root - self.bar.winfo_x(), e.y_root - self.bar.winfo_y())

    def _bar_drag(self, e):
        if self.drag_offset:
            self.bar.geometry(f"+{e.x_root - self.drag_offset[0]}+{e.y_root - self.drag_offset[1]}")

    def _out_press(self, e):
        self._out_drag_offset = (e.x_root - self.out.winfo_x(), e.y_root - self.out.winfo_y())

    def _out_drag(self, e):
        if self._out_drag_offset:
            self.out.geometry(f"+{e.x_root - self._out_drag_offset[0]}+{e.y_root - self._out_drag_offset[1]}")

    # ---------------- output ----------------
    def _ui(self, fn):
        self.root.after(0, fn)

    def _out_append(self, text, tag=None):
        ts = time.strftime("%H:%M:%S")
        self.text.configure(state="normal")
        if self.text.index("end-1c") != "1.0" and not self.text.get("end-2c", "end-1c") == "\n":
            self.text.insert("end", "\n")
        self.text.insert("end", f"[{ts}] ", "dim")
        self.text.insert("end", text + "\n", tag or ())
        self.text.see("end")
        self.text.configure(state="disabled")
        # keep the widget bounded
        self.output_lines += 1
        if self.output_lines > 160:
            self.text.configure(state="normal")
            self.text.delete("1.0", "30.0")
            self.text.configure(state="disabled")
            self.output_lines -= 15
        self.reply_open = False

    def _out_delta(self, text):
        if not text:
            return
        self.text.configure(state="normal")
        if not self.reply_open:
            if self.text.index("end-1c") != "1.0" and self.text.get("end-2c", "end-1c") != "\n":
                self.text.insert("end", "\n")
            self.text.insert("end", "[" + time.strftime("%H:%M:%S") + "] 模型：", "system")
            self.reply_open = True
        self.text.insert("end", text)
        self.text.see("end")
        self.text.configure(state="disabled")

    def _set_state(self, text, color=DIM):
        self.state_lbl.configure(text=text, fg=color)

    # ---------------- voice ----------------
    def toggle_voice(self):
        if self.voice_thread and self.voice_thread.is_alive():
            self._stop_voice()
        else:
            self._start_voice()

    def _start_voice(self):
        try:
            talk = _get_json("/api/talk")
            url = talk.get("url")
            if not url:
                self._out_append("语音不可用：后端没有 WebSocket 地址（请确认控制台已启动且 websockets 可用）。", "fail")
                return
        except Exception as exc:
            self._out_append(f"连接控制台失败：{exc}", "fail")
            return
        self.voice_stop = threading.Event()
        self.voice_btn.configure(text="■ 停止语音", bg="#5a2d33", fg="#ffd6d6")
        self._set_state("正在连接全双工语音…", AMBER)
        self._out_append("正在连接全双工语音（模型加载约需几十秒）…", "system")
        self.voice_thread = threading.Thread(target=self._voice_loop, args=(url,), daemon=True)
        self.voice_thread.start()
        if not (self.audio_thread and self.audio_thread.is_alive()):
            self.audio_thread = threading.Thread(target=self._audio_loop, daemon=True)
            self.audio_thread.start()

    def _stop_voice(self):
        self.voice_stop.set()
        ws = self.ws
        if ws is not None:
            try:
                ws.send("stop")
            except Exception:
                pass
            try:
                ws.close()
            except Exception:
                pass
        self.voice_btn.configure(text="● 语音", bg="#33334a", fg="#9ccfff")
        self._set_state("待命 · 语音已结束", DIM)

    def _voice_loop(self, url):
        import numpy as np
        from websockets.sync.client import connect
        ws = None
        try:
            ws = connect(url, origin=f"http://127.0.0.1:{PORT}", compression=None,
                         close_timeout=1, max_size=16 * 1024 * 1024)
            self.ws = ws
            reader = threading.Thread(target=self._reader_loop, args=(ws,), daemon=True)
            reader.start()
            self._mic_loop(ws, np)
        except Exception as exc:
            self._ui(lambda: self._out_append(f"语音连接失败：{exc}", "fail"))
        finally:
            if self.ws is ws:
                self.ws = None
            try:
                if ws is not None:
                    ws.close()
            except Exception:
                pass
            self._ui(self._voice_ended)

    def _voice_ended(self):
        self.voice_btn.configure(text="● 语音", bg="#33334a", fg="#9ccfff")
        self._set_state("待命 · 语音已结束", DIM)

    def _mic_loop(self, ws, np):
        import pyaudio
        pa = pyaudio.PyAudio()
        stream = None
        try:
            rates = [16000]
            try:
                default_rate = int(pa.get_default_input_device_info().get("defaultSampleRate", 44100))
                rates.append(default_rate)
            except Exception:
                pass
            rates.append(48000)
            last_err = None
            for rate in dict.fromkeys(rates):
                try:
                    stream = pa.open(format=pyaudio.paFloat32, channels=1, rate=rate,
                                     input=True, frames_per_buffer=max(160, int(rate * 0.1)))
                    break
                except Exception as exc:
                    last_err = exc
            if stream is None:
                raise last_err or RuntimeError("no input device")
            self._ui(lambda: self._set_state("聆听中 · 可直接说话", GREEN))
            buf = np.zeros(0, dtype="<f4")
            while not self.voice_stop.is_set():
                raw = stream.read(max(160, int(rate * 0.1)), exception_on_overflow=False)
                arr = np.frombuffer(raw, dtype="<f4")
                if rate != 16000 and len(arr):
                    new_len = max(1, int(round(len(arr) * 16000 / rate)))
                    arr = np.interp(np.linspace(0, len(arr) - 1, new_len), np.arange(len(arr)), arr).astype("<f4")
                buf = np.concatenate([buf, arr])
                while len(buf) >= 16000:
                    chunk, buf = buf[:16000], buf[16000:]
                    if self.voice_stop.is_set():
                        break
                    ws.send(chunk.astype("<f4").tobytes())
        except Exception as exc:
            self._ui(lambda: self._out_append(f"麦克风不可用：{exc}", "fail"))
        finally:
            try:
                if stream is not None:
                    stream.stop_stream()
                    stream.close()
            except Exception:
                pass
            try:
                pa.terminate()
            except Exception:
                pass

    def _reader_loop(self, ws):
        try:
            for raw in ws:
                try:
                    e = json.loads(raw)
                except Exception:
                    continue
                kind = e.get("kind")
                if kind == "loading":
                    self._ui(lambda: self._set_state("正在加载本机 Q3…", AMBER))
                elif kind == "ready":
                    self.sid = e.get("sid")
                    self.sent_turn = 0
                    self._ui(lambda: self._set_state("聆听中 · 可直接说话", GREEN))
                elif kind == "text":
                    txt = e.get("text", "")
                    if txt:
                        self._ui(lambda t=txt: self._out_delta(t))
                elif kind == "audio":
                    b64 = e.get("audio")
                    if b64:
                        try:
                            self.audio_q.put_nowait(base64.b64decode(b64))
                        except queue.Full:
                            pass
                elif kind == "task":
                    rid = e.get("run_id")
                    txt = e.get("text", "")
                    self._ui(lambda t=txt, r=rid: self._on_task(t, r))
                elif kind == "say":
                    txt = e.get("text", "")
                    self._ui(lambda t=txt: self._out_append(t, "system"))
                elif kind == "error":
                    msg = e.get("message", "Omni 错误")
                    self._ui(lambda m=msg: self._out_append(m, "fail"))
        except Exception:
            pass

    def _on_task(self, task, run_id):
        self._out_append(f"模型判定为电脑任务：{task}", "system")
        self._set_state("执行中…", BLUE)
        self.run_id = run_id
        self.last_state = None

    def _audio_loop(self):
        import numpy as np
        import pyaudio
        pa = pyaudio.PyAudio()
        stream = None
        rate = 48000
        try:
            rates = []
            try:
                rates.append(int(pa.get_default_output_device_info().get("defaultSampleRate", 48000)))
            except Exception:
                pass
            rates.extend([48000, 44100, 24000])
            last_err = None
            for candidate in dict.fromkeys(rates):
                try:
                    rate = candidate
                    stream = pa.open(format=pyaudio.paFloat32, channels=1, rate=rate,
                                     output=True, frames_per_buffer=max(240, int(rate * 0.05)))
                    break
                except Exception as exc:
                    last_err = exc
            if stream is None:
                raise last_err or RuntimeError("no output device")
            while True:
                try:
                    raw = self.audio_q.get(timeout=1.0)
                except queue.Empty:
                    continue
                arr = np.frombuffer(raw, dtype="<f4").astype("f4")
                if not len(arr):
                    continue
                if rate != 24000:
                    n = max(1, int(round(len(arr) * rate / 24000)))
                    arr = np.interp(np.linspace(0, len(arr) - 1, n), np.arange(len(arr)), arr).astype("<f4")
                stream.write(arr.astype("<f4").tobytes())
        except Exception:
            pass
        finally:
            try:
                if stream is not None:
                    stream.stop_stream()
                    stream.close()
            except Exception:
                pass
            try:
                pa.terminate()
            except Exception:
                pass

    # ---------------- typed tasks ----------------
    def send_typed(self):
        text = self.entry_var.get().strip()
        if not text:
            return
        self.entry_var.set("")
        self._out_append(f"你：{text}", "system")
        self._set_state("提交任务…", AMBER)
        threading.Thread(target=self._submit_text, args=(text,), daemon=True).start()

    def _submit_text(self, text):
        try:
            routed = _post_json("/api/route_text", {"text": text}, timeout=150)
        except Exception as exc:
            self._ui(lambda: self._out_append(f"提交失败：{exc}", "fail"))
            self._ui(lambda: self._set_state("提交失败", RED))
            return
        if routed.get("intent") == "chat":
            reply = str(routed.get("reply") or "（没有生成回复）")
            self._ui(lambda r=reply: self._out_append("助手：" + r, "system"))
            self._ui(lambda: self._set_state("待命", DIM))
            return
        payload = dict(command=text, auto=True, dry_run=False, brain="minicpm",
                       planner="local", frontend="desktop")
        if self.sid:
            payload["sid"] = self.sid
        try:
            data = _post_json("/api/start", payload)
        except Exception as exc:
            self._ui(lambda: self._out_append(f"提交失败：{exc}", "fail"))
            self._ui(lambda: self._set_state("提交失败", RED))
            return
        if data.get("ok"):
            rid = data.get("run_id")
            self._ui(lambda r=rid: self._on_text_started(r))
        else:
            msg = str(data.get("error") or data.get("detail") or data)
            self._ui(lambda m=msg: self._out_append(f"启动失败：{m}", "fail"))
            self._ui(lambda: self._set_state("启动失败", RED))

    def _on_text_started(self, run_id):
        self.run_id = run_id
        self.last_state = None
        self._set_state("执行中…", BLUE)

    # ---------------- status polling ----------------
    def _poll_status(self):
        try:
            st = _get_json("/api/status", timeout=0.8)
        except Exception:
            st = None
        if st is not None and self.run_id and st.get("run_id") == self.run_id:
            running = bool(st.get("running"))
            status = st.get("status", "")
            detail = st.get("detail", "")
            if running:
                self._set_state("执行中…", BLUE)
            elif status == "done":
                if self.last_state != "done":
                    self.last_state = "done"
                    self._out_append("操作已完成\n" + (detail or "任务完成"), "done")
                    _speak_async("操作已完成")
                self.run_id = None
                self._set_state("操作已完成", GREEN)
            elif status in ("failed", "stopped", "armed"):
                if self.last_state != status:
                    self.last_state = status
                    label = {"failed": "操作未完成", "stopped": "操作已停止", "armed": "等待确认/人工处理"}[status]
                    self._out_append(label + ("\n" + detail if detail else ""), "fail" if status != "armed" else "system")
                    if status == "stopped":
                        _speak_async("操作已停止")
                self.run_id = None
                self._set_state({"failed": "操作未完成", "stopped": "已停止", "armed": "等待确认"}[status],
                                RED if status != "armed" else AMBER)
        self.root.after(700, self._poll_status)

    def quit(self):
        self._stop_voice()
        try:
            self.out.destroy()
            self.bar.destroy()
        except Exception:
            pass
        self.root.quit()
        self.root.destroy()

    def run(self):
        # root itself is withdrawn; keep the mainloop alive for the two Toplevels.
        self.root.mainloop()


def main():
    # Backend is shared with the web console; start it hidden if needed.
    try:
        _get_json("/api/status", timeout=1.0)
    except Exception:
        try:
            subprocess.Popen(
                [sys.executable, "-X", "utf8", "-m", "skydive.webapp"],
                cwd=str(Path(__file__).resolve().parent.parent),
                creationflags=0x08000000,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            for _ in range(40):
                time.sleep(0.25)
                try:
                    _get_json("/api/status", timeout=0.5)
                    break
                except Exception:
                    continue
        except Exception:
            pass
    DesktopUI().run()


if __name__ == "__main__":
    main()
