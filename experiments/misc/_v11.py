# -*- coding: utf-8 -*-
import os, json, glob
P = "projects/project2"
tot = [0]*5
print("%-6s %4s %4s %4s %4s %4s" % ("集", "镜", "首帧", "预览", "正式", "配音"))
for f in sorted(glob.glob(os.path.join(P, "镜头", "首帧表_E*.json"))):
    if "_bak_" in f: continue
    d = json.load(open(f, encoding="utf-8"))
    ep = d.get("episode") or os.path.basename(f).replace("首帧表_", "").replace(".json", "")
    shots = [s["name"] for s in (d.get("shots") or [])]
    n = len(shots)
    def cnt(dirs):
        c = 0
        for s in shots:
            for dd in dirs:
                if os.path.exists(os.path.join(P, dd, ep, s + ".mp4")):
                    c += 1; break
        return c
    fr = sum(1 for s in shots if os.path.exists(os.path.join(P, "镜头", "首帧", "首帧_%s.png" % s)))
    pv = cnt(["产出/预览"])
    fn = cnt(["产出/正式"])
    vo = cnt(["产出/配音"])
    tot = [tot[0]+n, tot[1]+fr, tot[2]+pv, tot[3]+fn, tot[4]+vo]
    print("%-6s %4d %4d %4d %4d %4d" % (ep, n, fr, pv, fn, vo))
print("\n合计 镜 %d / 首帧 %d / 预览 %d / 正式 %d / 配音 %d" % tuple(tot))
