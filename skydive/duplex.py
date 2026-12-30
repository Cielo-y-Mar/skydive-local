"""On-demand local full duplex. One browser connection owns one Omni process."""
import base64
import json
import os
import re
import secrets
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from .minicpm import CUDA, MODEL, VISION, WEIGHTS


def child_env():
    env = {k:v for k,v in os.environ.items() if 'deepseek' not in k.lower()}
    env.pop('OMNI_VISION_CPU', None)
    env.update(LLAMA_PREFETCH_LIMIT='512M', OMNI_TTS_RETRY_FIRST='1',
               OMNI_O5_EAGER_PCM='1', OMNI_O5_AUDIO_GRACE_MS='120',
               OMNI_O5_REQUIRE_PROMPT_CACHE='1', OMNI_O5_WINDOW_MODE='capacity',
               OMNI_O5_DEFAULT_REF_AUDIO=str(CUDA/'default_ref_audio.wav'))
    return env


@contextmanager
def backend(cancel):
    from websockets.sync.client import connect
    exe = Path(os.getenv('SKYDIVE_OMNI_LIVE', str(Path(__file__).resolve().parent.parent / 'bin' / 'omni-live.exe')))
    for f in (exe,MODEL,VISION,CUDA/'default_ref_audio.wav',WEIGHTS/'tts',WEIGHTS/'audio',WEIGHTS/'token2wav-gguf'):
        if not f.exists():
            raise RuntimeError(f"缺少模型组件 {f.name}")
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port = s.getsockname()[1]
    base = f'127.0.0.1:{port}'
    args = [str(exe),'-m',MODEL.as_posix(),'-ngl','99','--cpu-moe','-fa','on',
            '-ctk','q8_0','-ctv','q8_0','-c','8192','-b','256','-ub','128',
            '-t','8','--seed','123','--host','127.0.0.1','--port',str(port)]
    http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with tempfile.TemporaryDirectory(prefix='skydive-talk-',ignore_cleanup_errors=True) as tmp:
        token=secrets.token_urlsafe(32)
        env=child_env()
        env["PATH"]=str(CUDA)+os.pathsep+env["PATH"]
        env["SKYDIVE_RPC_TOKEN"]=token
        proc = subprocess.Popen(args,cwd=tmp,env=env,stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        done = threading.Event()
        def watchdog():
            while not done.wait(.2):
                if cancel.is_set():
                    if proc.poll() is None:
                        proc.terminate()
                    return
        threading.Thread(target=watchdog,daemon=True).start()
        try:
            for _ in range(200):
                if cancel.wait(.15) or proc.poll() is not None:
                    raise RuntimeError("Omni 启动失败，请检查显存和运行库")
                try:
                    with http.open('http://'+base+'/health',timeout=1) as r:
                        if r.status==200:
                            break
                except OSError:
                    pass
            else:
                raise RuntimeError("Omni 启动超时")
            cfg=dict(media_type=2,duplex_mode=True,use_tts=True,fc_mode=False,
                     token2wav_device='gpu:0',output_dir=Path(tmp).as_posix())
            req=urllib.request.Request('http://'+base+'/v1/stream/omni_init',
                data=json.dumps(cfg).encode(),headers={'Content-Type':'application/json'})
            with http.open(req,timeout=100) as r:
                if not json.load(r).get('success'):
                    raise RuntimeError("Omni 初始化失败")
            with connect('ws://'+base+'/backend',compression=None,close_timeout=1,
                         open_timeout=12,max_size=8*1024*1024) as ws:
                payload=dict(mode='full_duplex',input_mode='omni',use_tts=True,
                             system_prompt=("Streaming Duplex Conversation! 你是这台 Windows 电脑上的语音助手。"
                         "你已接入本地桌面执行器，可以打开网页、启动应用、点击和滚动。"
                         "执行器会独立判断用户指令并操作。收到操作请求时简短回应，"
                         "不要声称无法操作，不要猜测成功，实际结果以控制台为准。普通聊天正常回答。"
                         "当用户要求你操作电脑时，你必须只回复：【执行】+ 一句完整的中文任务指令（包含目标应用/屏幕对象/要输入的文字），例如【执行】点击屏幕上关于主播人的视频。"
                         "用户叫停时只回复【停止】。普通聊天正常回答，不要使用【执行】或【停止】。不要说无法操作，不要猜结果。"),
                             generate_audio=True,fc_duplex=False,config=dict(max_slice_nums=1))
                ws.send(json.dumps({'type':'session.init','payload':payload}))
                if json.loads(ws.recv(timeout=90)).get('type')!='session.created':
                    raise RuntimeError("Omni 拒绝创建实时会话")
                yield ws, str(port), token
        finally:
            done.set()
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)


def parse_control_reply(text):
    """Decode the full-duplex model's own text reply into a local control action.

    Returns {"intent": "act"|"stop"|"chat", "task": "..."} or None for empty.
    No ASR transcript or audio is involved.
    """
    raw = str(text or "").strip()
    if not raw:
        return None
    compact = re.sub(r"[\s，。.!！?？：:；;、]+", "", raw)
    if ("【停止】" in raw or "【停止操作】" in raw
            or compact in {"停止", "停止操作", "取消操作", "停止任务", "别操作"}):
        return {"intent": "stop", "task": ""}
    m = re.search(r"(?:【\s*执行\s*】|\[执行\]|^\s*执行(?:指令|任务)?\s*[:：])\s*(.*)", raw, re.S)
    if m:
        task = re.sub(r"\s+", " ", m.group(1)).strip(" ：:，,。；;")
        if task:
            return {"intent": "act", "task": task[:400]}
    return {"intent": "chat", "task": ""}


def _vlog(message):
    try:
        from . import session
        session.ensure_dirs()
        with open(session.SESSION_DIR / "voice_events.log", "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%H:%M:%S')}] {str(message)[:400]}\n")
    except Exception:
        pass


class VoiceHub:
    def __init__(self, http_port, lock, busy):
        from websockets.sync.server import serve
        self.lock, self.busy = lock,busy
        self.http_port = http_port
        self.endpoint = None
        self.active = False
        self.cancel = threading.Event()
        self.secret = secrets.token_urlsafe(24)
        self.server = serve(self.handle,'127.0.0.1',0,
            origins=[f'http://127.0.0.1:{http_port}',f'http://localhost:{http_port}'],
            compression=None,max_size=800000,close_timeout=1)
        self.url=f'ws://127.0.0.1:{self.server.socket.getsockname()[1]}/{self.secret}'
        threading.Thread(target=self.server.serve_forever,daemon=True).start()

    def stop(self):
        self.cancel.set()

    def close(self):
        self.stop()
        self.server.shutdown()
        for _ in range(50):
            if not self.active:
                break
            time.sleep(.1)

    def handle(self, client):
        from websockets.exceptions import ConnectionClosed
        if client.request.path != '/'+self.secret:
            return client.close(1008)
        send_lock = threading.Lock()
        def send(kind, **kwargs):
            try:
                with send_lock:
                    client.send(json.dumps(dict(kind=kind,**kwargs)))
            except Exception:
                pass
        with self.lock:
            if self.active or self.busy():
                send('error',message='另有会话正在运行，请先结束')
                return
            self.turn = 0
            self.dialog = []
            self.last_run = None
            self.sid = None
            self.active=True
            self.cancel=cancel=threading.Event()
        def monitor():
            while not cancel.wait(.2):
                if client.protocol.close_code is not None:
                    cancel.set()
        threading.Thread(target=monitor,daemon=True).start()
        try:
            _vlog("voice session start")
            send('loading')
            with backend(cancel) as (ws,port,token):
                _vlog("backend ready on port " + str(port))
                self.endpoint=(port,token)
                self.sid=secrets.token_urlsafe(24)

                # The full-duplex model is the only speech-understanding model.
                # Its text reply is also the control channel: 【执行】task starts
                # the same computer-use runner, 【停止】/停止操作 stops it.
                ctl_lock = threading.Lock()
                ctl = {"text": "", "timer": None, "last_task": "", "last_at": 0.0}

                def local_post(path, payload):
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{self.http_port}{path}",
                        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                    )
                    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    with opener.open(req, timeout=20) as r:
                        return json.loads(r.read().decode("utf-8"))

                def launch_task(task):
                    try:
                        _vlog("launch task: " + task)
                        data = local_post("/api/start", {
                            "command": task, "auto": True, "dry_run": False,
                            "brain": "minicpm", "planner": "local",
                            "sid": self.sid, "voice_direct": True,
                        })
                        if data.get("ok"):
                            _vlog("runner started run_id=" + str(data.get("run_id", "")))
                            send("task", text=task, run_id=data.get("run_id", ""))
                        else:
                            _vlog("launch failed: " + str(data.get("error")))
                            send("say", text="启动桌面任务失败：" + str(data.get("error") or "未知原因"))
                    except Exception as exc:
                        _vlog("launch exception: " + repr(exc))
                        send("say", text="启动桌面任务失败：" + str(exc)[:100])

                def process_reply(full_text):
                    control = parse_control_reply(full_text)
                    if not control or control["intent"] == "chat":
                        return
                    if control["intent"] == "stop":
                        _vlog("stop marker received")
                        try:
                            from . import session
                            session.request_stop("语音停止操作")
                        except Exception:
                            pass
                        self.dialog.clear()
                        send("say", text="已停止桌面操作")
                        return
                    task = control["task"]
                    now = time.monotonic()
                    with ctl_lock:
                        if task == ctl["last_task"] and now - ctl["last_at"] < 8:
                            return
                        ctl["last_task"], ctl["last_at"] = task, now
                    with self.lock:
                        if not self.active:
                            return
                        self.dialog.append(dict(kind="act", task=task[:180], time=now))
                        self.dialog = self.dialog[-5:]
                    threading.Thread(target=launch_task, args=(task,), daemon=True).start()

                def flush_reply():
                    with ctl_lock:
                        text = ctl["text"]
                        ctl["text"] = ""
                        timer = ctl["timer"]
                        ctl["timer"] = None
                    if timer:
                        timer.cancel()
                    if text:
                        process_reply(text)

                def schedule_flush(delay=0.9):
                    with ctl_lock:
                        if ctl["timer"]:
                            ctl["timer"].cancel()
                        timer = threading.Timer(delay, flush_reply)
                        timer.daemon = True
                        ctl["timer"] = timer
                        timer.start()

                def receive():
                    last_kind = [None]
                    try:
                        for raw in ws:
                            e=json.loads(raw)
                            if e.get('type')=='error':
                                _vlog("omni error: " + str(e)[:300])
                                send('error',message='Omni 推理错误，请重启对话')
                                break
                            kind=e.get('kind')
                            if kind != last_kind[0]:
                                _vlog("ws event kind=" + str(kind) + " type=" + str(e.get('type')))
                                last_kind[0] = kind
                            if kind in ('audio','text','listen'):
                                if kind == 'text' and e.get('text'):
                                    _vlog("model text: " + str(e.get('text')))
                                    with ctl_lock:
                                        ctl["text"] = (ctl["text"] + str(e.get('text'))) [-2000:]
                                    # The full-duplex model may split one spoken
                                    # sentence across several input frames. Keep
                                    # collecting until it switches to listen (or a
                                    # longer inactivity fallback) so markers never
                                    # trigger with a half sentence.
                                    schedule_flush(4.0)
                                    send(kind,id=int(e.get('input_id') or 0),
                                         text=e.get('text',''),audio=e.get('audio',''))
                                elif kind == 'listen':
                                    flush_reply()
                                    send(kind,id=int(e.get('input_id') or 0),
                                         text=e.get('text',''),audio=e.get('audio',''))
                                else:
                                    send(kind,id=int(e.get('input_id') or 0),
                                         text=e.get('text',''),audio=e.get('audio',''))
                    except ConnectionClosed:
                        pass
                    except Exception as exc:
                        _vlog("receive exception: " + repr(exc))
                    finally:
                        cancel.set()
                threading.Thread(target=receive,daemon=True).start()
                send('ready',sid=self.sid)
                _vlog("ready sent sid=" + str(self.sid)[:8])
                i=0
                frame=None
                last=time.monotonic()
                while not cancel.is_set():
                    try:
                        data=client.recv(timeout=.25)
                    except ConnectionClosed:
                        break
                    except TimeoutError:
                        if time.monotonic()-last>30:
                            raise RuntimeError('麦克风数据超时')
                        continue
                    if data=='stop':
                        cancel.set()
                        break
                    if not isinstance(data,bytes):
                        raise ValueError()
                    if data[:2]==b'\xff\xd8' and len(data)!=64000:
                        frame=base64.b64encode(data).decode()
                        continue
                    if len(data)!=64000:
                        raise ValueError()
                    last=time.monotonic()
                    unit=dict(input_id=str(i),audio=base64.b64encode(data).decode())
                    if frame:
                        unit.update(video_frames=[frame],omni_mode=True)
                        frame=None
                    ws.send(json.dumps({'type':'input.append','input':unit}))
                    i+=1
        except Exception as exc:
            _vlog("session exception: " + repr(exc))
            if not cancel.is_set():
                try:
                    send('error',message=str(exc) if isinstance(exc,RuntimeError) else
                         f"本地对话中断（{type(exc).__name__}），请检查模型和显存")
                except Exception:
                    pass
        finally:
            _vlog("voice session end")
            cancel.set()
            with self.lock:
                if self.busy():
                    from . import session
                    session.request_stop("对话连接结束")
                self.dialog.clear()
                self.endpoint=None
                self.active=False
