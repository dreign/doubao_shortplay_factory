# -*- coding: utf-8 -*-
"""把 E02 的 26 张首帧拼成一张联系表，带镜名与秒数。"""
import os, json
from PIL import Image, ImageDraw, ImageFont

P = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project3"
FR = os.path.join(P, "镜头", "首帧")
OUT = os.path.join(P, "状态", "联系表_E02.jpg")
os.makedirs(os.path.dirname(OUT), exist_ok=True)

t = json.load(open(os.path.join(P, "镜头", "首帧表_E02.json"), encoding="utf-8"))
shots = t["shots"]

COLS, CW, CH, PAD, LAB = 6, 260, 455, 6, 26
rows = (len(shots) + COLS - 1) // COLS
W = COLS * (CW + PAD) + PAD
H = rows * (CH + LAB + PAD) + PAD
sheet = Image.new("RGB", (W, H), (24, 24, 26))
d = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 17)
except Exception:
    font = ImageFont.load_default()

for i, s in enumerate(shots):
    fp = os.path.join(FR, "首帧_%s.png" % s["name"])
    if not os.path.exists(fp):
        continue
    im = Image.open(fp).convert("RGB")
    im.thumbnail((CW, CH))
    r, c = divmod(i, COLS)
    x = PAD + c * (CW + PAD)
    y = PAD + r * (CH + LAB + PAD)
    sheet.paste(im, (x + (CW - im.width) // 2, y + (CH - im.height) // 2))
    d.text((x + 4, y + CH + 3),
           "%s · %ds" % (s["name"].split("_")[-1], round(s["len"] / 24)),
           fill=(200, 200, 205), font=font)

sheet.save(OUT, quality=88)
print("联系表 ->", OUT, sheet.size)
