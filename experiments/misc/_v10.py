# -*- coding: utf-8 -*-
import os, json, glob
P = "projects/project2"
rows = []
for f in sorted(glob.glob(os.path.join(P, "镜头", "首帧表_E*.json"))):
    if "_bak_" in f: continue
    d = json.load(open(f, encoding="utf-8"))
    ep = d.get("episode") or os.path.basename(f).replace("首帧表_", "").replace(".json", "")
    n = len(d.get("shots") or [])
    fr = len(glob.glob(os.path.join(P, "镜头", "首帧", "首帧_%s_*.png" % ep)))
    pv = len(glob.glob(os.path.join(P, "产出", "预览", ep, "*.mp4")))
    fn = len(glob.glob(os.path.join(P, "产出", "正式", ep, "*.mp4")))
    vo = len(glob.glob(os.path.join(P, "产出", "配音", ep, "*.mp4")))
    rows.append((ep, n, fr, pv, fn, vo))
print("%-6s %4s %4s %4s %4s %4s" % ("集", "镜", "首帧", "预览", "正式", "配音"))
for r in rows:
    print("%-6s %4d %4d %4d %4d %4d" % r)
print()
print("合计 镜 %d / 首帧 %d / 预览 %d / 正式 %d / 配音 %d" % tuple(sum(x[i] for x in rows) for i in (1,2,3,4,5)))
fin = glob.glob(os.path.join(P, "产出", "成片", "*.mp4"))
print("成片:", [os.path.basename(x) for x in fin])
