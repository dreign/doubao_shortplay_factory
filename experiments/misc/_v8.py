# -*- coding: utf-8 -*-
import json, assets as A
d = json.load(open("projects/project2/镜头/首帧表_E31.json", encoding="utf-8"))
ppl = ["陈知白","沈照夜","周德海","李大人","太后","摄政王","赵文远","陈母","陈父"]
bad, rows = [], []
for s in d["shots"]:
    for w in (s.get("refs") or []):
        w0 = str(w).strip().split("·")[0]
        if w0 in ppl and not (s.get("looks") or {}).get(w0):
            bad.append((s.get("name"), w0))
    lk = A.pick_look("project2","人物","陈知白","E31",s)
    rows.append((s.get("name"), (s.get("looks") or {}).get("陈知白") or "-", (lk or {}).get("id") or "(空)"))
print("E31 %d 镜；有人物缺 looks: %s" % (len(d["shots"]), bad or "无"))
for r in rows: print("  %-12s 写=%-6s 取=%s" % r)
