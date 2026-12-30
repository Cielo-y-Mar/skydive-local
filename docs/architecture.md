# Architecture (preview)

```mermaid
flowchart TB
    U["User voice"] --> WS["Browser: mic 16 kHz PCM + optional camera frames"]
    WS --> HUB["VoiceHub WebSocket"]
    HUB --> LIVE["omni-live / MiniCPM-o 5.5 Q3<br/>full-duplex: hears audio + replies with voice"]
    LIVE -->|"normal chat text/audio"| UI["Console + browser audio"]
    LIVE -->|"model text reply"| PARSE["duplex.py parse_control_reply()"]
    PARSE -->|"【执行】task"| START["webapp /api/start (voice_direct)"]
    PARSE -->|"【停止】/停止操作"| STOP["session.request_stop()"]
    PARSE -->|"no marker"| UI
    TASK["Text task form"] --> RUN
    START --> RUN["runner.run(task)"]
    RUN --> PLAN["make_plan(): local deterministic steps + optional DeepSeek planner"]
    RUN --> LOOP["computer_use loop (max 20 voice / 25 text steps)"]
    LOOP --> CAP["Screenshot; downscale + coordinate grid"]
    CAP --> OCR["RapidOCR visible text candidates E1…En"]
    OCR --> Q3V["Q3 vision decision via shared omni-live /skydive/infer<br/>or standalone omni_worker.exe"]
    Q3V --> VAL["parse_action + validate action/coordinates"]
    VAL --> GUARD["permission / duplicate-no-effect / danger / stale-input gates"]
    GUARD --> ACT["engine.act(): SendInput keyboard/mouse; click_id → OCR center; launch"]
    ACT --> SET["wait for UI settle; diff frames"]
    SET -->|"changed/no-change/error history"| LOOP
    LOOP -->|"done / failed / stopped"| STATE["skydive_session state.json, plan.json, runner.log, voice_events.log"]
    STATE --> POLL["browser /api/status poll → display / speechSynthesis result"]
    STOP --> STATE
```

## Key design choices

1. **One speech-understanding model.** Full-duplex MiniCPM-o hears raw audio and both chats and emits control markers. The legacy Whisper endpoint is disabled; no second ASR is loaded.
2. **The model's text is the control channel.** `parse_control_reply()` in `skydive/duplex.py` reads `【执行】…`, `执行：…`, `[执行]…` or stop replies. Non-marker text is ordinary chat and never executes anything.
3. **Vision grounding is separate from speech.** `skydive/runner.py` captures the screen, OCR-indexes visible labels, and asks Q3 for one JSON action. `click_id` resolves to the OCR box center in physical pixels.
4. **Closed-loop execution.** After each action the loop waits for UI stability, records whether pixels changed, rejects repeated no-effect actions, and reports history to the next model call.
5. **Safety layers.** Stop flag checks, double-Esc guard, input-idle pause, per-voice permission gate, dangerous text block, launch allow-list, bounded retries and max steps.
