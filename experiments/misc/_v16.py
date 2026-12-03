# -*- coding: utf-8 -*-
import json, worker as W
d = json.load(open("projects/project2/镜头/首帧表_E01.json", encoding="utf-8"))
picked = [s for s in d["shots"] if s.get("line")][:1] + [s for s in d["shots"] if not s.get("line")][:1]
for s in picked:
    t = W.h3_prompt(s, "project2") or ""
    print("=" * 72)
    print("镜", s["name"], "| len", s.get("len"), "| motion_en:", s.get("motion_en"))
    print("-" * 72)
    print(t[:1600])
