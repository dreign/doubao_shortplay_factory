# -*- coding: utf-8 -*-
import assets as A, json
for s in ["E31","E30","E21","E24-E25","E01-E26","E30-E31"]:
    print(s, "->", A._span(s))
print()
idx=A.load_index("project2")
for l in idx["人物"]["摄政王"]["looks"]:
    print("摄政王", l.get("id"), "eps=", l.get("eps"), "stages=", l.get("stages"))
print()
d=json.load(open("projects/project2/分镜/EP031_首帧表.json",encoding="utf-8"))
bad=[x["name"] for x in d["shots"] for w in ["陈知白","沈照夜","周德海","李大人","太后","摄政王","赵文远","陈母","陈父"] if w in (x.get("refs") or []) and w not in (x.get("looks") or {})]
print("E31 有人物但缺 looks 的镜:", bad or "无（14 镜全部逐镜指定）")
