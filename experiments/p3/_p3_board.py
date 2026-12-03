# -*- coding: utf-8 -*-
"""project3：剧本 EP001（10 镜 / 30 秒）→ 镜头/首帧表_E01.json，并按入画人数回填 plan。"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import script_engine as SE  # noqa: E402

P = "project3"
ROOT = os.path.join(HERE, "projects", P)
FPS = 24
LEN = 73          # 3.04 s / 镜；10 镜 = 30.4 s
SCENE = "古代杂货铺门口"

# 每镜：运镜 / 是否给人物参考（手部特写不给人脸，避免模型把整张脸画进来）
MOTION = {
    "S01": ("固定机位，轻微呼吸感", "Static camera, slight handheld breathing."),
    "S02": ("缓推，随掌柜回身取纸", "Slow push-in as the shopkeeper turns to the shelf."),
    "S03": ("固定特写，极缓推近纸面", "Static close-up, very slow push toward the paper."),
    "S04": ("固定近景，微距感", "Static close shot, macro feel."),
    "S05": ("缓推到大娘面部", "Slow push-in to the woman's face."),
    "S06": ("固定特写，手部动作", "Static close-up on the hands."),
    "S07": ("后拉带出整提包装", "Pull-back revealing the whole pack."),
    "S08": ("横移，从正面到侧面散卷再回正", "Lateral truck across the pack, then back to front."),
    "S09": ("固定中景，人物与包装同框", "Static medium shot with figure and pack."),
    "S10": ("固定，画面静止两秒", "Static, held for two seconds."),
}
PERSON_IN_SHOT = {"S01": ["掌柜", "大娘"], "S02": ["掌柜", "大娘"], "S05": ["大娘"],
                  "S07": ["掌柜", "大娘"], "S09": ["掌柜"], "S10": ["掌柜"]}
PROP_IN_SHOT = {"S02": ["单卷"], "S03": ["单卷"], "S04": ["单卷"], "S05": ["单卷"], "S06": ["单卷"],
                "S07": ["大包装"], "S08": ["大包装", "单卷"], "S09": ["大包装"], "S10": ["大包装"]}


def cast_of(desc):
    return sum(1 for n in ("掌柜", "大娘") if n in desc)


md = open(os.path.join(ROOT, "剧本", "EP001", "剧本.md"), encoding="utf-8").read()
ps = SE.parse_script(md, "EP001")
scene_of = {s["id"]: s for s in ps["scenes"]}
shots = []
prev = ""
for sh in ps["shots"]:
    sid = sh["id"]
    sc = scene_of[sh["scene"]]
    desc = sh["desc"]
    lines = [("%s：%s" % (x["speaker"], x["body"])) for x in sh["lines"] if x["kind"] == "dialogue"]
    refs = list(PERSON_IN_SHOT.get(sid, []))
    if SCENE:
        refs.append(SCENE)
    refs += PROP_IN_SHOT.get(sid, [])
    n = len(PERSON_IN_SHOT.get(sid, []))
    plan = "P04/F04" if n == 0 else ("P01/F01" if n == 1 else "P02/F02")
    mzh, men = MOTION.get(sid, ("固定机位，稳定构图", "Static camera."))
    anchors = [x.strip(" 。") for x in re.split(r"[，；。]", desc) if x.strip()][:3]
    hand = ("接 %s：%s；本镜起点：%s。" % (prev, shots[-1]["frame"][:24], desc[:30])) if prev else ("开场：%s。" % desc[:30])
    shots.append({
        "name": "EP001_" + sid,
        "len": LEN,
        "sec": "SC" + sh["scene"][-3:],
        "loc": "%s · %s · %s" % (sc["int_ext"], sc["place"], sc["time"]),
        "refs": refs,
        "frame": desc,
        "motion": mzh,
        "motion_en": men,
        "line": "  ".join(lines),
        "vo": "",
        "anchors": anchors,
        "handoff": hand,
        "continuity_en": "Continuity: same location, light and wardrobe as the previous shot.",
        "hook": "",
        "looks": {},
        "seed": 20261203000 + int(sid[1:]),
        "plan": plan,
        "storyboard": False,
    })
    prev = sid

data = {"ep": "E01", "version": "v4", "storyboard_done": False, "storyboard_shots": 0,
        "note": "剧本直出占位：10 镜 × 73 帧（3.04 s），待分镜细化",
        "scene": SCENE, "shots": shots}
out = os.path.join(ROOT, "镜头", "首帧表_E01.json")
os.makedirs(os.path.dirname(out), exist_ok=True)
json.dump(data, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps([{k: s[k] for k in ("name", "len", "refs", "plan")} for s in shots],
                 ensure_ascii=False, indent=1))
print("total frames", sum(s["len"] for s in shots), "sec", round(sum(s["len"] for s in shots) / FPS, 2))
