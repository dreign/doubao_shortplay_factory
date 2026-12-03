# -*- coding: utf-8 -*-
"""标定 v5：Hough 水平线——看拼版图是否有「两条等距横线」。"""
import os

import cv2
import numpy as np

P2 = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project2"
CASES = [
    ("EP027_S18", "bad_panel", os.path.join(P2, r"镜头\首帧\_旧_20261203\首帧_EP027_S18.png")),
    ("EP017_S03", "bad_panel", os.path.join(P2, r"镜头\首帧\首帧_EP017_S03.png")),
    ("EP026_S06", "bad_ghost", os.path.join(P2, r"镜头\首帧\首帧_EP026_S06.png")),
    ("EP017_fix3", "good", os.path.join(P2, r"镜头\首帧\候选\首帧_EP017_S03_fix3_125742.png")),
    ("EP001_S08", "good", os.path.join(P2, r"镜头\首帧\首帧_EP001_S08.png")),
    ("EP001_S02", "good", os.path.join(P2, r"镜头\首帧\首帧_EP001_S02.png")),
    ("EP004_S01", "suspect", os.path.join(P2, r"镜头\首帧\首帧_EP004_S01.png")),
    ("场景_县衙", "good", os.path.join(P2, r"资产\场景\县衙门口.png")),
]


def hlines(fp):
    # cv2.imread 在中文路径下会静默返回 None，必须走 imdecode
    g = cv2.imdecode(np.fromfile(fp, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    h, w = g.shape
    edges = cv2.Canny(g, 60, 160)
    ls = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=80,
                         minLineLength=int(w * 0.55), maxLineGap=int(w * 0.06))
    hs = []
    if ls is not None:
        for x1, y1, x2, y2 in ls[:, 0]:
            if x2 == x1:
                continue
            ang = abs(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
            if ang < 3.0 and abs(x2 - x1) > w * 0.55:
                hs.append((min(y1, y2), abs(x2 - x1)))
    # 合并近邻
    hs.sort()
    groups = []
    for y, ln in hs:
        if groups and y - groups[-1][-1][0] <= 8:
            groups[-1].append((y, ln))
        else:
            groups.append([(y, ln)])
    ys = [int(np.mean([y for y, _ in g_])) for g_ in groups]
    return h, w, ys


print("%-12s %-9s %s" % ("case", "tag", "horizontal lines y (share of h)"))
for name, tag, fp in CASES:
    if not os.path.exists(fp):
        print(name, "MISSING")
        continue
    h, w, ys = hlines(fp)
    print("%-12s %-9s n=%d  %s" % (name, tag, len(ys),
                                   "  ".join("%d(%.2f)" % (y, y / h) for y in ys[:8])))
