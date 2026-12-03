"""验证新提示词：EP017_S03（纯道具+场景镜）能否出单帧。"""
import json, os, sys, time

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
sys.path.insert(0, ROOT)
import worker as W

P, EP, NAME = "project2", "E17", "EP017_S03"
d = json.load(open(W.pfile(P, "镜头", f"首帧表_{EP}.json"), encoding="utf-8"))
s = next(x for x in d["shots"] if x["name"] == NAME)
raw = dict(s); raw["_ep"] = EP
files, roles = W.frame_ref_files(P, raw.get("refs") or [], EP, raw)
prompt = W.frame_prompt(raw, roles, P)
print("ROLES:", roles)
print("PROMPT:\n" + prompt + "\n")

dst = W.pfile(P, "镜头", "首帧", "候选", f"首帧_{NAME}_fix1_{time.strftime('%H%M%S')}.png")
from frame_engine import generate
t0 = time.time()
ok, msg, sec = generate(files, prompt, dst, tag=f"fix1_{EP}_{NAME}")
print("OK=", ok, "SEC=", round(time.time() - t0, 1), "->", dst)
