# -*- coding: utf-8 -*-
import json, glob, worker as W, assets as A
d = json.load(open("projects/project2/镜头/首帧表_E01.json", encoding="utf-8"))
picked = [s for s in d["shots"] if s.get("line")][:1] + [s for s in d["shots"] if not s.get("line")][:1]
for s in picked:
    t = W.h3_prompt("project2", "E01", s)
    print("=" * 70)
    print("镜", s["name"], "| len", s.get("len"), "| motion_en:", s.get("motion_en"))
    print("-" * 70)
    print(t[:1500])
