"""Local normalization, session context and closed-set desktop tools."""
import re
import time

TARGETS = {
    "bilibili": ("哔哩哔哩", "https://www.bilibili.com/"),
    "calculator": ("计算器", "calc.exe"),
    "notepad": ("记事本", "notepad.exe"),
    "browser": ("浏览器", "about:blank"),
}
SITE = re.compile(r"哔哩哔哩|哔里哔里|哔哩哔里|比利比利|bili\s*bili|[b哔毕逼币]\s*站",re.I)
OPEN = re.compile(r"打开|启动|访问|进入|点开|开一下|open\b",re.I)
LINK = re.compile(r"然后|之后|接着|再帮我|再给我|并且|随后|再(?=去|打开|搜|点|输入|看|查)|[；;]")
FOLLOW = re.compile(r"^(?:对的?|好的?|那|行|嗯|然后|接着|继续|再|就|请|帮我)*(?:打开它|打开那个|打开刚才那个|进去看看|看看首页|看一下首页|回到首页|回首页|再试一次|重新打开|再打开一次)[吧啊嘛吗]*$")
QUERY = re.compile(r"^(?:刚才|现在|那个|上个|这个|任务|操作|你)*(?:完成了吗|打开了吗|成功了吗|好了没|好了吗|进度怎么样|做到哪了|怎么样了|执行结果是什么|结果呢)$")
NEG = re.compile(r"(?<!能)不(?:要|用|想|必|能|允许|需要|可以)|别(?:再|给|帮|替|去|操作|打开|启动|点)|禁止|会不会|会有|会怎样|是什么|有什么|假设|举个例子|听说|比如|如果|假如|你知道|如何|怎么|示范|教程|他说|她说|能否教|刚才打开|打开了|昨天|已经|刚刚|我说的是|教我|解释|为什么|“|”|[「」]")
def compact(text):
    return re.sub(r"[\W_]+","",text)

def normalize(text, recent=""):
    s = re.sub(r"\s+"," ",text).strip()
    if re.search(r"输入|写入|搜索|查找|键入|粘贴",s):
        split=re.search(r"输入|写入|搜索|查找|键入|粘贴",s).start()
        return normalize(s[:split],recent)+s[split:] if split else text
    if OPEN.search(s) or "首页" in s or "站" in s:
        s = re.sub(r"游览[机器]|浏览机","浏览器",s)
    if "浏览器" in s or "哔哩哔哩" in recent:
        s = re.sub(r"(?:比例比例|比例比利|比利比例|比里比里|哔哩哔哩)","哔哩哔哩",s)
    s = SITE.sub("哔哩哔哩",s)
    if "哔哩哔哩" in s or "哔哩哔哩" in recent:
        s = re.sub("手页面?|首页面|守页面","首页",s)
    return s

def target(text):
    if NEG.search(text):
        return None
    m = OPEN.search(text)
    if not m or re.search("输入|写入|搜索|查找|粘贴|键入",text[:m.start()]):
        return None
    tail = re.split("输入|写入|搜索|查找|粘贴|键入",LINK.split(text[m.end():],1)[0],1)[0]
    for key,(label,_) in TARGETS.items():
        if label in tail or (key=="bilibili" and SITE.search(tail)):
            return key
    return None

def resolve(raw, turns):
    # Only a recent explicit target can resolve a pronoun. Never replay arbitrary tasks.
    recent = next((t["task"] for t in reversed(turns) if t["kind"]=="act"
                   and time.monotonic()-t["time"]<180),"")
    text = normalize(raw,recent)
    if FOLLOW.fullmatch(compact(text)) and not NEG.search(text):
        key = target(recent)
        if key and ("首页" not in text or key=="bilibili"):
            return "打开"+TARGETS[key][0]+("首页" if "首页" in text else "")
    return text

def direct(text):
    """Require an imperative or an explicit request, never a mere mention."""
    if not target(text) or NEG.search(text):
        return False
    prefix = compact(OPEN.split(text,1)[0])
    if prefix in {"我","你","我想","我要"}:
        return False
    return bool(re.fullmatch(r"(?:我|就是|对的?|嗯|那个|你|现在|能不能|可以|能够|能|可不可以|请|麻烦|希望|想让|给我|替我|帮我|帮忙|直接|那|好的?|用浏览器|在电脑上|一下|再|先|把|请问|行|想|要|试着)*",prefix))

def local_steps(text):
    """A launch and a verified postcondition precede any remaining instructions."""
    key = target(text)
    parts = [x.strip(" ，。,.") for x in LINK.split(text) if x.strip(" ，。,.")]
    steps = []
    if key:
        label = TARGETS[key][0]
        steps = ["打开"+label,"核验"+label+("首页" if key=="bilibili" else "窗口")]
        first = parts.pop(0) if parts else ""
        rest = first.split(label,1)[-1] if label in first else ""
        rest = rest.strip(" ，,。；;：:　")
        if rest and not re.fullmatch(r"(?:的|官网|主页|首页|网页|网站|网页版|应用|软件|一下|好吗|好不好|可以吗|吗|吧|啊|呀|嘛|[ ，,？！?!])*",rest):
            parts.insert(0,rest)
        if key=="bilibili":
            parts=[x for x in parts if not re.fullmatch(
                r"(?:我|希望|能够|能|想|要|给|帮|你|让我|可以|看一下|看看|看|我的|的|在|一下|到|进入|打开|显示|主页|首页|上|去|哔哩哔哩|啊|吧|就|好|了|[ ，,])*",x)]
    steps.extend(parts)
    if len(steps)>8:
        raise ValueError("任务超过八个子目标，请分段执行")
    return steps or [text]
