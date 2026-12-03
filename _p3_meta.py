# -*- coding: utf-8 -*-
"""project3 元信息对齐：1 集 / 30 秒 / 宋代 / 首帧表已建。"""
import json
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "projects", "project3")
mp = os.path.join(ROOT, "project.json")
meta = json.load(open(mp, encoding="utf-8"))
meta["title"] = "纸友真真"
meta["alias"] = "纸友真真"
meta["genre"] = "古风带货短剧"
meta["era"] = "宋代"
meta["format"] = {"aspect": "9:16", "fps": 24, "episodes": 1, "target_sec": 30}
meta["stage"] = "首帧表已生成：1 集 10 镜 / 30.4 s，方案编号已回填，待出首帧"
meta["source"] = "纸友真真.md（md，1155 字）"
json.dump(meta, open(mp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(meta, ensure_ascii=False, indent=1))
