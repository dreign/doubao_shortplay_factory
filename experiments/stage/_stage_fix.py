# -*- coding: utf-8 -*-
"""修正：跨阶段 / 同阶段多套的 look 保留 eps，不硬塞 cast。
阶段只接管「区间完整落在单一阶段内」的造型；其余仍是精确区间。
"""
import glob
import json
import os

import assets as A

P = "project2"

# 这三个的区间跨了阶段（或同阶段内换装），回滚成 eps
RESTORE = [("人物", "沈照夜", "暗卫窄袖"), ("人物", "沈照夜", "宫装"), ("人物", "摄政王", "朝服")]

idx = A.load_index(P)
baks = sorted(glob.glob(A.index_path(P) + ".bak_*"))
old = {}
if baks:
    prev = json.load(open(baks[-1], encoding="utf-8"))
    for kind, name, lid in RESTORE:
        for l in ((prev.get(kind) or {}).get(name) or {}).get("looks") or []:
            if l.get("id") == lid:
                old[(kind, name, lid)] = list(l.get("eps") or [])

for kind, name, lid in RESTORE:
    for l in ((idx.get(kind) or {}).get(name) or {}).get("looks") or []:
        if l.get("id") != lid:
            continue
        l["eps"] = old.get((kind, name, lid)) or l.get("eps") or []
        l.pop("stages", None)
        l.pop("_migrated", None)
        print("回滚 %s.%s -> eps=%s" % (name, lid, l["eps"]))

A.save_index(P, idx)

# cast 与 eps 对齐：摄政王全靠精确区间，沈照夜 P3 交给 eps
st = A.load_stages(P)
st["cast"].pop("摄政王", None)
st["cast"].setdefault("沈照夜", {}).pop("P3", None)
st["_note"] = ("阶段=连续集段，一段一套造型。只接管区间完整落在单阶段内的造型；"
               "同一阶段内换装、或区间跨阶段的，走 look.eps / 镜头 looks。")
A.save_stages(P, st)
print("\ncast 现状:")
for who, m in st["cast"].items():
    print("  %-5s %s" % (who, m))
