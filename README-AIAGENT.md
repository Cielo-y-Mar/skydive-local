# README-AIAGENT.md — 给 AI Agent 的自动安装指南

[English](README.md) | [简体中文](README.zh-CN.md) | **🤖 AI Agent 专用**

> **读者：** 在用户本机帮忙下载、安装、配置本项目的 AI Coding Agent（Claude Code、Codex、Cursor、DeepSeek 等）。
> **目标：** 尽量少让用户手工操作，把项目安装到可启动、可验证的状态。
> **不要跳过验证，不要假装下载成功，不要编造文件路径或命令结果。**

---

## 0. 给 AI Agent 的执行原则

1. 先做环境检查，再开始下载；每一步都用工具确认结果。
2. 默认目标机器：**Windows 10/11 x64 + 32GB 内存 + RTX 4060 8GB（8188 MiB）+ NVIDIA 驱动**。其他硬件也可以试，但必须降低预期或缩小上下文。
3. **必须用 Q3 模型**：`MiniCPM-o-5_5-mix_q3gud_im.gguf`（约 14.8 GB）。不要擅自换成 Q4_K_M（20.2 GB）：32GB 内存的余量会非常小。
4. 大文件/大依赖下载前先看剩余磁盘空间；模型权重约 18 GB，加上依赖和临时文件建议至少预留 **35–40 GB**。
5. 只从**官方或可信来源**下载模型和二进制：模型官方页、上游 `OpenBMB/llama.cpp-omni` 仓库、NVIDIA 官方 CUDA 组件、本项目 GitHub Releases（如果以后有）。不要执行来路不明的下载脚本，不要从来路不明的镜像下载 `.exe`。
6. 不要把 API Key、token、个人绝对路径写进仓库或日志；不要把模型、`bin/*.exe`、`_pylibs`、`skydive_session` 提交到 Git。
7. 本项目的语音控制标记是 `【执行】` / `【停止】`；主流程**不使用 Whisper / faster-whisper**。不要为了解决无回复而重新接入 Whisper。
8. 真实键鼠操作需要用户现场监督；首次测试让用户确认，保持 `Esc` 急停可用。

如果你不能确定某个模型文件或二进制的来源，**停下来向用户报告缺失项和原因**，不要用随机文件拼凑。

---

## 1. 项目信息

- 仓库：`https://github.com/Cielo-y-Mar/skydive-local`
- 许可：MIT + NO CLAUDE License（MITNC-1.0，`LicenseRef-MITNC-1.0`）
- 架构与功能：见 [README.zh-CN.md](README.zh-CN.md) 和 [docs/architecture.zh-CN.md](docs/architecture.zh-CN.md)
- 语音模型：MiniCPM-o 5.5 Q3（GGUF 混合量化）
- 语音控制：全双工 `omni-live.exe`，没有 Whisper 主链
- 视觉决策：同一份 Q3 权重，通过 `/skydive/infer` 或独立 `omni_worker.exe`
- 控制台：`http://127.0.0.1:8765`

---

## 2. 目标目录结构

让用户把项目克隆到一个**路径不含空格和中文字符**的目录（例如 `C:\AI\skydive-local`），然后按以下布局准备文件：

```text
skydive-local/
├─ skydive/
├─ computer_use/
├─ docs/
├─ requirements.txt
├─ .env.example
├─ .env                       ← 本地创建，不提交
├─ models/                    ← 需要下载/准备
│  ├─ MiniCPM-o-5_5-gguf/
│  │  ├─ MiniCPM-o-5_5-mix_q3gud_im.gguf
│  │  ├─ vision/MiniCPM-o-5_5-vision-F16.gguf
│  │  ├─ audio/...
│  │  ├─ tts/...
│  │  └─ token2wav-gguf/...
│  └─ omni-win-cuda/
│     ├─ cudart64_12.dll
│     ├─ cublas64_12.dll
│     ├─ cublasLt64_12.dll
│     └─ default_ref_audio.wav
└─ bin/                       ← 二进制需要准备
   ├─ omni-live.exe
   └─ omni_worker.exe
```

---

## 3. 第一步：机器检查

在 PowerShell 中执行并查看结果：

```powershell
Get-CimInstance Win32_ComputerSystem | Select-Object TotalPhysicalMemory
Get-CimInstance Win32_Processor | Select-Object Name,NumberOfLogicalProcessors
Get-PSDrive C | Select-Object Used,Free
python --version
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
```

通过条件：

- Windows x64、Python 3.11（更高版本可尝试，但先以 3.11 为准）
- 内存约 32GB（16GB 不足以同时跑模型 + 浏览器 + Agent，直接告知用户不推荐）
- NVIDIA 显卡 8GB 显存（RTX 4060 Laptop 8GB 是本项目参考配置）
- C 盘/项目盘可用空间至少 35–40GB

如果缺少 Python、Git 或 NVIDIA 驱动，先安装/更新并向用户报告版本；不要在不确认显卡的情况下下载 15GB 模型。

---

## 4. 第二步：克隆项目并安装 Python 依赖

```powershell
git clone https://github.com/Cielo-y-Mar/skydive-local.git
cd skydive-local

py -3.11 -m venv .venv
. .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

验证离线测试（不需要模型，不会操作键鼠）：

```powershell
python -B -m skydive.test_conversation
```

预期输出：`Ran 20 tests ... OK`。如果失败，先解决依赖/源码问题，不要继续下载模型。

---

## 5. 第三步：下载模型权重

### 5.1 必须使用的文件

从官方模型来源获取 MiniCPM-o 5.5 权重，并遵守其模型许可证：

- 官方模型页：<https://huggingface.co/openbmb/MiniCPM-o-5_5>
- 也请检查该模型卡中链接的官方 GGUF / ModelScope 下载来源（模型卡可能更新）。

将文件放到：

```text
models/MiniCPM-o-5_5-gguf/MiniCPM-o-5_5-mix_q3gud_im.gguf
models/MiniCPM-o-5_5-gguf/vision/MiniCPM-o-5_5-vision-F16.gguf
models/MiniCPM-o-5_5-gguf/audio/...
models/MiniCPM-o-5_5-gguf/tts/...
models/MiniCPM-o-5_5-gguf/token2wav-gguf/...
```

### 5.2 给 Agent 的下载规则

1. 先通过 Hugging Face API 或模型卡页面核对仓库/文件清单，优先用 `huggingface_hub` 的 `snapshot_download` 或官方的 `huggingface-cli download`（如已安装）。
2. 需要的精确文件名：
   - 主模型：`MiniCPM-o-5_5-mix_q3gud_im.gguf`（约 14.8 GB）
   - 视觉：`vision/MiniCPM-o-5_5-vision-F16.gguf`（约 1.06 GB）
   - 其余 `audio/`、`tts/`、`token2wav-gguf/` 目录按模型卡/权重包完整下载（总计约 2.3 GB）
3. 如果官方模型卡没有直接列出 `MiniCPM-o-5_5-mix_q3gud_im.gguf`：
   - 查找模型卡中指向的官方 GGUF 仓库或发布包；
   - 若仍找不到，**向用户询问这份 GGUF 的来源**，不要随便用社区随机量化文件替代；
   - 绝对不要改用 Q4_K_M 来“凑合”，它不适合 32GB + 8GB 配置。
4. 下载完成后检查大小并在上游提供校验和时核对 SHA256；把实际文件名、大小、来源记录到最终报告中。

---

## 6. 第四步：准备 CUDA 运行时和参考音频

需要出现在 `models/omni-win-cuda/`：

```text
cudart64_12.dll
cublas64_12.dll
cublasLt64_12.dll
default_ref_audio.wav
```

来源建议：

- `cudart64_12.dll`、`cublas64_12.dll`、`cublasLt64_12.dll`：来自与本机 NVIDIA 驱动匹配的 **CUDA 12.x 运行时 / cuBLAS 官方安装**，或项目作者提供/说明的 `omni-win-cuda` 运行库包。不要从不明 DLL 下载站下载。
- `default_ref_audio.wav`：Omni 默认参考音色音频，随上游 Omni 运行包/参考配置提供。仓库不附带它；如果用户找不到，请向用户/项目维护者询问来源，不要用随机音频替代。
- 三个 DLL 必须能被 `bin/omni-live.exe` 的加载器找到（放在 `models/omni-win-cuda/`，由 `duplex.py` 加入子进程 `PATH`）。

---

## 7. 第五步：准备 `bin/omni-live.exe` 和 `bin/omni_worker.exe`

仓库**不包含可执行文件**。先检查本项目 GitHub Releases 是否提供已构建资产：

```powershell
gh release list -R Cielo-y-Mar/skydive-local
```

### 7.1 如果 Releases 有对应资产

下载 `omni-live.exe`、`omni_worker.exe` 到 `bin/`，核对发布页的校验和（如有），并确认它们的构建提交/模型版本与当前仓库兼容。

### 7.2 如果需要从源码构建 `omni-live.exe`

上游 fork：<https://github.com/OpenBMB/llama.cpp-omni>（参考提交 `de250a9`）。

需要：Visual Studio 2022 C++ 工具链、CMake、Ninja 或 VS generator、**CUDA Toolkit 12.x（含 nvcc）**、足够磁盘空间。

```powershell
git clone https://github.com/OpenBMB/llama.cpp-omni.git
cd llama.cpp-omni
git checkout de250a9
git apply "<skydive-local路径>\skydive\omni-live.patch"

cmake -S . -B build -G "Visual Studio 17 2022" -A x64 `
  -DGGML_CUDA=ON -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF
cmake --build build --config Release --target llama-omni-server --parallel 8
```

构建成功后找到生成的 `llama-omni-server.exe`，复制为：

```text
skydive-local/bin/omni-live.exe
```

> 说明：补丁文件 `skydive/omni-live.patch` 是相对 `tools/server/server-omni.cpp` 的补丁，其中新增了 `/skydive/infer` 任务上下文；如果 `git apply` 失败，不要强行改源码，报告给用户/维护者。
> 如果本机没有 nvcc 或 VS2022 C++ 工具链，先安装或停止构建并告知用户，不要下载不明预编译 exe。

### 7.3 `omni_worker.exe`

`skydive/omni_worker.cpp` 是**无实时语音会话时**独立执行截图任务的 worker 源码。它需要基于同一套 `llama.cpp-omni` CUDA 构建的静态/动态库进行编译，**仓库不附带编译好的 exe**。如果 Releases 没有该文件：

- 按 `omni_worker.cpp` 的 include/链接需求用同一构建环境编译；
- 如果无法可靠编译，可以先只验证语音全双工路径（语音会话进行时任务推理走共享的 `omni-live`），但要明确告诉用户文字任务在没有 `omni_worker.exe` 时不可用；
- 不要用假文件或旧版本 exe 冒充。

---

## 8. 第六步：配置 `.env`

在项目根目录复制 `.env.example` 为 `.env`，默认内容已经适配本目录布局：

```text
SKYDIVE_OMNI_ROOT=./models
SKYDIVE_OMNI_LIVE=./bin/omni-live.exe
SKYDIVE_OMNI_WORKER=./bin/omni_worker.exe
SKYDIVE_PORT=8765
DEEPSEEK_API_KEY=
SKYDIVE_DEEPSEEK_MODEL=deepseek-v4-pro
```

- 如果文件放到其他位置，把相对路径改成实际绝对路径（注意不要提交到 Git）。
- `DEEPSEEK_API_KEY` 留空 = 完全本地运行；只有用户明确要启用云端规划时才填写，不要在终端回显密钥。
- `skydive/duplex.py` 中 `omni-live.exe` 的参数必须保持默认的 8GB 显存优化配置：

```text
-ngl 99 --cpu-moe -fa on -ctk q8_0 -ctv q8_0 -c 8192 -b 256 -ub 128 -t 8
```

不要擅自去掉 `--cpu-moe` 或改成 `f16`。显存不足时的降级步骤见 README 的“参考硬件配置”章节。

---

## 9. 第七步：启动与验收

### 9.1 启动

```powershell
. .\.venv\Scripts\Activate.ps1
python -m skydive.webapp --open
```

或双击 `start.cmd`。浏览器打开 <http://127.0.0.1:8765>。

用工具验证服务：

```powershell
(Invoke-WebRequest -Uri "http://127.0.0.1:8765/api/status").Content
(Invoke-WebRequest -Uri "http://127.0.0.1:8765/api/talk").Content
```

期望：

- `/api/status` 返回 JSON，`status` 为 `armed` 等状态，而不是连接失败；
- `/api/talk` 返回 `{"url":"ws://127.0.0.1:.../..."}`；
- 页面能打开语音/控制台界面。

### 9.2 让用户做的真实语音测试

在用户同意并监督下：

1. 点击 **开始对话并允许操作**，允许麦克风权限。
2. 先说“你好”，应听到模型语音回复（不是 Whisper 转写）。
3. 再说一个简单安全任务，例如“帮我打开记事本，写一句你好世界”（首次建议有人值守）。
4. 紧急停止：说“停止操作” / 点击 **只停操作** / 双击 `Esc`。

### 9.3 日志验收位置

- `skydive_session/voice_events.log`：应看到 `voice session start`、`backend ready on port ...`、`ws event kind=text`、`model text: ...` 等；若模型输出操作请求，应看到类似 `【执行】...` 的文本和 `launch task: ...`。
- `skydive_session/runner.log`：应看到 `执行计划`、`第N步`、`click_id→click` 或 `任务开始` 等。
- `skydive_session/state.json`：最终状态 `done` / `failed` / `stopped`。

如果 `voice_events.log` 显示 `ready` 但只有 `listen`、没有 `text`，先检查系统提示是否仍为仓库中的全双工控制约定、模型是否加载成功、显卡是否 OOM；**不要接回 Whisper**，记录日志并报告。

---

## 10. 常见问题与处理

| 现象 | 优先检查 | 处理 |
|---|---|---|
| `omni-live.exe` 启动失败/缺少模型 | `bin/`、`models/` 是否完整 | 按上面布局补齐；不要启动空的占位文件 |
| CUDA out of memory / 启动崩溃 | 其他 GPU 程序、上下文大小 | 关闭视频页/游戏/OBS/其他 AI；把 `-c 8192` 降至 `6144` 或 `4096`；必要时把 `omni-live.patch` 的任务上下文 `4096` 降至 `2048` 后重编 |
| 测试 `ModuleNotFoundError` | 虚拟环境是否激活、依赖是否安装 | 激活 `.venv` 并 `pip install -r requirements.txt` |
| 语音会话 ready 但没有回复 | `voice_events.log`、模型加载/显存 | 检查显存与 `omni-live` 参数；确认只运行一个语音会话；重启控制台后重试 |
| 模型只聊天不操作 | 全双工系统提示与 `voice_events.log` 的模型文本 | 确认回复是否带 `【执行】`；不要把 `/api/understand` 接回 Whisper；保留日志报告 |
| OCR 很慢/无法定位 | `rapidocr_onnxruntime` 是否安装成功 | 重新 `pip install -r requirements.txt`；不装 OCR 也可运行但只能退回坐标点击 |
| 文字任务不执行 | 是否仍在单步演练、`bin/omni_worker.exe` 是否存在 | 取消勾选“文字任务单步演练”，并在有语音会话时用语音触发以共享 `omni-live` |
| 屏幕核验 PowerShell 脚本失败 | 前台窗口/UIA 可用性 | 改用通用 OCR `click_id` 路径；让用户保持目标窗口在前台 |

---

## 11. 交付给用户的报告模板

Agent 完成后请用简洁中文汇报：

```text
环境：
- 系统 / Python：
- GPU / 显存 / 内存：
- 项目目录：

已准备：
- Python 依赖：OK / 失败（原因）
- 离线测试：20/20 OK（或失败详情）
- 模型权重：路径 / 大小 / 来源 / 校验和（如有）
- omni-win-cuda：文件是否齐全 / 来源
- omni-live.exe：预编译下载 / 自行编译（提交）/ 缺失
- omni_worker.exe：预编译下载 / 自行编译 / 缺失（影响）
- .env：已配置（不显示密钥）

服务状态：
- /api/status：
- /api/talk：
- 用户语音测试结果 / 日志位置：

未解决或需要用户提供的内容：
```

---

## 12. 与本指南配套的文档

- [README.zh-CN.md](README.zh-CN.md) — 中文使用说明、32GB + RTX 4060 8GB 配置、降级顺序
- [README.md](README.md) — English README
- [docs/architecture.zh-CN.md](docs/architecture.zh-CN.md) — 全双工语音与 computer-use 回路
- [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) — 第三方许可与权重来源说明
- [LICENSE](LICENSE) — MIT + NO CLAUDE License (MITNC-1.0)
