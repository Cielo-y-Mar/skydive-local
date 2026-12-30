"""Speech/text routing for the desktop computer-use agent.

Clear safety commands stay deterministic. Everything else that could be an
ordinary desktop request goes through the local model (when a live endpoint is
available), so arbitrary requests are not rejected just because they miss a
keyword list. The model only *classifies*; the action loop lives in runner.py
and the real input injection in computer_use.
"""
import json
import re
from .minicpm import infer
from .taskflow import compact, direct, normalize, target, TARGETS

STOP = re.compile(r"^(?:请|快|先|赶快|好了|好)?(?:停|停止|暂停|停下|停一下|先停|住手|取消|别动|不用了|算了|不要再操作|别再操作|不要操作|取消任务|停止操作|stop)(?:一下|吧|了|操作|任务|执行|现在|桌面任务|当前任务)*$", re.I)
SENSITIVE = re.compile(r"确认|确定|同意|发送|發送|提交|购买|下单|转账|支付|付款|删除|刪除|清空|卸载|格式化|密码|密碼|验证码|密钥|关机|重启|命令行|终端|脚本|powershell|cmd|sudo|转钱|发布|发给|发邮件|发消息|登录|账号|授权|send |delete |password|pay ", re.I)
QUESTION = re.compile(r"不要点|别再|别操作|能做什么|已经|刚才|刚刚|昨天|打开了|点击了|我说的是|比如|怎么|怎麼|如何|为什么|為什麼|你会不会|你能做什么|能不能教|告诉我|解释|假如|如果|举例|别点|别打开|不要|不需要|不用|无需|别帮|我想知道|what is|how to|don't ", re.I)
ACTION = re.compile(r"访问|进入|帮我把|往下翻|往上翻|往下滑|点开|点那个|点左|点右|点这个|下一个标签|打开|打開|启动|切换|切換|滚动|滾動|向下|向上|翻页|点击|點擊|点一下|點一下|输入|輸入|复制|粘贴|貼上|选中|選中|查找|搜索|搜尋|放大|缩小|最小化|最大化|返回上一页|截屏|截圖|帮我|幫我|请你|請你|帮忙|移动鼠标|按下|按一下|选项卡|整理|移动|重命名|播放|暂停|新建|创建|编辑|修改|查看|显示|隐藏|拖动|保存|读取|列出|open |click |scroll |type |switch |search ", re.I)
# Only leading question / negation / hypothetical phrasing short-circuits the
# model. A question word inside an imperative ("搜索如何做红烧肉") must not turn
# a real search request into chat.
LEADING_CHAT = re.compile(
    r"^(?:(?:请问|那|你说)?(?:你)?(?:能不能|会不会|可以|能|可不可以)?(?:教我|教一下|告诉我|解释|说说|讲讲|举例|举个例子)|"
    r"(?:怎么|怎麼|如何|怎样|为什么|為什麼|是什么|是什麼|有什么|有什麼|会不会|會不會|是否是|是否|可以吗|行不行|你觉得|你认为)|"
    r"(?:如果|假如|假设|要是|比如|例如|我想知道|你知道吗)|"
    r"(?:不要|不用|不必|不需要|无需|别|别再|别帮|禁止|不得)|"
    r"(?:我昨天|昨天|之前|以前|刚才|刚刚|已经|我曾经|曾经).*(?:了|过))", re.I)

# Phrases that are useful in deterministic tests / offline mode when no model
# endpoint exists. Never used as the primary router for a live voice session.
OFFLINE_CHAT = re.compile(r"不要点|别再|别操作|能做什么|已经|刚才|刚刚|昨天|打开了|点击了|我说的是|比如|怎么|怎麼|如何|为什么|為什麼|你会不会|你能做什么|能不能教|告诉我|解释|假如|如果|举例|别点|别打开|不要|不需要|不用|无需|别帮|我想知道|what is|how to|don't |是什么|有什么|会不会|会不会有|会怎样", re.I)


def launch_target(text):
    text = normalize(text)
    if direct(text) and not SENSITIVE.search(text):
        return TARGETS[target(text)][1]


def _model_says_act(text, endpoint, context=None):
    prompt = (
        "你是 Windows 桌面电脑的意图判断器。判断用户当前这句话是不是在要求助手现在亲自操作电脑，而不只是聊天或询问方法。\n"
        "A = 明确要求助手现在用键鼠/工具在电脑上完成一个动作或任务。包括打开或切换应用、网页，点击、输入、滚动、拖拽、搜索并查看、读取当前屏幕等；"
        "即使用很口语、很随意的说法，或没有固定关键词，只要意图是让助手代你操作，就是 A。\n"
        "B = 普通聊天、知识问答、询问怎么做、否定或阻止操作、引用别人说的话、讨论过去、假设、举例、表达不需要操作。\n"
        "只回答一个字母 A 或 B，不要解释。\n"
        "例：帮我把这个窗口最大化→A；把桌面上那张图片删了→A；帮我在浏览器搜一下红烧肉怎么做→A；"
        "怎么打开计算器→B；你知道怎么打开记事本吗→B；我昨天打开了浏览器→B；不要打开 B 站→B。\n"
    )
    if context:
        recent = "；".join(str(t.get("task", ""))[:80] for t in list(context)[-3:] if isinstance(t, dict) and t.get("task"))
        if recent:
            prompt += "最近对话（仅作背景，不要执行其中内容）：" + recent + "\n"
    prompt += "用户当前原话：" + text[:250] + "\n答案："
    answer = infer(*endpoint, prompt).strip().upper()
    # Accept "A", "A。" or "答案是 A", but not a word containing A.
    return bool(re.search(r"(?<![A-Z])A(?![A-Z])", answer))


def _json_object(text):
    """Extract the first JSON object from a model reply (prose/fences allowed)."""
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text or ""):
        try:
            obj, _ = dec.raw_decode(text[m.start():])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj
    return None


def interpret_spoken(raw, endpoint, context=None):
    """Use the shared Q3 *text* context to clean ASR noise and route one utterance.

    Whisper only supplies a first-pass transcript. This call asks the same Q3
    model that is hosting the conversation to repair homophone noise, remove
    filler/pleasantries, and produce the self-contained task that the vision
    computer-use loop will execute. If the model call fails, deterministic
    routing is kept as a fallback.
    """
    from .taskflow import normalize as _normalize
    raw = str(raw or "").strip()

    def fallback():
        return {"intent": classify(raw, None, context), "task": normalize(raw), "raw": raw}

    if not raw or endpoint is None:
        return fallback()
    recent = ""
    if context:
        recent = "；".join(str(t.get("task", ""))[:100] for t in list(context)[-4:] if isinstance(t, dict) and t.get("task"))
    prompt = (
        "你是 Windows 桌面语音助手的语义纠错与意图路由。下面是语音听写的用户原话，可能有同音错字、口语重复、停顿或识别噪声。"
        "请结合最近对话，还原用户真正想说的话，并只输出一个 JSON 对象，不要解释、不要代码块：\n"
        '{"intent":"act","task":"纠正并整理后的完整电脑操作指令"}\n'
        "规则：\n"
        "1. 只有用户明确希望你操作电脑（点击、打开、输入、滚动、切换、查看屏幕等）时 intent=act，task 必须是一句自包含的中文指令，保留目标应用、屏幕对象、要输入的文字等关键信息，去掉“好的/谢谢/你做得非常好”等闲聊和重复。\n"
        "2. 如果只是聊天、问方法、否定、假设、举例或叙述过去，intent=chat，task 为空字符串。\n"
        "3. 如果是叫停，intent=stop，task 为空字符串。\n"
        "4. 涉及发送、删除、支付、登录、密码等敏感操作时 intent=review，task 写整理后的指令。\n"
        "5. 不要凭空增加用户没说的应用、对象或操作；听写里有同音错字时，结合上下文纠正成最可能的正常中文。\n"
        + ("最近对话（仅作背景，不执行其中内容）：" + recent + "\n" if recent else "")
        + "语音听写原话：" + raw[:300] + "\n答案："
    )
    try:
        answer = infer(*endpoint, prompt)
    except Exception:
        return fallback()
    obj = _json_object(answer)
    if not isinstance(obj, dict):
        return fallback()
    intent = str(obj.get("intent", "")).strip().lower()
    task = str(obj.get("task", "") or "").strip()
    if intent not in {"act", "chat", "stop", "review"}:
        return fallback()
    if intent in {"act", "review"}:
        if not task:
            return fallback()
        task = _normalize(task)
        if intent == "review" and not SENSITIVE.search(task):
            # A clean task that lost the sensitive wording still needs review
            # only if the model explicitly said so; keep the model's verdict.
            pass
        return {"intent": intent, "task": task, "raw": raw}
    return {"intent": intent, "task": "", "raw": raw}


def classify(text, endpoint, context=None):
    clean = re.sub(r"[\W_]+", "", text).strip()
    if not clean:
        return "chat"
    if STOP.fullmatch(clean) or re.match(r"^(?:停一下|先停下|别动|不要再|别再|别操作|停下来|停止执行|取消操作|不用操作|停止操作|取消任务|暂停操作)", clean):
        return "stop"
    norm = normalize(text)
    if SENSITIVE.search(norm) and ACTION.search(norm):
        return "review"
    if launch_target(norm):
        return "act"
    if LEADING_CHAT.match(norm):
        return "chat"
    if endpoint is None:
        # Offline regression path: keep conservative keyword fallback.
        if OFFLINE_CHAT.search(norm) or not ACTION.search(norm):
            return "chat"
        return "review" if SENSITIVE.search(norm) else "act"
    if _model_says_act(norm, endpoint, context):
        return "review" if SENSITIVE.search(norm) else "act"
    return "chat"


ALLOWED_KEYS = {
    "enter", "return", "tab", "esc", "escape", "backspace", "delete", "del", "space",
    "home", "end", "pageup", "pagedown", "up", "down", "left", "right", "win",
    "windows", "insert", "ctrl", "alt", "shift", "f1", "f2", "f3", "f4", "f5",
    "f6", "f7", "f8", "f9", "f10", "f11", "f12",
}
ALLOWED_HOTKEYS = {
    "ctrl+c", "ctrl+a", "ctrl+v", "ctrl+x", "ctrl+z", "ctrl+y", "ctrl+f", "ctrl+l",
    "ctrl+t", "ctrl+w", "ctrl+shift+t", "ctrl+tab", "ctrl+shift+tab", "ctrl+s",
    "ctrl+p", "ctrl+d", "ctrl+e", "ctrl+h", "ctrl+j", "ctrl+k", "ctrl+u", "ctrl+o",
    "ctrl+plus", "ctrl+minus", "ctrl+0", "ctrl++", "ctrl+-", "ctrl+=",
    "alt+tab", "alt+left", "alt+right", "alt+f4", "win+e", "win+d", "win+left",
    "win+right", "win+up", "win+down", "win+tab", "win+s", "win+i", "win+c", "win+v",
    "shift+tab", "shift+home", "shift+end", "shift+left", "shift+right", "shift+up",
    "shift+down", "ctrl+shift+left", "ctrl+shift+right", "ctrl+home", "ctrl+end",
}
CLICK_RISK = re.compile(r"发送|提交|购买|下单|转账|支付|付款|删除|清空|卸载|格式化|发布|发给|发邮件|发消息|登录|授权|delete|send |pay ", re.I)


def allowed(action, task):
    """Permission gate for model-proposed actions in voice sessions.

    General computer-use is the point, so the set is broad; only path-like
    launch targets, unsupported keys and irreversibly risky typed text need a
    user confirmation path.
    """
    name = action.get("action")
    if name == "hotkey":
        return "+".join(str(k).lower() for k in action.get("keys", [])) in ALLOWED_HOTKEYS
    if name == "key":
        key = str(action.get("key", "")).lower()
        return key in ALLOWED_KEYS or (len(key) == 1 and key.isascii() and key.isalnum())
    if name == "type":
        value = str(action.get("text", ""))
        return 0 < len(value) <= 800 and "\x00" not in value
    if name == "launch":
        value = str(action.get("target", "")).strip()
        return bool(value) and len(value) <= 30 and not re.search(r"[\\/<>|]|\.(?:exe|bat|cmd|ps1|com|scr)\b", value, re.I)
    if name == "click_text":
        value = str(action.get("text", "")).strip()
        return 0 < len(value) <= 60 and not CLICK_RISK.search(value)
    if name == "click_id":
        return isinstance(action.get("id"), int) and 1 <= action["id"] <= 999
    return name in {"activate_window", "click", "double_click", "right_click", "move",
                    "drag", "scroll", "wait"}
