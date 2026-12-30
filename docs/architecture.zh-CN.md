# 架构说明（预览版）

```mermaid
flowchart TB
    U["用户语音"] --> WS["浏览器：麦克风 16 kHz PCM + 可选摄像头画面"]
    WS --> HUB["VoiceHub WebSocket"]
    HUB --> LIVE["omni-live / MiniCPM-o 5.5 Q3<br/>全双工：直接听音频 + 语音回复"]
    LIVE -->|"普通聊天文本/音频"| UI["控制台 + 浏览器播放语音"]
    LIVE -->|"模型自己生成的文本回复"| PARSE["duplex.py parse_control_reply()"]
    PARSE -->|"【执行】任务"| START["webapp /api/start (voice_direct)"]
    PARSE -->|"【停止】/停止操作"| STOP["session.request_stop()"]
    PARSE -->|"没有控制标记"| UI
    TASK["文字任务框"] --> RUN
    START --> RUN["runner.run(task)"]
    RUN --> PLAN["make_plan()：本地确定性步骤 + 可选 DeepSeek 规划"]
    RUN --> LOOP["computer_use 回路（语音最多 20 步 / 文字最多 25 步）"]
    LOOP --> CAP["截屏；降采样 + 坐标网格"]
    CAP --> OCR["RapidOCR 识别可见文字候选 E1…En"]
    OCR --> Q3V["Q3 视觉决策：共享 omni-live /skydive/infer<br/>或独立 omni_worker.exe"]
    Q3V --> VAL["parse_action + 校验动作与坐标"]
    VAL --> GUARD["权限 / 重复无效 / 危险输入 / 过期输入 闸门"]
    GUARD --> ACT["engine.act()：SendInput 键鼠；click_id → OCR 中心；launch"]
    ACT --> SET["等待界面稳定；比较前后帧"]
    SET -->|"把有无变化/错误写回历史"| LOOP
    LOOP -->|"done / failed / stopped"| STATE["skydive_session：state.json、plan.json、runner.log、voice_events.log"]
    STATE --> POLL["浏览器轮询 /api/status → 显示 / speechSynthesis 播报结果"]
    STOP --> STATE
```

## 关键设计

1. **唯一的语音理解模型。** 全双工 MiniCPM-o 直接听原始音频：既负责日常对话，也在需要操作时输出控制标记；旧的 Whisper 入口已禁用，不再加载第二套 ASR。
2. **模型自己的文本就是控制通道。** `skydive/duplex.py` 里的 `parse_control_reply()` 解析 `【执行】…`、`执行：…`、`[执行]…` 或停止回复；没有控制标记的文本只当普通聊天，绝不触发操作。
3. **视觉定位独立于语音。** `skydive/runner.py` 截屏后用 OCR 给可见文字编号，再让 Q3 给出单个 JSON 动作；`click_id` 直接换算成 OCR 框中心的物理像素坐标。
4. **闭环执行。** 每个动作执行后等待界面稳定，记录画面是否有变化；重复且无效果的动作会被跳过，历史再反馈给下一次模型调用。
5. **安全层。** stop.flag 检查、双击 Esc 守护、键鼠空闲暂停、语音动作权限闸门、危险文本拦截、应用启动白名单、有限重试和最大步数。
