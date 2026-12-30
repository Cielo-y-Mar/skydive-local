# Skydive Local

**English** | [简体中文](README.zh-CN.md) | [🤖 AI Agent Guide](README-AIAGENT.md)

**A local, full-duplex voice + computer-use agent for Windows.**  
Talk to your PC, let a local multimodal model hear you, see your screen, and operate real mouse/keyboard — while everything stays on your machine by default.

> **Status: v2.0.0 experimental preview.** The voice-control chain, desktop floating front-end, and computer-use loop are usable and covered by offline tests, but this is still a local-agent prototype. It is not a polished consumer product.

> **Want an AI agent to install it for you?** Give [README-AIAGENT.md](README-AIAGENT.md) to your AI coding agent; it contains step-by-step setup, download provenance rules, verification commands and troubleshooting for a 32GB RAM + RTX 4060 8GB machine.

## Features

- **Native full-duplex voice loop** — MiniCPM-o 5.5 Q3 (`omni-live`) receives raw microphone audio and speaks back directly. Whisper is **not** part of the main voice-control path.
- **Model-driven control** — the full-duplex model replies with `【执行】<task>` to request a task, or `【停止】` to stop one. The harness parses the model's own output; no separate ASR transcript is needed.
- **General computer-use loop** — screenshot → OCR text candidates → model picks one action → validated `computer_use` input injection → wait for screen to settle → compare before/after → feed the result back to the model.
- **Grounding for clicks** — visible text is indexed as `E1…En`; the model can return `{"action":"click_id","id":11}`, which resolves to the OCR box center instead of guessing raw coordinates.
- **Broad action set** — `click`, `double_click`, `right_click`, `drag`, `scroll`, `type`, `key`, `hotkey`, `wait`, `activate_window`, `launch`, `click_text`, `click_id`.
- **Start-Menu app launching** — open registered targets (browser, notepad, calculator, bilibili) or any installed Start-Menu `.lnk` by name. Model-supplied executable paths are rejected.
- **Recovery and safety rails** — user-input pause, double-Esc emergency stop, stop flag, repeated-no-effect guard, bounded retries, per-voice-action permission gate, dangerous typed-text warning.
- **Optional cloud planning** — DeepSeek can help with complex text sub-goals when enabled; fully local mode works without it.
- **Web console** — `http://127.0.0.1:8765` shows live preview, task status, logs, mic/camera selection, and stop controls.

## Architecture

```mermaid
flowchart TD
    U["You speak / type a task"] --> Q3["MiniCPM-o 5.5 Q3<br/>full-duplex: hears audio, replies with voice"]
    Q3 -->|"normal chat"| V["Voice reply"]
    Q3 -->|"【停止】"| S["Stop current task"]
    Q3 -->|"【执行】task"| R["computer_use runner"]
    U -->|"text task"| R
    R --> OBS["Screenshot + coordinate grid + OCR E1…En candidates"]
    OBS --> DEC["Q3 vision decision (shared weights, separate task context)"]
    DEC --> VAL["Validate JSON + safety/duplicate gates"]
    VAL --> ACT["SendInput / launch / click_id resolution"]
    ACT --> SET["Wait for UI to settle, compare frames"]
    SET -->|"feedback"| R
    SET -->|"done / failed / stopped"| LOG["session logs + web console + result readout"]
```

See [docs/architecture.md](docs/architecture.md) for the detailed flow; 中文版：[docs/architecture.zh-CN.md](docs/architecture.zh-CN.md).

## Requirements

- Windows 10/11 x64
- Python 3.11+
- NVIDIA GPU recommended (7–8 GB VRAM or more for the quantized MiniCPM-o 5.5 Q3 stack); CUDA runtime DLLs required by `omni-live.exe`
- Chrome or Edge for the console UI and microphone permission
- Microphone; camera optional (default off)

Model weights and compiled `omni-live.exe` / `omni_worker.exe` binaries are **not included** in this repository (size and upstream licenses). You provide them locally.

## Reference hardware configuration: 32GB RAM + RTX 4060 8GB

This project is tuned for **32GB system RAM + RTX 4060 Laptop 8GB (8188 MiB)**. It can run local voice and computer-use at this tier, but VRAM is tight: use the Q3 quantized model and avoid competing GPU workloads.

### Model choice

| File | Size | Verdict |
|---|---:|---|
| `MiniCPM-o-5_5-mix_q3gud_im.gguf` | about 14.8 GB (15.5 GB decimal) | **Recommended** |
| `MiniCPM-o-5_5-Q4_K_M.gguf` | about 20.2 GB (21.2 GB decimal) | Not recommended: too little 32GB RAM headroom and no meaningful Agent gain |

Companion components add about 3.3 GB: vision ~1.06 GB, audio ~0.60 GB, tts ~0.80 GB, token2wav ~0.88 GB.

### `omni-live.exe` launch arguments

The current actual arguments in `skydive/duplex.py`:

```text
-m models/MiniCPM-o-5_5-gguf/MiniCPM-o-5_5-mix_q3gud_im.gguf
-ngl 99
--cpu-moe
-fa on
-ctk q8_0
-ctv q8_0
-c 8192
-b 256
-ub 128
-t 8
--seed 123
--host 127.0.0.1
--port <random free port>
```

- `-ngl 99`: offload non-expert layers to the GPU as far as possible.
- `--cpu-moe`: keep MoE expert FFN weights in CPU RAM — the key to fitting this on 8GB VRAM.
- `-fa on`: enable Flash Attention.
- `-ctk q8_0 -ctv q8_0`: Q8 KV cache to lower VRAM usage.
- `-c 8192`: full-duplex main context.
- `-b 256 -ub 128`: smaller batches to reduce peak VRAM.
- `-t 8`: model CPU threads fixed at 8, leaving CPU headroom for OCR, the browser and the console.

### Runtime environment variables

`duplex.py` sets these for the `omni-live.exe` child process:

```text
LLAMA_PREFETCH_LIMIT=512M
OMNI_TTS_RETRY_FIRST=1
OMNI_O5_EAGER_PCM=1
OMNI_O5_AUDIO_GRACE_MS=120
OMNI_O5_REQUIRE_PROMPT_CACHE=1
OMNI_O5_WINDOW_MODE=capacity
OMNI_O5_DEFAULT_REF_AUDIO=<models>/omni-win-cuda/default_ref_audio.wav
```

Full-duplex session initialization:

```text
media_type=2
duplex_mode=true
use_tts=true
fc_mode=false
token2wav_device=gpu:0
max_slice_nums=1
```

### Screenshot task inference context

The shared `omni-live` `/skydive/infer` task context in `omni-live.patch` uses:

```text
n_ctx=4096
n_threads=4
n_batch=128
n_ubatch=64
type_k=type_v=q8_0
flash_attn=enabled
```

So VRAM simultaneously holds: the full-duplex main context (8192), the screenshot task context (4096), the vision encoder, the audio encoder, and TTS/token2wav. **8GB VRAM is running close to the ceiling**; keep headroom.

### Reference resource usage (measured on an 8GB RTX 4060)

These are earlier full-duplex baseline figures on the same 8GB-VRAM tier; actual numbers will shift after adding the browser console, OCR, Python process and screenshot task context:

| Metric | Q3 mixed | Q4_K_M |
|---|---:|---:|
| Model file size | about 15.5 GB | about 21.2 GB |
| Full-duplex peak VRAM | about 6,750 MiB | about 6,950 MiB |
| Inference process peak RAM | about 12.36 GiB | about 16.39 GiB |
| System minimum free RAM | about 7.03 GiB | about 3.38 GiB |
| Text generation speed | about 30.75 token/s | about 31.61 token/s |

Q4 saves almost no VRAM while using noticeably more RAM; use Q3 and keep RAM for the Agent.

### Operating notes

- Do not run games, OBS, other CUDA/AI programs or another local LLM at the same time.
- Do not keep many video/web tabs open; if Edge uses too much VRAM, disable browser hardware acceleration.
- Keep model files on an NVMe SSD; leave Windows virtual memory system-managed or at least 16GB.
- Keep `LLAMA_PREFETCH_LIMIT=512M` to bound read-ahead.
- Keep the camera off by default; use single frames or low-frequency capture only when needed to reduce vision-encoder pressure.
- Leave `DEEPSEEK_API_KEY` empty for fully local operation; it adds no local model RAM.

### Fallback order when VRAM is insufficient

1. Close other GPU consumers first (video-heavy browser tabs, games, OBS, other AI services).
2. Lower the full-duplex main context from `-c 8192` to `-c 6144` or `-c 4096` (edit the launch arguments in `skydive/duplex.py`, then restart the console).
3. Lower the screenshot task context `cp.n_ctx=4096` to `2048` (edit `skydive/omni-live.patch`, then rebuild `omni-live.exe`).
4. Keep `-ctk q8_0 -ctv q8_0`; do not switch to `f16`.
5. Do not raise `-b/-ub`, `-t`, or vision encoding concurrency/size parameters.

## Quick start

```powershell
git clone https://github.com/Cielo-y-Mar/skydive-local.git
cd skydive-local

py -3.11 -m venv .venv
. .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

copy .env.example .env
# Edit .env if your model/bin locations differ.
python -m skydive.webapp --open
```

Then open <http://127.0.0.1:8765>, press `Ctrl+F5`, click **开始对话并允许操作** (Start conversation and allow operations), allow microphone/camera permissions, and speak. Use `stop` / **只停操作** (Stop operation only) / double-`Esc` to stop a running task.

`start.cmd` is a convenience launcher for Windows.

### Desktop floating front-end (optional)

The web console stays available, and you can additionally use the native desktop overlay:

```powershell
python -X utf8 -m skydive.desktop_ui
```

or double-click `start-desktop.cmd` at the repository root. It starts/reuses the local `webapp` backend in the background (without opening a browser) and shows:

- **Top floating input bar**: text input on the left; **语音** (Voice), **发送** (Send), and **退出** (Exit) buttons on the right.
  - **语音**: joins the existing full-duplex voice session for continuous speech; click again to stop.
  - **发送** / Enter: the local Q3 first distinguishes ordinary chat from a computer task; ordinary chat (e.g. “你好，你是？”) is answered directly in the output panel, while explicit computer tasks go to the same runner.
- **Bottom-right output panel**: out of the way of your main work, showing model reply text, the model-decided computer task, and execution results (`操作已完成`, `操作已停止`, `操作未完成` plus a detailed summary).
- Drag the bar by `⋮⋮`; right-click the bar to quit; `Ctrl+Q` also exits.
- Use the **退出** button (or right-click/`Ctrl+Q`) to close the desktop front-end; Exit also stops the active voice session.
- Voice reuses the existing VoiceHub full-duplex path; typed tasks reuse `/api/start` and the `computer_use` runner; the web console remains intact.

### Expected local layout

The code reads paths from environment variables (`.env` is loaded by `start.cmd`; export variables manually if you launch Python directly):

| Variable | Default | Meaning |
|---|---|---|
| `SKYDIVE_OMNI_ROOT` | `./models` | Root containing model and CUDA runtime directories |
| `SKYDIVE_OMNI_LIVE` | `./bin/omni-live.exe` | Patched full-duplex Omni server |
| `SKYDIVE_OMNI_WORKER` | `./bin/omni_worker.exe` | Standalone task worker (used when no voice session is active) |
| `SKYDIVE_PORT` | `8765` | Local console port |
| `SKYDIVE_DEEPSEEK_MODEL` | `deepseek-v4-pro` | Optional cloud planner model |
| `DEEPSEEK_API_KEY` | empty | Optional; leave empty for fully local operation |

Place models as:

```text
models/
├─ MiniCPM-o-5_5-gguf/
│  ├─ MiniCPM-o-5_5-mix_q3gud_im.gguf
│  ├─ vision/MiniCPM-o-5_5-vision-F16.gguf
│  ├─ tts/...
│  ├─ audio/...
│  └─ token2wav-gguf/...
└─ omni-win-cuda/
   ├─ cudart64_12.dll
   ├─ cublas64_12.dll
   ├─ cublasLt64_12.dll
   └─ default_ref_audio.wav
bin/
├─ omni-live.exe
└─ omni_worker.exe
```

Download the MiniCPM-o 5.5 weights from their official source and follow its model license. To build the Omni binaries, use the `llama.cpp-omni` fork (the Windows patch and `tools/server` from commit `de250a9` are the reference), apply `skydive/omni-live.patch` to `tools/server/server-omni.cpp`, compile a CUDA-enabled build, and place the outputs in `bin/`. `skydive/omni_worker.cpp` is the standalone worker source.

## Using it

### Voice

Say things like:

- “帮我打开记事本，写一句你好世界并保存” (Open Notepad, write "Hello World", and save it)
- “把当前页面往下滚动一点” (Scroll the current page down a bit)
- “点击屏幕上关于主播人的视频” (Click the video about the streamer on screen)
- “停止操作” (Stop) / click **只停操作** / double-`Esc`

The full-duplex model hears raw audio. When it decides this is a computer task, it emits `【执行】...`; the runner receives that task string and drives the vision loop. Performance of the `【执行】` convention depends on model prompt adherence — this is why the project is labeled experimental.

### Text task

Use the text box at the bottom of the console. By default the text-task path is in **dry-run / rehearsal** mode; uncheck “文字任务单步演练” (single-step rehearsal for text tasks) to actually operate the mouse/keyboard. Watch the preview and status pill; use `Esc` twice in an emergency.

### Optional planner

DeepSeek is text-only planning support. Without `DEEPSEEK_API_KEY` keep planner mode **仅本地** (Local only). When enabled, only task text and fixed prompts are sent; screenshots/audio are not included.

## Safety

This software injects real mouse and keyboard events into your desktop. Run it only in controlled environments you own, close sensitive documents first, and supervise autonomous tasks. Keep the emergency stop reachable. The model can still make mistakes or follow unintended on-screen instructions; review model outputs and logs. Sensitive actions (send/delete/pay/login etc.) require user review paths; do not rely on this preview for unattended operation.

## Tests

Offline regression tests (no real desktop input, browser or network):

```powershell
python -B -m skydive.test_conversation
```

Expected: 20 tests passing on the current preview. Tests cover the full-duplex `【执行】`/`【停止】` parser, OCR candidate `click_id` resolution, action validation, no-op/repeat recovery, launch permission, and deterministic helpers.

## Project layout

```text
skydive/        full-duplex voice hub, runner, OCR grounding, web console
computer_use/   screenshot, DPI-aware SendInput, windows, OCR, annotation
docs/           architecture
tests           skydive/test_conversation.py
```

## Limitations / roadmap

- Tested on a specific local Windows setup with MiniCPM-o 5.5 Q3 via `omni-live`; other GPUs/models need validation.
- Per-step latency is dominated by local Q3 vision inference (~10–20+ s on the reference machine), plus on-demand OCR (~7 s per frame at 1280 px).
- Full-duplex `【执行】` protocol compliance should be re-verified after changing model prompts/system text.
- Window-focus checks and browser accessibility vary across apps/windows; OCR candidate grounding is the preferred path for visible text targets.
- No model weights, binaries, API keys or personal configs are distributed here.

## License

Source-available under the **MIT + NO CLAUDE License (MITNC-1.0, `LicenseRef-MITNC-1.0`)** — see [LICENSE](LICENSE). This is an MIT-style license with an exclusion for Anthropic, PBC and its affiliates/Claude systems; usage, modification, forks, and resale remain free for everyone else. It is a source-available license, not OSI-approved open source. License text adapted from [the-shop/mitnc v1.0](https://github.com/the-shop/mitnc/blob/v1.0/LICENSE). Third-party components and model weights keep their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
