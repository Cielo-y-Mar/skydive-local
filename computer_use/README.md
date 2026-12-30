# computer_use — 轻量级 Windows Computer-Use 工具包

零外部依赖（仅需 `mss` + `Pillow`，本机已装），用 ctypes 直调 Windows API 实现 Codex 式"截屏→决策→注入输入→验证"循环。

## 快速开始

```powershell
# 截屏
python -m computer_use.cli screenshot -o shot.png

# 列出可见窗口
python -m computer_use.cli windows

# 点击坐标 (100, 200)
python -m computer_use.cli click 100 200

# 输入文字（支持中文）
python -m computer_use.cli type "你好世界"

# 按键 / 组合键
python -m computer_use.cli key enter
python -m computer_use.cli hotkey ctrl s

# 滚动（正数向上）
python -m computer_use.cli scroll 3

# 激活窗口（标题子串匹配）
python -m computer_use.cli activate "记事本"

# 安全冒烟测试：打开记事本→打字→截图→关闭
python -m computer_use.cli demo
```

## Python API

```python
from computer_use import capture, input as inp, window, dpi
from computer_use.engine import ComputerUseEngine, LoopConfig

# 底层原语
dpi.set_dpi_awareness()          # 高 DPI 屏必须先调一次
img = capture.grab()             # PIL Image，全屏
capture.save(img, "out.png")
inp.click(500, 300)              # 左键单击
inp.type_text("hello")           # Unicode 输入
inp.hotkey(0x11, 0x43)           # Ctrl+C
window.find_window("记事本")      # 按标题找窗口
window.activate(hwnd)            # 置前

# 高层循环引擎
engine = ComputerUseEngine(LoopConfig(max_steps=10, dry_run=False))
def decide(step, history):
    if step > 5: return None     # 停止条件
    return {"action": "click", "x": 100, "y": 200}
engine.run_loop(decide, goal="示例任务")
```

## 模块说明

| 模块 | 职责 |
|---|---|
| `dpi.py` | Per-Monitor DPI 感知 + 坐标缩放（高 DPI 屏必须） |
| `capture.py` | mss 截屏（全屏/区域/指定窗口）、base64 编码供视觉模型 |
| `input.py` | SendInput 鼠标键盘注入（点击/拖拽/滚动/Unicode 文本/组合键） |
| `window.py` | EnumWindows 枚举、标题查找、激活、关闭 |
| `engine.py` | 循环编排：截屏→decide 回调→act→再截屏验证，带历史记录 |
| `annotate.py` | 给模型截图叠加淡色坐标网格与刻度，帮助视觉定位 |
| `ocr.py` | 可选 RapidOCR 文字定位：`click_text` 把“可见文字”解析成屏幕中心坐标；按需调用，依赖在项目根 `_pylibs` |
| `cli.py` | 命令行入口 + demo 冒烟测试 |

## 安全注意

- **不要在生产环境无人值守跑**：输入注入会真实控制你的鼠标键盘
- `dry_run=True` 模式只记录动作不执行，适合调试决策逻辑
- 避免对系统关键进程（explorer.exe、csrss 等）操作
- 随时 Ctrl+C 可中断循环

## 与 Codex computer-use 的对应关系

| Codex 内置能力 | 本工具包等价物 |
|---|---|
| 截屏 | `capture.grab()` / CLI `screenshot` |
| UI 元素检测 | ❌ 无（纯坐标模式；可后续加 UIA 增强） |
| 鼠标键盘注入 | `input.*` / CLI `click/type/key/hotkey/scroll` |
| 循环验证 | `engine.run_loop()` + 每步自动截图 |
| 视觉决策 | 由调用方（我/其他模型）看图决定下一步 |

## 后续可扩展

- **UIA 增强**：用 Windows UI Automation COM 接口读取控件树，精确定位按钮/输入框（无需装库）
- **MCP server**：把 CLI 包成 MCP tool，让任何 MCP host 都能调
