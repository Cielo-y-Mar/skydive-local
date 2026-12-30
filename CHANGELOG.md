# Changelog / 更新日志

## v2.0.0 — 2026-12-31

### 中文

**首个 2.0 版本：本地全双工语音 + 桌面悬浮前端 + 通用 computer-use**

- **原生桌面悬浮前端**：顶部常驻输入条（左侧文字输入，右侧「语音」「发送」两个按钮），右下角非遮挡输出面板；不需要打开浏览器，后台自动复用本地 Web 服务；支持拖动、右键退出、`Ctrl+Q`。
- **语音输入**：连接现有全双工 VoiceHub，可连续说话；模型语音回复直接播放在桌面端，同时把文本显示在输出框。
- **文字输入**：新增聊天/任务分流。像“你好，你是？”这类普通聊天由本机 Q3 直接回答；明确的电脑任务继续交给 runner。输出框显示模型判定和执行结果。
- **全双工模型直接控制**：主语音控制链不再使用 Whisper；模型输出 `【执行】<完整任务>` 或 `【停止】` 驱动 runner；修复了模型分段输出时控制标记被截断的问题。
- **通用 computer-use 回路**：截屏 + 坐标网格 + RapidOCR 候选 `E1…En` + `click_id` 精确点击 + `computer_use` 键鼠注入 + 画面稳定/变化检测 + 无效动作与重复动作恢复。
- **安全栏杆**：双击 Esc 急停、停止标志、权限闸门、危险输入拦截、输入空闲暂停、有限重试、最大步数。
- **文档**：中英文 README、中文/英文架构说明、32GB 内存 + RTX 4060 8GB 参考配置与降级顺序、面向 AI Coding Agent 的 `README-AIAGENT.md`。
- **许可证**：MIT + NO CLAUDE License（MITNC-1.0，`LicenseRef-MITNC-1.0`）。
- **测试**：20 项离线回归测试通过；全双工控制标记使用真实合成音频验证；OCR `click_id` 使用真实 Q3 干跑验证。

### English

**First 2.0 release: local full-duplex voice + desktop floating UI + general computer-use**

- **Native desktop floating front-end**: an always-on-top input bar (text input on the left; Voice and Send buttons on the right) plus a non-intrusive bottom-right output panel. No browser window is required; it starts/reuses the local web backend in the background. Drag, right-click quit, and `Ctrl+Q` are supported.
- **Voice input**: connects to the existing full-duplex VoiceHub for continuous speech; model voice audio plays on the desktop while text replies appear in the output panel.
- **Typed input**: new chat-vs-task routing. Ordinary chat such as “你好，你是？” is answered directly by local Q3; explicit computer tasks go to the runner. The output panel shows model decisions and execution results.
- **Full-duplex model control**: Whisper is removed from the main voice-control path. The model emits `【执行】<full task>` or `【停止】` to drive the runner; fixed truncation of control markers when the model streams text in multiple fragments.
- **General computer-use loop**: screenshot + coordinate grid + RapidOCR candidates `E1…En` + precise `click_id` clicks + `computer_use` SendInput + UI-settle/frame-diff verification + no-op/duplicate recovery.
- **Safety rails**: double-Esc emergency stop, stop flag, permission gates, dangerous-input blocking, input-idle pause, bounded retries, max steps.
- **Docs**: English/Chinese READMEs, bilingual architecture notes, 32GB RAM + RTX 4060 8GB reference configuration with VRAM fallback order, and `README-AIAGENT.md` for AI coding agents.
- **License**: MIT + NO CLAUDE License (MITNC-1.0, `LicenseRef-MITNC-1.0`).
- **Tests**: 20 offline regression tests pass; full-duplex control markers verified with real synthetic audio; OCR `click_id` verified with a real Q3 dry-run.
