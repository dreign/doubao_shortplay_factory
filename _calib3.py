# -*- coding: utf-8 -*-
"""标定 v3：肤色块投影——三格会在垂直方向出现多个「脸峰」，叠影会在水平方向散成多块。"""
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


def skin_mask(im):
    a = np.asarray(im.convert("RGB"), dtype=np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b
    cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b
    return (y > 70) & (cb > 133) & (cb < 173) & (cr > 77) & (cr < 127)


def peaks(prof, min_h, gap):
    """返回显著峰 [(pos, height)]，非极大抑制。"""
    p = prof.copy()
    out = []
    while True:
        i = int(p.argmax())
        if p[i] < min_h:
            break
        out.append((i, float(p[i])))
        lo, hi = max(0, i - gap), min(len(p), i + gap + 1)
        p[lo:hi] = 0
    return sorted(out)


print("%-12s %-9s %6s  %s" % ("case", "tag", "skin%", "row peaks (y:share)   | col peaks"))
for name, tag, fp in CASES:
    if not os.path.exists(fp):
        print(name, "MISSING")
        continue
    im = Image.open(fp)
    m = skin_mask(im)
    h, w = m.shape
    rows = m.sum(axis=1) / float(w)
    cols = m.sum(axis=0) / float(h)
    # 平滑
    k = np.ones(9) / 9.0
    rows = np.convolve(rows, k, "same")
    cols = np.convolve(cols, k, "same")
    rp = peaks(rows, 0.05, int(h * 0.08))
    cp = peaks(cols, 0.05, int(w * 0.10))
    print("%-12s %-9s %6.1f  %s   | %s" % (
        name, tag, 100.0 * m.mean(),
        "  ".join("%d:%0.2f" % (y, v) for y, v in rp[:6]),
        "  ".join("%d:%0.2f" % (x, v) for x, v in cp[:6])))
