"""Offline regression checks. No real browser, desktop input or network."""
import os
import time
import unittest
from unittest.mock import patch
from . import taskflow as flow, intent, desktop_tools, runner, session, minicpm, duplex

class ConversationTests(unittest.TestCase):
    def test_original(self):
        for raw in ("我帮我直接打开 嗯 游览机上面的比例比例。",
                    "对的 就是我希望你能够帮我打开一下B站然后我希望能够看一下我的手页面",
                    "能不能帮我打开一下B站？"):
            task=flow.resolve(raw,[])
            self.assertEqual(intent.classify(task,None),"act")
            self.assertEqual(flow.local_steps(task),["打开哔哩哔哩","核验哔哩哔哩首页"])

    def test_followup(self):
        memory=[dict(kind="act",time=time.monotonic(),task="打开哔哩哔哩")]
        self.assertEqual(flow.resolve("那看看首页",memory),"打开哔哩哔哩首页")
        self.assertEqual(flow.resolve("再打开一次",memory),"打开哔哩哔哩")
        memory[0]["time"]-=181
        self.assertIsNone(flow.target(flow.resolve("打开它",memory)))
        self.assertTrue(flow.QUERY.fullmatch("刚才打开了吗"))

    def test_boundaries(self):
        for phrase in ("我昨天打开了B站","不要打开B站","怎么打开计算器","如果打开B站会怎样","打开B站会有什么风险","教我打开B站","别帮我打开B站"):
            self.assertNotEqual(intent.classify(phrase,None),"act",phrase)
        self.assertEqual(intent.classify("停止操作",None),"stop")
        self.assertEqual(intent.classify("帮我打开B站然后发送消息",None),"review")
        self.assertNotIn("哔哩",flow.normalize("修改图片的比例比例"))

    def test_literal(self):
        self.assertIsNone(flow.target("输入打开B站"))
        self.assertEqual(flow.normalize("输入B站"),"输入B站")
        self.assertEqual(flow.local_steps(flow.normalize("打开浏览器然后搜索B站"))[-1],"搜索B站")

    def test_plan(self):
        task=flow.normalize("打开B站然后搜索英语接着向下滚动")
        self.assertEqual(flow.local_steps(task)[2:],["搜索英语","向下滚动"])
        with patch.object(runner.planner,"plan",side_effect=RuntimeError()),patch.object(session,"set_status"),patch.object(runner,"_log"):
            self.assertEqual(runner.make_plan(task,"auto",True),flow.local_steps(task))
        with patch.object(runner.planner,"plan",return_value=["搜索英语","向下滚动"]) as plan,patch.object(session,"set_status"),patch.object(runner,"_log"):
            self.assertEqual(runner.make_plan(task,"auto",True),flow.local_steps(task))
            plan.assert_called_once_with("搜索英语；向下滚动")

    def test_tool(self):
        with self.assertRaises(ValueError):
            minicpm.validate(dict(action="launch",target="cmd.exe"),(400,300))
        self.assertEqual(minicpm.validate(dict(action="launch",target="notepad"),(400,300))["target"],"notepad")

    def test_retry(self):
        with patch.object(session,"stop_requested",return_value=False),patch.object(session,"set_status"),patch.object(time,"sleep"),patch.object(desktop_tools,"probe",side_effect=[4,0]) as probe:
            self.assertIn("已确认",desktop_tools.verify("bilibili",lambda text:None))
            self.assertEqual(probe.call_count,2)
        with patch.object(session,"stop_requested",return_value=False),patch.object(session,"set_status"),patch.object(time,"sleep"),patch.object(desktop_tools,"probe",return_value=5) as probe:
            with self.assertRaises(RuntimeError):
                desktop_tools.verify("bilibili",lambda text:None)
            self.assertEqual(probe.call_count,3)

    def test_cancel(self):
        with patch.object(session,"stop_requested",return_value=True),patch.object(desktop_tools,"launch") as launch:
            with self.assertRaises(InterruptedError):
                desktop_tools.perform("bilibili",lambda text:None)
            launch.assert_not_called()


class ComputerUseTests(unittest.TestCase):
    def test_extract_action(self):
        self.assertEqual(minicpm.parse_action('我先观察。{"action":"click","x":10,"y":20}')["x"],10)
        self.assertEqual(minicpm.parse_action('```json\n{"action":"click_text","text":"提交"}\n```')["action"],"click_text")
        self.assertEqual(minicpm.parse_action('{"action":"click","x":137, 421}')["y"],421)
        # picks the final action object when the model thinks aloud then commits
        self.assertEqual(minicpm.parse_action('{"action":"wait","seconds":1} 然后 {"action":"key","key":"enter"}')["key"],"enter")
        with self.assertRaises(ValueError):
            minicpm.parse_action("不是 JSON")

    def test_general_actions(self):
        size=(1280,800)
        self.assertEqual(minicpm.validate({"action":"click_text","text":"新建文件夹"},size),
                         {"action":"click_text","text":"新建文件夹"})
        self.assertEqual(minicpm.validate({"action":"drag","x1":10,"y1":20,"x2":"300","y2":400},size),
                         {"action":"drag","x1":10,"y1":20,"x2":300,"y2":400})
        self.assertEqual(minicpm.validate({"action":"scroll","amount":-3,"x":600,"y":400},size)["amount"],-3)
        self.assertEqual(minicpm.validate({"action":"launch","target":"微信"},size)["target"],"微信")
        self.assertEqual(minicpm.validate({"action":"key","key":"enter"},size)["key"],"enter")
        self.assertEqual(minicpm.validate({"action":"click_id","id":"E3"},size),{"action":"click_id","id":3})
        for bad in ({"action":"click","x":-1,"y":0},{"action":"click","x":"abc","y":1},
                    {"action":"launch","target":"C:/Windows/cmd.exe"},{"action":"launch","target":"powershell"},
                    {"action":"drag","x1":1,"y1":2,"x2":9999,"y2":3},{"action":"click_text","text":""},
                    {"action":"click_id","id":"E0"},{"action":"click_id","id":"not-an-id"}):
            with self.assertRaises(ValueError):
                minicpm.validate(bad,size)

    def test_model_router(self):
        with patch.object(intent,"infer",return_value="A") as infer:
            self.assertEqual(intent.classify("把桌面上的文件整理到新建文件夹里",(1,"x")),"act")
            self.assertEqual(infer.call_count,1)
            # a question word inside a real command must not turn it into chat
            self.assertEqual(intent.classify("搜索如何做红烧肉",(1,"x")),"act")
        with patch.object(intent,"infer",return_value="B") as infer:
            self.assertEqual(intent.classify("这个想法听起来怎么样",(1,"x")),"chat")
            self.assertEqual(infer.call_count,1)
        with patch.object(intent,"infer") as infer:
            self.assertEqual(intent.classify("不要打开B站",(1,"x")),"chat")
            self.assertEqual(intent.classify("帮我发送邮件给老板",(1,"x")),"review")
            infer.assert_not_called()

    def test_spoken_interpret_cleans_task(self):
        import json
        cleaned={"intent":"act","task":"点击屏幕上关于主播人的视频"}
        with patch.object(intent,"infer",return_value=json.dumps(cleaned,ensure_ascii=False)) as infer:
            result=intent.interpret_spoken("好的 你做得非常好 现在你看到有一个主播人关于的视频 你帮我点击一下",(1,"x"),[])
            self.assertEqual(result["intent"],"act")
            self.assertEqual(result["task"],cleaned["task"])
            self.assertEqual(infer.call_count,1)
        with patch.object(intent,"infer",return_value='{"intent":"chat","task":""}'):
            self.assertEqual(intent.interpret_spoken("今天天气不错",(1,"x"))["task"],"")
        with patch.object(intent,"infer",return_value="not json"):
            self.assertEqual(intent.interpret_spoken("打开B站",(1,"x"))["intent"],"act")

    def test_general_permission(self):
        self.assertTrue(intent.allowed({"action":"hotkey","keys":["ctrl","l"]},"打开浏览器"))
        self.assertFalse(intent.allowed({"action":"hotkey","keys":["win","r"]},"打开浏览器"))
        self.assertTrue(intent.allowed({"action":"key","key":"enter"},"打开浏览器"))
        self.assertTrue(intent.allowed({"action":"type","text":"冬天来了，下起了雪。"},"写一段关于冬天的话"))
        self.assertTrue(intent.allowed({"action":"click_text","text":"确认"},"保存文件"))
        self.assertFalse(intent.allowed({"action":"click_text","text":"发送邮件"},"写一段话"))
        self.assertTrue(intent.allowed({"action":"launch","target":"微信"},"打开微信"))
        self.assertFalse(intent.allowed({"action":"launch","target":"cmd.exe"},"打开微信"))

    def test_general_steps(self):
        steps=flow.local_steps(flow.normalize("打开记事本，写一段关于冬天的话并保存"))
        self.assertEqual(steps,["打开记事本","核验记事本窗口","写一段关于冬天的话并保存"])
        self.assertEqual(flow.local_steps("把桌面上的文件整理到新建文件夹里"),["把桌面上的文件整理到新建文件夹里"])

    def test_launch_permission(self):
        from pathlib import Path
        self.assertIsNone(runner._launch_reason("微信","打开微信",("shortcut",Path("C:/x/微信.lnk"))))
        self.assertIsNotNone(runner._launch_reason("微信","写一段话",("shortcut",Path("C:/x/微信.lnk"))))
        self.assertIsNone(runner._launch_reason("记事本","算一下 1+1",("known","notepad")))
        self.assertIn("未找到",runner._launch_reason("不存在的应用","打开它",None))

    def test_screen_change(self):
        from PIL import Image
        black=Image.new("L",(320,200),0)
        self.assertFalse(runner._changed(black,black))
        mostly=black.copy(); mostly.putpixel((5,5),255)
        self.assertFalse(runner._changed(black,mostly))
        white=Image.new("L",(320,200),255)
        self.assertTrue(runner._changed(black,white))

    def test_ocr_choice(self):
        from computer_use.ocr import choose_match, normalize_text
        items=[dict(text="保存 文件",confidence=.9,cx=10,cy=10),
               dict(text="开始对话并允许操作",confidence=.98,cx=20,cy=20),
               dict(text="开始",confidence=.99,cx=30,cy=30)]
        self.assertEqual(choose_match(items,"保存文件")["cx"],10)
        self.assertEqual(choose_match(items,"开始")["cx"],30)
        self.assertIsNone(choose_match(items,"完全不存在的文字"))
        self.assertEqual(normalize_text("开始 对话（Q3）"),"开始对话q3")

    def test_loop_reflects_noop_and_recovers(self):
        from types import SimpleNamespace
        from PIL import Image
        import computer_use.capture as cap
        import computer_use.engine as cu_engine

        state={"img":Image.new("RGB",(640,400),(0,0,0)),"acts":[]}

        class FakeEngine:
            def __init__(self,config): self.config=config
            def act(self,**action):
                state["acts"].append(action)
                if action.get("x")==20:
                    state["img"]=Image.new("RGB",(640,400),(255,255,255))
                return SimpleNamespace(success=True,error=None)

        replies=iter([{"action":"click","x":10,"y":10},
                      {"action":"click","x":10,"y":10},
                      {"action":"click","x":20,"y":20},
                      {"action":"done","summary":"已恢复"}])
        seen=[]
        class FakeBrain:
            def decide(self,goal,img,history):
                seen.append(list(history))
                return next(replies)

        with patch.dict(os.environ,{"SKYDIVE_VISION_OCR":"0"}), \
             patch.object(cap,"grab",side_effect=lambda:state["img"]), \
             patch.object(cu_engine,"ComputerUseEngine",FakeEngine), \
             patch.object(runner.guard,"wait_if_user_active",return_value=True), \
             patch.object(runner.guard,"user_input_idle_ms",return_value=5000), \
             patch.object(runner.time,"sleep"), \
             patch.object(runner.session,"stop_requested",return_value=False), \
             patch.object(runner.session,"set_status"), \
             patch.object(runner.session,"save_plan"), \
             patch.object(runner,"_log"):
            result=runner._loop("测试任务",8,False,FakeBrain(),"minicpm",[],0)
        self.assertEqual(result,"done")
        # 第一次点击无变化；完全相同的第二次动作被拦截且没有执行；换动作后恢复。
        self.assertEqual([(a["x"],a["y"]) for a in state["acts"]],[(10,10),(20,20)])
        self.assertTrue(any("相同动作刚执行过且画面无变化" in line for h in seen for line in h))
        self.assertTrue(any("画面有变化" in line for h in seen for line in h))
        self.assertEqual(seen[-1][-1],"step3: click (20,20) -> ok·画面有变化")

    def test_loop_resolves_ocr_click_id(self):
        from types import SimpleNamespace
        from PIL import Image
        import computer_use.capture as cap
        import computer_use.engine as cu_engine
        import computer_use.ocr as cu_ocr
        state={"img":Image.new("RGB",(640,400),(0,0,0)),"acts":[]}
        class FakeEngine:
            def __init__(self,config): self.config=config
            def act(self,**action):
                state["acts"].append(action)
                return SimpleNamespace(success=True,error=None)
        replies=iter([{"action":"click_id","id":1},{"action":"done","summary":"已点击"}])
        goals=[]
        class FakeBrain:
            def decide(self,goal,img,history):
                goals.append(goal)
                return next(replies)
        raw_ocr=[dict(text="关于主播人的视频",confidence=.97,x=100,y=80,w=240,h=40,cx=220,cy=100),
                 dict(text="×",confidence=.99,x=10,y=10,w=10,h=10,cx=15,cy=15)]
        with patch.dict(os.environ,{"SKYDIVE_VISION_OCR":"1"}), \
             patch.object(cu_ocr,"available",return_value=True), \
             patch.object(cu_ocr,"recognize",return_value=raw_ocr), \
             patch.object(cap,"grab",side_effect=lambda:state["img"]), \
             patch.object(cu_engine,"ComputerUseEngine",FakeEngine), \
             patch.object(runner.guard,"wait_if_user_active",return_value=True), \
             patch.object(runner.guard,"user_input_idle_ms",return_value=5000), \
             patch.object(runner.time,"sleep"), \
             patch.object(runner.session,"stop_requested",return_value=False), \
             patch.object(runner.session,"set_status"), \
             patch.object(runner.session,"save_plan"), \
             patch.object(runner,"_log"):
            result=runner._loop("点击关于主播人的视频",8,False,FakeBrain(),"minicpm",[],0)
        self.assertEqual(result,"done")
        self.assertEqual(state["acts"],[{"action":"click","x":220,"y":100}])
        self.assertIn("当前屏幕文字候选",goals[0])
        self.assertIn("E1. 关于主播人的视频",goals[0])
        self.assertNotIn("E2.",goals[0])

    def test_full_duplex_control_parser(self):
        self.assertEqual(duplex.parse_control_reply("【执行】点击屏幕上关于主播人的视频"),
                         {"intent":"act","task":"点击屏幕上关于主播人的视频"})
        self.assertEqual(duplex.parse_control_reply("执行：帮我打开记事本并输入你好"),
                         {"intent":"act","task":"帮我打开记事本并输入你好"})
        self.assertEqual(duplex.parse_control_reply("【停止】")["intent"],"stop")
        self.assertEqual(duplex.parse_control_reply("停止操作")["intent"],"stop")
        self.assertEqual(duplex.parse_control_reply("今天天气不错，我们聊聊天吧")["intent"],"chat")
        self.assertIsNone(duplex.parse_control_reply(""))

if __name__=="__main__":
    unittest.main()
