# -*- coding: utf-8 -*-
"""标定 v2：用「行间跳变」找拼接线，看三格图与正常图能否分开。"""
import os

import numpy as np
from PIL import Image

P2 = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project2"
CASES = [
    ("EP027_S18", "bad_panel", os.path.join(P2, r"镜头\首帧\_旧_20261203\首帧_EP027_S18.png")),
    ("EP017_S03", "bad_panel", os.path.join(P2, r"镜头\首帧\首帧_EP017_S03.png")),
    ("EP017_fix3", "good", os.path.join(P2, r"镜头\首帧\候选\首帧_EP017_S03_fix3_125742.png")),
    ("EP026_S06", "bad_ghost", os.path.join(P2, r"镜头\首帧\首帧_EP026_S06.png")),
    ("EP001_S08", "good", os.path.join(P2, r"镜头\首帧\首帧_EP001_S08.png")),
    ("场景_县衙", "good", os.path.join(P2, r"资产\场景\县衙门口.png")),
]


def cut_score(g):
    """相邻行平均绝对差；拼接线会是尖峰。返回 (d, 归一化后 top 峰)。"""
    gf = g.astype(np.float32)
    d = np.abs(np.diff(gf, axis=0)).mean(axis=1)
    med = np.median(d) + 1e-6
    return d, d / med


print("%-12s %-9s %-11s %6s %6s %6s   %s" % ("case", "tag", "size", "med", "p99", "max", "top peaks(y:ratio)"))
for name, tag, fp in CASES:
    if not os.path.exists(fp):
        print(name, "MISSING")
        continue
    im = Image.open(fp)
    g = np.array(im.convert("L"))
    d, r = cut_score(g)
    h = g.shape[0]
    top = np.argsort(r)[-6:][::-1]
    peaks = []
    for y in sorted(top):
        peaks.append("%d:%0.1f" % (y, r[y]))
    print("%-12s %-9s %-11s %6.1f %6.1f %6.1f   %s" % (
        name, tag, "%dx%d" % im.size, float(np.median(d)), float(np.percentile(d, 99)),
        float(d.max()), "  ".join(peaks)))
    # 三格假设：在 h/3、2h/3 附近 ±6% 处是否有强峰
    for frac in (1 / 3, 2 / 3):
        y0 = int(h * frac)
        lo, hi = int(y0 - h * 0.06), int(y0 + h * 0.06)
        seg = r[lo:hi]
        print("      y~%d(+/-6%%) best %.1f at %d" % (y0, float(seg.max()), lo + int(seg.argmax())))
