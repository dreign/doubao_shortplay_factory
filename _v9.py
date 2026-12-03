# -*- coding: utf-8 -*-
import json, assets as A
for ep in ["E25","E26"]:
    d = json.load(open("projects/project2/镜头/首帧表_%s.json" % ep, encoding="utf-8"))
    n = 0
    for s in d["shots"]:
        if "沈照夜" in [str(x).split("·")[0] for x in (s.get("refs") or [])]:
            n += 1
            lk = A.pick_look("project2","人物","沈照夜",ep,s)
            print(ep, s.get("name"), "写=", (s.get("looks") or {}).get("沈照夜") or "-", "取=", (lk or {}).get("id") or "(空)")
    print(ep, "沈照夜镜数:", n)
