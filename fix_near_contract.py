# -*- coding: utf-8 -*-
"""把近景镜里没生效的旧裁切句换成实测有效的说法，并只重出这些镜。

旧句"画框下缘压过他的胸口，胸口以下在画外"实测无效（仍出全身）；
换成"画框下缘切在他的腰带处，腰以下全部在画外，画面里只有胸口到头顶"。
"""
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

P = "project2"
ROOT = os.path.join(HERE, "projects", P)
FRAME_DIR = os.path.join(ROOT, "镜头", "首帧")
BAK = os.path.join(FRAME_DIR, "_旧_20261203_4")
EPS = ["E07", "E08", "E09"]

OLD = "画框下缘压过他的胸口，胸口以下在画外。"
NEW = "画框下缘切在他的腰带处，腰以下全部在画外，画面里只有胸口到头顶。"
OLD2 = "两人前后错开，前方人物实焦，后方只留轮廓；画框下缘压过前方人物的胸口。"
NEW2 = "两人前后错开，前方人物实焦，后方只留轮廓和色块；画框下缘切在前方人物的腰带处。"

os.makedirs(BAK, exist_ok=True)
hit = []
for ep in EPS:
    fp = os.path.join(ROOT, "镜头", "首帧表_%s.json" % ep)
    d = json.load(open(fp, encoding="utf-8"))
    touched = False
    for s in d["shots"]:
        f = s.get("frame") or ""
        if OLD in f or OLD2 in f:
            s["frame"] = f.replace(OLD, NEW).replace(OLD2, NEW2)
            sents = [x.strip(" 。，") for x in re.split(r"。", s["frame"]) if x.strip(" 。，")]
            body = [x for x in sents[1:] if "画框" not in x and "前景有一道" not in x]
            s["anchors"] = [(x if len(x) <= 30 else x[:29] + "…") for x in body[:2]]
            hit.append(s["name"])
            touched = True
    if touched:
        prev = ""
        for s in d["shots"]:
            first = s["anchors"][0] if s["anchors"] else "同一机位"
            s["handoff"] = ("接 %s（同一场景、同一束光，陈设位置延续）；本镜起点：%s。" % (prev, first)
                            if prev else ("开场：%s。" % first))
            prev = s["name"]
        json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

print("换句 %d 镜：%s" % (len(hit), "、".join(hit)))
moved = 0
for n in hit:
    src = os.path.join(FRAME_DIR, "首帧_%s.png" % n)
    if os.path.exists(src):
        shutil.move(src, os.path.join(BAK, "首帧_%s.png" % n))
        moved += 1
print("挪走旧图 %d 张" % moved)

import worker as W
for ep in EPS:
    names = [n for n in hit if n.startswith("EP0" + ep[1:])]
    if not names:
        continue
    print("=== %s %d 镜" % (ep, len(names)), flush=True)
    print("   ", W.fill_frames(P, ep, only=names), flush=True)