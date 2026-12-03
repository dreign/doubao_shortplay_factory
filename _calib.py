# -*- coding: utf-8 -*-
"""标定：对已知好/坏首帧算基础特征，用来定分格与叠影的阈值。"""
import os
import sys

import numpy as np
from PIL import Image

P2 = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project2"
CASES = [
    ("EP027_S18", "bad_panel", os.path.join(P2, r"镜头\首帧\_旧_20261203\首帧_EP027_S18.png")),
    ("EP017_S03", "bad_panel", os.path.join(P2, r"镜头\首帧\候选\首帧_EP017_S03.png")),
    ("EP017_S03_fix3", "good", os.path.join(P2, r"镜头\首帧\候选\首帧_EP017_S03_fix3_125742.png")),
    ("EP026_S06", "bad_ghost", os.path.join(P2, r"镜头\首帧\首帧_EP026_S06.png")),
    ("EP001_S08", "good", os.path.join(P2, r"镜头\首帧\首帧_EP001_S08.png")),
    ("场景_县衙门口", "good", os.path.join(P2, r"资产\场景\县衙门口.png")),
]


def bands(gray):
    """返回候选分隔横带 [(y0,y1)]：低方差、窄、横贯整幅。"""
    h = gray.shape[0]
    std = gray.std(axis=1)
    low = std < 9.0
    out, i = [], 0
    while i < h:
        if low[i]:
            j = i
            while j < h and low[j]:
                j += 1
            if 2 <= (j - i) <= h * 0.06:
                out.append((i, j))
            i = j
        else:
            i += 1
    return out


def lap_var(gray):
    g = gray.astype(np.float32)
    lap = (-4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:])
    return float(lap.var())


print("%-18s %-10s %-12s %6s %6s %8s %8s" % ("case", "tag", "size", "bands", "stdmin", "lapvar", "rowdiff"))
for name, tag, fp in CASES:
    if not os.path.exists(fp):
        print(name, "MISSING", fp)
        continue
    im = Image.open(fp).convert("L")
    g = np.array(im)
    b = bands(g)
    # 分带后各带高度
    hs = []
    prev = 0
    for y0, y1 in b:
        hs.append(y0 - prev)
        prev = y1
    hs.append(g.shape[0] - prev)
    print("%-18s %-10s %-12s %6d %6.1f %8.0f %8s" % (
        name, tag, "%dx%d" % im.size, len(b), g.std(axis=1).min(), lap_var(g), hs))
