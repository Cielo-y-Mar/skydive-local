# Skydive Local

**English** | [简体中文](README.zh-CN.md)

**A local, full-duplex voice + computer-use agent for Windows.**  
Talk to your PC, let a local multimodal model hear you, see your screen, and operate real mouse/keyboard — while everything stays on your machine by default.

> **Status: experimental preview (alpha).** The voice-control chain and computer-use loop are usable and covered by offline tests, but this is an actively evolving local-agent prototype. It is not a polished consumer product.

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
