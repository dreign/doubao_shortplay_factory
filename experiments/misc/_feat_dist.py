# -*- coding: utf-8 -*-
"""看废帧清单里各特征的分布，给阈值找落点。"""
import json
import os
import statistics as st

P2 = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project2"
d = json.load(open(os.path.join(P2, "状态", "废帧清单_20261203.json"), encoding="utf-8"))
rows = d["rows"]


def q(key):
    v = sorted(r["feat"].get(key, 0) for r in rows if r["feat"])
    n = len(v)
    return [round(v[int(n * p)], 2) for p in (0.05, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99)], v[-1]


for k in ("bands", "seam13", "seam23", "v3", "v2", "lapvar"):
    print(k, q(k))

print("\n--- 锚点 ---")
for nm in ("EP001_S08", "EP017_S03", "EP026_S06", "EP001_S01"):
    r = next((x for x in rows if x["name"] == nm), None)
    if r:
        print(nm, r["level"], r["flags"], json.dumps(r["feat"]), "frame_len", r["frame_len"])
print("\n--- bands>=3 的镜数 ---", sum(1 for r in rows if r["feat"].get("bands", 0) >= 3))
print("--- 两项 seam 都 >=2.6 ---",
      sum(1 for r in rows if r["feat"].get("seam13", 0) >= 2.6 and r["feat"].get("seam23", 0) >= 2.6))
print("--- 任一项 >=3.5 ---",
      sum(1 for r in rows if max(r["feat"].get("seam13", 0), r["feat"].get("seam23", 0)) >= 3.5))
