"""单镜试验：EP027_S18 补上人物 ref 后重出首帧（只产候选，不动 json、不覆盖正式图）。"""
import json, os, sys, time

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
sys.path.insert(0, ROOT)
import worker as W

P, EP, NAME = "project2", "E27", "EP027_S18"
NEW_REFS = ["贡院门口", "陈知白"]        # 原为 ["贡院门口"]

d = json.load(open(W.pfile(P, "镜头", f"首帧表_{EP}.json"), encoding="utf-8"))
s = next(x for x in d["shots"] if x["name"] == NAME)
raw = dict(s)
raw["_ep"] = EP
raw["refs"] = NEW_REFS

files, roles = W.frame_ref_files(P, NEW_REFS, EP, raw)
print("FILES:", [os.path.basename(f) for f in files])
print("ROLES:", roles)
print("PROMPT:\n" + W.frame_prompt(raw, roles, P) + "\n")

dst = W.pfile(P, "镜头", "首帧", "候选", f"首帧_{NAME}_补人_{time.strftime('%H%M%S')}.png")
os.makedirs(os.path.dirname(dst), exist_ok=True)
from frame_engine import generate
t0 = time.time()
ok, msg, sec = generate(files, W.frame_prompt(raw, roles, P), dst, tag=f"bench_{EP}_{NAME}")
print("OK=", ok, "MSG=", msg, "SEC=", round(time.time() - t0, 1))
print("DST=", dst, os.path.exists(dst))
