# -*- coding: utf-8 -*-
"""通用联系表：python make_sheet.py project2 E18 [E13 E23 ...]
一集一张，带镜名与秒数，输出到 <项目>/状态/联系表_<EP>.jpg"""
import os, sys, json
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))


def build(proj, ep, cols=6):
    P = os.path.join(ROOT, "projects", proj)
    FR = os.path.join(P, "镜头", "首帧")
    tp = os.path.join(P, "镜头", "首帧表_%s.json" % ep)
    t = json.load(open(tp, encoding="utf-8"))
    shots = t["shots"]
    OUT = os.path.join(P, "状态", "联系表_%s.jpg" % ep)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    CW, CH, PAD, LAB = 240, 420, 6, 24
    rows = (len(shots) + cols - 1) // cols
    W = cols * (CW + PAD) + PAD
    H = rows * (CH + LAB + PAD) + PAD
    sheet = Image.new("RGB", (W, H), (24, 24, 26))
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 16)
    except Exception:
        font = ImageFont.load_default()
    miss = 0
    for i, s in enumerate(shots):
        fp = os.path.join(FR, "首帧_%s.png" % s["name"])
        if not os.path.exists(fp):
            miss += 1
            continue
        im = Image.open(fp).convert("RGB")
        im.thumbnail((CW, CH))
        r, c = divmod(i, cols)
        x = PAD + c * (CW + PAD)
        y = PAD + r * (CH + LAB + PAD)
        sheet.paste(im, (x + (CW - im.width) // 2, y + (CH - im.height) // 2))
        d.text((x + 4, y + CH + 2),
               "%s · %ds" % (s["name"].split("_")[-1], round((s.get("len") or 124) / 24)),
               fill=(200, 200, 205), font=font)
    sheet.save(OUT, quality=86)
    print("%s 联系表 -> %s  %dx%d  缺图 %d" % (ep, OUT, sheet.size[0], sheet.size[1], miss))


if __name__ == "__main__":
    proj = sys.argv[1]
    for ep in sys.argv[2:]:
        build(proj, ep)
