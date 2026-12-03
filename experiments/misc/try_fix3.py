"""拆因：保留「接戏/空间锚」段，但把 body 换成具体画面描述。"""
import json, os, sys, time

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
sys.path.insert(0, ROOT)
import worker as W

P, EP, NAME = "project2", "E17", "EP017_S03"
d = json.load(open(W.pfile(P, "镜头", f"首帧表_{EP}.json"), encoding="utf-8"))
s = next(x for x in d["shots"] if x["name"] == NAME)
raw = dict(s); raw["_ep"] = EP
raw["frame"] = ("9:16 vertical, close-up. 一只手在画面中央，两半青白玉合拢，玉面刻着「承天启运」四字，"
                "一道裂纹横穿字面、笔画刚刚续上。背景虚化成门口的石阶与门框。")
files, roles = W.frame_ref_files(P, raw.get("refs") or [], EP, raw)
prompt = W.frame_prompt(raw, roles, P)   # 走正式拼装：含接戏/空间锚
print(prompt + "\n")

dst = W.pfile(P, "镜头", "首帧", "候选", f"首帧_{NAME}_fix3_{time.strftime('%H%M%S')}.png")
from frame_engine import generate
t0 = time.time()
ok, msg, sec = generate(files, prompt, dst, tag=f"fix3_{EP}_{NAME}")
print("OK=", ok, "SEC=", round(time.time() - t0, 1), "->", dst)
