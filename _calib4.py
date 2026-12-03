# -*- coding: utf-8 -*-
"""标定 v4：把画面按 2/3/4 段切，看「段间相似度」能否识别拼版。"""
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


def segsim(g, n, axis=0):
    """把图沿 axis 切 n 段，缩到 40x40，两两相关系数的最小值/均值。"""
    if axis == 0:
        parts = np.array_split(g, n, axis=0)
    else:
        parts = np.array_split(g, n, axis=1)
    vs = []
    for p in parts:
        im = Image.fromarray(p).resize((40, 40), Image.BILINEAR)
        vs.append(np.asarray(im, dtype=np.float32).ravel())
    cs = []
    for i in range(n):
        for j in range(i + 1, n):
            a, b = vs[i] - vs[i].mean(), vs[j] - vs[j].mean()
            d = (np.linalg.norm(a) * np.linalg.norm(b)) or 1e-6
            cs.append(float(a @ b / d))
    return (min(cs), float(np.mean(cs))) if cs else (0.0, 0.0)


print("%-12s %-9s %s" % ("case", "tag", "vert3(min/avg)  vert2  vert4  horiz2  horiz3"))
for name, tag, fp in CASES:
    if not os.path.exists(fp):
        print(name, "MISSING")
        continue
    g = np.asarray(Image.open(fp).convert("L"))
    v3 = segsim(g, 3, 0)
    v2 = segsim(g, 2, 0)
    v4 = segsim(g, 4, 0)
    h2 = segsim(g, 2, 1)
    h3 = segsim(g, 3, 1)
    print("%-12s %-9s v3 %.2f/%.2f  v2 %.2f  v4 %.2f  h2 %.2f  h3 %.2f" % (
        name, tag, v3[0], v3[1], v2[0], v4[0], h2[0], h3[0]))
