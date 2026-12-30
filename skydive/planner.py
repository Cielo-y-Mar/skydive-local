"""Text-only planning. No desktop or audio data are included."""
import json
import os
import re
import urllib.error
import urllib.request

MODES = ("auto", "local", "deepseek")
MODEL = os.getenv("SKYDIVE_DEEPSEEK_MODEL", "deepseek-v4-pro")
MULTI = re.compile(r"然后|之后|接着|最后|再[去把将用打做写查点发保导输整]|依次|分别|批量|对比|比较|规划|制定|汇总|整理|分析|多步骤|并且|并[把将写打导保整发]|[；;]|\b(then|plan|compare|summarize|analyse|analyze)\b", re.I)
PRIVATE = re.compile(r"仅本地|不要上传|不联网|涉密|保密|密码|口令|验证码|密钥|私钥|sk-[a-z0-9_-]{12,}|password|api[_ -]?key|Bearer\s+",re.I)


def route(task, mode):
    if mode not in MODES:
        raise ValueError("未知规划方式")
    if mode == "local" or PRIVATE.search(task):
        return "local"
    if mode == "deepseek" or len(task) >= 60 or MULTI.search(task) or task.count("，") >= 2:
        return "deepseek"
    return "local"


def validate_plan(doc):
    steps = doc.get("steps") if isinstance(doc, dict) else None
    if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
        raise ValueError("DeepSeek 未返回 1 到 8 个可用步骤")
    for item in steps:
        if (not isinstance(item, str) or not 1 <= len(item.strip()) <= 160
                or any(x in item for x in ("\n", "\r", "<|", "\0"))):
            raise ValueError("DeepSeek 步骤格式无效，已停止")
    return [item.strip() for item in steps]


def plan(task):
    key = os.environ.get("DEEPSEEK_API_KEY","").strip()
    if not key:
        raise RuntimeError("缺少 DEEPSEEK_API_KEY，请配置后重启控制台，或选择仅本地")
    body = dict(model=MODEL, response_format={"type":"json_object"},
                thinking={"type":"disabled"}, max_tokens=1000, temperature=0,
                messages=[{"role":"system","content":(
                    '你是 Windows 桌面任务规划器。只返回 JSON，如 {"steps":["打开目标窗口","核对窗口内容"]}。'
                    '请用中文给出1至8个按依赖顺序排列、可由截图验证的子目标，每步不超过100字。'
                    '只分解用户明确要求的任务，保留原文、文件名、限制。不要虚构页面状态、坐标或凭据。'
                    '不能要求执行代码或命令，不能扩展权限。发送、删除、购买和不可逆操作只准备到确认前，由用户完成。')},
                    {"role":"user","content":task}])
    req=urllib.request.Request("https://api.deepseek.com/chat/completions",
        data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+key,
        "Content-Type":"application/json"})
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args):
            return None
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=55) as r:
            msg=json.load(r)["choices"][0]
        if msg.get("finish_reason") != "stop":
            raise ValueError("规划未完成")
        return validate_plan(json.loads(msg["message"]["content"]))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"DeepSeek HTTP {e.code}，请检查密钥、余额或模型名") from None
    except (OSError,KeyError,IndexError,TypeError,ValueError):
        raise RuntimeError("DeepSeek 连接失败或计划格式无效，任务未执行") from None
