# -*- coding: utf-8 -*-
"""project3 小说目录去重：旧稿 小说.md 归档到 小说/历史/，索引只留现行稿。"""
import json
import os
import shutil

ND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "projects", "project3", "小说")
old = os.path.join(ND, "小说.md")
if os.path.exists(old):
    bd = os.path.join(ND, "历史")
    os.makedirs(bd, exist_ok=True)
    shutil.move(old, os.path.join(bd, "小说_旧稿_20261203_111428.md"))
ip = os.path.join(ND, "索引.json")
idx = json.load(open(ip, encoding="utf-8"))
idx.pop("小说.md", None)
json.dump(idx, open(ip, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps({"novels": sorted(idx.keys()),
                  "files": sorted(os.listdir(ND))}, ensure_ascii=False))
