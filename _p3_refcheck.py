# -*- coding: utf-8 -*-
"""project3 参考图解析自检：每镜 refs 是否都能落到磁盘文件。"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import assets as A  # noqa: E402
import worker as W  # noqa: E402

P = "project3"
d = json.load(open(os.path.join(HERE, "projects", P, "镜头", "首帧表_E01.json"), encoding="utf-8"))
KIND = {"掌柜": "人物", "大娘": "人物", "古代杂货铺门口": "场景", "单卷": "道具", "大包装": "道具"}
bad = 0
rows = []
for s in d["shots"]:
    got = []
    for r in s["refs"]:
        fp = A.resolve_file(P, KIND[r], r)
        if not fp:
            bad += 1
        got.append("%s=%s" % (r, os.path.basename(fp) if fp else "缺失"))
    rows.append((s["name"], "  ".join(got)))
print("\n".join("%s  %s" % (n, g) for n, g in rows))
print("缺失参考图：", bad)

shot = dict(d["shots"][2])
print("\n--- EP001_S03 frame_prompt ---")
print(W.frame_prompt(shot, ["单卷（道具）", "古代杂货铺门口（场景）"], P))
