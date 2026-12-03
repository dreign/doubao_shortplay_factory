"""单镜试验 v2：在补人基础上加"裁切/景别"约束，验证能否压住全身定妆图带来的全身构图。"""
import json, os, sys, time

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
sys.path.insert(0, ROOT)
import worker as W

P, EP, NAME = "project2", "E27", "EP027_S18"
NEW_REFS = ["贡院门口", "陈知白"]

d = json.load(open(W.pfile(P, "镜头", f"首帧表_{EP}.json"), encoding="utf-8"))
s = next(x for x in d["shots"] if x["name"] == NAME)
raw = dict(s)
raw["_ep"] = EP
raw["refs"] = NEW_REFS
raw["frame"] = ("9:16 vertical, tight close-up on the face, 85mm lens at eye level, frontal, "
                "shallow depth of field. 陈知白的呼吸停了一拍，嘴唇微张又合上，喉结动了一下，"
                "眼睛盯着画面右侧，肩线绷住，双手垂在身侧不动。")

CROP = "取景：只到胸口以上，头肩占画面三分之二，画面里不要出现全身、腿、脚与地面。"

files, roles = W.frame_ref_files(P, NEW_REFS, EP, raw)
prompt = W.frame_prompt(raw, roles, P) + CROP
print("PROMPT:\n" + prompt + "\n")

dst = W.pfile(P, "镜头", "首帧", "候选", f"首帧_{NAME}_v2_{time.strftime('%H%M%S')}.png")
from frame_engine import generate
t0 = time.time()
ok, msg, sec = generate(files, prompt, dst, tag=f"bench2_{EP}_{NAME}")
print("OK=", ok, "SEC=", round(time.time() - t0, 1))
print("DST=", dst)
