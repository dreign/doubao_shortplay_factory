# -*- coding: utf-8 -*-
import glob, json
from PIL import Image
fs = sorted(glob.glob("projects/project2/镜头/首帧/*.png"))[:3]
for f in fs:
    im = Image.open(f); print(f.split("\\")[-1], im.size)
d = json.load(open("projects/project2/镜头/首帧表_E01.json", encoding="utf-8"))
print("顶层键:", list(d.keys()))
s = d["shots"][0]
print("镜字段:", list(s.keys()))
print("样例:", {k: (str(v)[:60]) for k, v in s.items()})
lens = sorted({x.get("len") for x in d["shots"] if x.get("len")})
print("len 取值:", lens)
