# Skydive Local

[English](README.md) | **简体中文** | [🤖 AI Agent 专用指南](README-AIAGENT.md)

**一个运行在 Windows 上的本地全双工语音 + Computer-Use 智能体。**  
你可以直接对电脑说话，让本地多模态模型听见你、看懂屏幕，并通过真实的鼠标键盘操作电脑——默认情况下一切都在本机完成。

> **状态：v2.0.0 实验性预览版。** 语音控制链、桌面悬浮前端和 computer-use 回路已经可用，并有离线测试覆盖；但这仍是一个本地智能体原型，不是打磨完成的消费级产品。

> **让 AI Agent 帮你下载和安装？** 把 [README-AIAGENT.md](README-AIAGENT.md) 交给你的 AI Coding Agent，里面有针对 32GB 内存 + RTX 4060 8GB 的分步安装指令、下载来源、验证命令和故障处理。

## 功能特性

- **原生全双工语音回路**：MiniCPM-o 5.5 Q3（`omni-live`）直接接收麦克风原始音频并原生语音回复。主语音控制流程中**不使用 Whisper**。
- **模型自主控制**：全双工模型通过回复 `【执行】<任务>` 表示需要执行电脑任务，回复 `【停止】` 表示停止。控制台解析模型自己的输出，不需要额外的 ASR 转写文字。
- **通用 computer-use 回路**：截屏 → OCR 文字候选 → 模型选择一个动作 → 校验后通过 `computer_use` 注入真实键鼠 → 等待界面稳定 → 比较动作前后画面 → 把结果反馈给模型决定下一步。
- **点击定位增强**：屏幕上的可见文字被编号为 `E1…En`；模型可以返回 `{"action":"click_id","id":11}`，执行层直接把对应 OCR 文字框中心换算成物理坐标再点击，而不是凭空猜坐标。
- **丰富的动作集**：`click`、`double_click`、`right_click`、`drag`、`scroll`、`type`、`key`、`hotkey`、`wait`、`activate_window`、`launch`、`click_text`、`click_id`。
- **开始菜单应用启动**：可打开已登记目标（浏览器、记事本、计算器、哔哩哔哩），也可按名称打开任意已安装的开始菜单 `.lnk` 应用；拒绝模型提供的可执行文件路径。
- **失败恢复与安全护栏**：用户键鼠输入时暂停、双击 `Esc` 急停、停止标志、重复无效动作拦截、有限重试、语音动作权限闸门、危险输入文本拦截。
- **可选云端规划**：启用 DeepSeek 后可协助拆解复杂文字子目标；不启用也能完全本地运行。
- **Web 控制台**：`http://127.0.0.1:8765` 提供实时预览、任务状态、日志、麦克风/摄像头选择和停止按钮。

## 架构

```mermaid
flowchart TD
    U["用户说话 / 输入任务"] --> Q3["MiniCPM-o 5.5 Q3<br/>全双工：直接听音频并语音回复"]
    Q3 -->|"普通聊天"| V["语音回复"]
    Q3 -->|"【停止】"| S["停止当前任务"]
    Q3 -->|"【执行】任务"| R["computer_use 执行器"]
    U -->|"文字任务"| R
    R --> OBS["截屏 + 坐标网格 + OCR E1…En 候选"]
    OBS --> DEC["Q3 视觉决策（共享权重，独立任务上下文）"]
    DEC --> VAL["校验 JSON + 安全/重复动作闸门"]
    VAL --> ACT["SendInput 键鼠 / 启动应用 / click_id 解析"]
    ACT --> SET["等待界面稳定，比较前后帧"]
    SET -->|"反馈"| R
    SET -->|"done / failed / stopped"| LOG["会话日志 + Web 控制台 + 结果播报"]
```

详细流程见 [docs/architecture.zh-CN.md](docs/architecture.zh-CN.md)；英文版：[docs/architecture.md](docs/architecture.md)。

## 环境要求

- Windows 10/11 x64
- Python 3.11+
- 推荐 NVIDIA 显卡（量化后的 MiniCPM-o 5.5 Q3 整套模型建议 7–8 GB 或以上显存）；`omni-live.exe` 需要 CUDA 运行时 DLL
- Chrome 或 Edge 浏览器（用于控制台界面和麦克风授权）
- 麦克风；摄像头可选（默认关闭）

模型权重与编译好的 `omni-live.exe` / `omni_worker.exe` **不包含在本仓库中**（体积及上游许可证原因），需要你在本地准备。

## 参考硬件配置：32GB 内存 + RTX 4060 8GB

当前项目按 **32GB 系统内存 + RTX 4060 Laptop 8GB（8188 MiB）** 这一档硬件设计。这个档位可以运行本地语音与 computer-use，但显存比较紧，必须使用 Q3 量化模型，并且不要让其他 GPU 程序争抢显存。

### 模型选择

| 文件 | 大小 | 结论 |
|---|---:|---|
| `MiniCPM-o-5_5-mix_q3gud_im.gguf` | 约 14.8 GB（15.5 GB 十进制） | **推荐使用** |
| `MiniCPM-o-5_5-Q4_K_M.gguf` | 约 20.2 GB（21.2 GB 十进制） | 不推荐，32GB 内存余量太小且不会显著提升 Agent 能力 |

配套组件约占 3.3 GB：vision 约 1.06 GB、audio 约 0.60 GB、tts 约 0.80 GB、token2wav 约 0.88 GB。

### `omni-live.exe` 启动参数

当前 `skydive/duplex.py` 的实际启动参数：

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
--port <随机空闲端口>
```

- `-ngl 99`：非专家层尽量放 GPU。
- `--cpu-moe`：MoE 专家 FFN 放 CPU 内存，这是 8GB 显存能跑起来的关键。
- `-fa on`：开启 Flash Attention。
- `-ctk q8_0 -ctv q8_0`：KV Cache 用 Q8，降低显存占用。
- `-c 8192`：全双工主上下文 8192。
- `-b 256 -ub 128`：较小批处理，降低显存峰值。
- `-t 8`：模型 CPU 线程固定为 8，留出 CPU 给 OCR、浏览器和控制台。

### 运行时环境变量

`duplex.py` 为 `omni-live.exe` 子进程设置：

```text
LLAMA_PREFETCH_LIMIT=512M
OMNI_TTS_RETRY_FIRST=1
OMNI_O5_EAGER_PCM=1
OMNI_O5_AUDIO_GRACE_MS=120
OMNI_O5_REQUIRE_PROMPT_CACHE=1
OMNI_O5_WINDOW_MODE=capacity
OMNI_O5_DEFAULT_REF_AUDIO=<models>/omni-win-cuda/default_ref_audio.wav
```

全双工会话初始化配置：

```text
media_type=2
duplex_mode=true
use_tts=true
fc_mode=false
token2wav_device=gpu:0
max_slice_nums=1
```

### 截图任务推理上下文

共享 `omni-live` 的 `/skydive/infer` 任务上下文（`omni-live.patch`）使用：

```text
n_ctx=4096
n_threads=4
n_batch=128
n_ubatch=64
type_k=type_v=q8_0
flash_attn=enabled
```

因此显存里会同时存在：全双工语音主上下文（8192）、截图任务上下文（4096）、视觉编码器、音频编码器和 TTS/token2wav。**8GB 显存属于压着上限运行**，需要留出余量。

### 参考资源占用（8GB RTX 4060 实测）

以下为此前在同一档 8GB 显存环境下的全双工基准记录；加入浏览器控制台、OCR、Python 进程和截图任务上下文后，实际值会有所浮动：

| 项目 | Q3 混合量化 | Q4_K_M |
|---|---:|---:|
| 模型文件大小 | 约 15.5 GB | 约 21.2 GB |
| 全双工显存峰值 | 约 6,750 MiB | 约 6,950 MiB |
| 推理进程内存峰值 | 约 12.36 GiB | 约 16.39 GiB |
| 系统最低可用内存 | 约 7.03 GiB | 约 3.38 GiB |
| 纯文本生成速度 | 约 30.75 token/s | 约 31.61 token/s |

Q4 基本不节省显存，却明显增加内存占用；应使用 Q3 把内存留给 Agent。

### 运行注意事项

- 不要同时运行游戏、OBS、其他 CUDA/AI 程序或本地大模型。
- 不要同时打开大量视频/网页标签；如果 Edge 占用显存较多，可在浏览器设置中关闭硬件加速。
- 模型放在 NVMe SSD 上；Windows 虚拟内存保持系统自动管理，或预留 16GB 以上余量。
- `LLAMA_PREFETCH_LIMIT=512M` 要保留，避免过度预读。
- 摄像头默认关闭；需要时再用单帧或低频取帧，减少视觉编码压力。
- `DEEPSEEK_API_KEY` 留空即完全本地运行，不增加本地模型内存。

### 显存不足时的降级顺序

1. 先关闭其他占用显存的程序（浏览器视频页、游戏、OBS、其他 AI 服务）。
2. 把全双工主上下文从 `-c 8192` 降到 `-c 6144` 或 `-c 4096`（修改 `skydive/duplex.py` 的启动参数后重启控制台）。
3. 把截图任务上下文 `cp.n_ctx=4096` 降到 `2048`（修改 `skydive/omni-live.patch` 后重新编译 `omni-live.exe`）。
4. 保持 `-ctk q8_0 -ctv q8_0`，不要改成 `f16`。
5. 不要提高 `-b/-ub`、`-t` 或视觉编码的并发/尺寸参数。

## 快速开始

```powershell
git clone https://github.com/Cielo-y-Mar/skydive-local.git
cd skydive-local

py -3.11 -m venv .venv
. .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

copy .env.example .env
# 如果你的模型或二进制路径不同，请修改 .env。
python -m skydive.webapp --open
```

然后打开 <http://127.0.0.1:8765>，按 `Ctrl+F5`，点击 **开始对话并允许操作**，允许麦克风/摄像头权限后直接说话。需要停止正在执行的任务时，可说“停止操作”、点击 **只停操作**，或双击 `Esc`。

`start.cmd` 是 Windows 下的便捷启动脚本。

### 桌面悬浮前端（可选）

除了保留 Web 控制台，还可以使用原生桌面悬浮前端：

```powershell
python -X utf8 -m skydive.desktop_ui
```

或双击仓库根目录的 `start-desktop.cmd`。它会自动在后台启动/复用自己的本地 `webapp` 后端（不打开浏览器），然后显示：

- **顶部悬浮输入条**：左侧文字输入框，右侧依次是「语音」「发送」「退出」。
  - 「语音」：连接现有全双工语音会话，可连续说话；再点一次变为「停止语音」。
  - 「发送」/回车：先由本机 Q3 判断是普通聊天还是电脑任务；普通聊天（例如“你好，你是？”）直接把回答显示在输出框；明确的电脑任务才提交给同一个 runner。
- **右下角输出面板**：不遮挡主工作区，显示模型回复文本、模型判定的电脑任务、以及执行结果（`操作已完成`、`操作已停止`、`操作未完成` + 详细摘要）。
- 顶栏可按住 `⋮⋮` 拖动；右键顶栏可退出桌面悬浮前端；`Ctrl+Q` 也可退出。
- 顶部 `退出` 按钮可结束桌面前端；`退出` 会同时停止正在运行的语音会话。
- 语音输入复用现有 VoiceHub 全双工链路；文字任务复用 `/api/start` 和 `computer_use` runner；不会移除 Web 控制台。

### 本地目录布局

代码从环境变量读取路径（`start.cmd` 会加载 `.env`；如果直接运行 Python，请自行导出这些环境变量）：

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `SKYDIVE_OMNI_ROOT` | `./models` | 模型目录和 CUDA 运行时目录的根路径 |
| `SKYDIVE_OMNI_LIVE` | `./bin/omni-live.exe` | 已打补丁的全双工 Omni 服务端 |
| `SKYDIVE_OMNI_WORKER` | `./bin/omni_worker.exe` | 独立任务推理进程（无实时语音会话时使用） |
| `SKYDIVE_PORT` | `8765` | 本地控制台端口 |
| `SKYDIVE_DEEPSEEK_MODEL` | `deepseek-v4-pro` | 可选的云端规划模型 |
| `DEEPSEEK_API_KEY` | 空 | 可选；留空即完全本地运行 |

模型目录按如下结构放置：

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

请从官方来源下载 MiniCPM-o 5.5 权重并遵守其模型许可证。要构建 Omni 二进制，可基于 `llama.cpp-omni` fork（参考提交 `de250a9` 及其 Windows 补丁与 `tools/server`）：对 `tools/server/server-omni.cpp` 应用 `skydive/omni-live.patch`，编译启用 CUDA 的版本，并把输出放到 `bin/`。`skydive/omni_worker.cpp` 是独立任务推理进程的源码。

## 使用方法

### 语音

可以直接说：

- “帮我打开记事本，写一句你好世界并保存”
- “把当前页面往下滚动一点”
- “点击屏幕上关于主播人的视频”
- “停止操作” / 点击 **只停操作** / 双击 `Esc`

全双工模型直接听原始音频。当它判断这是一项电脑操作任务时，会输出 `【执行】...`；runner 收到模型自己给出的任务字符串后进入视觉执行回路。控制标记的遵循程度取决于模型对系统提示的执行情况——这也是本项目标记为实验性预览版的原因。

### 文字任务

使用控制台底部的文字输入框。默认情况下文字任务处于 **单步演练**（dry-run）模式；取消勾选“文字任务单步演练”后才会真正操作鼠标和键盘。执行时请观察预览画面和状态栏；紧急情况双击 `Esc`。

### 可选规划器

DeepSeek 只提供文字任务规划辅助。没有 `DEEPSEEK_API_KEY` 时，请把规划模式保持为 **仅本地**。启用后只发送任务文字和固定提示词，不包含截图或音频。

## 安全说明

本软件会向桌面注入真实的鼠标和键盘事件。请只在你自己控制的受信任环境中使用，先关闭敏感文档，并在执行自主任务时全程监督，保持急停方式触手可及。模型仍可能出错，或受到屏幕内容误导；请检查模型输出与日志。发送、删除、支付、登录等敏感操作走人工确认路径，不要用这个预览版进行无人值守操作。

## 测试

离线回归测试不涉及真实桌面输入、浏览器或网络：

```powershell
python -B -m skydive.test_conversation
```

当前预览版预期为 **20 项测试全部通过**。测试覆盖全双工 `【执行】`/`【停止】` 解析、OCR 候选 `click_id` 解析、动作校验、无变化/重复动作恢复、应用启动权限以及确定性辅助函数。

## 项目结构

```text
skydive/        全双工语音中枢、runner、OCR 定位、Web 控制台
computer_use/   截屏、感知 DPI 的 SendInput、窗口、OCR、标注
docs/           架构说明
tests           skydive/test_conversation.py
```

## 已知限制与路线图

- 目前只在特定 Windows 环境和 `omni-live` + MiniCPM-o 5.5 Q3 配置下验证；其他显卡/模型需要另行测试。
- 每步延迟主要来自本地 Q3 视觉推理（参考机器约 10–20+ 秒），加上按需 OCR（1280 像素长边每帧约 7 秒）。
- 修改系统提示后，需要重新验证全双工模型是否仍稳定遵循 `【执行】` 控制约定。
- 不同应用/窗口的前台检测和浏览器无障碍接口表现不一致；对可见文字目标，优先使用 OCR 候选定位。
- 仓库不包含模型权重、可执行二进制、API Key 或个人配置。

## 许可证

采用 **MIT + NO CLAUDE License（MITNC-1.0，SPDX: `LicenseRef-MITNC-1.0`）** — 见 [LICENSE](LICENSE)。这是 MIT 风格许可，但明确排除 Anthropic, PBC 及其关联方 / Claude 系统；其他用户仍可免费使用、修改、分发和商用。它属于源码可见许可证，不是 OSI 认可的开源许可证。许可文本改编自 [the-shop/mitnc v1.0](https://github.com/the-shop/mitnc/blob/v1.0/LICENSE)。第三方组件与模型权重仍遵循各自许可证，见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
