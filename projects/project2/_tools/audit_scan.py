# -*- coding: utf-8 -*-
"""审稿扫描：敏感词 / 现代词 / 角色 / 场景时间 / 台词清单。"""
import os, sys, json, re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACTORY = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, FACTORY)
os.chdir(FACTORY)
import script_engine as SE

P = "project2"
EPS = ["EP%03d" % i for i in range(1, 31)]
SENS = ["血", "跪下", "巴掌", "床", "胸口", "大腿", "礼物", "伺候"]
MODERN = ["信息差", "系统", "满文", "心理战", "剧本", "演技", "套路", "团队", "心理", "证据链",
          "逻辑", "问题", "情况", "状态", "时间", "分钟", "小时", "秒", "公里", "电话", "照片",
          "视频", "规则", "标准", "目标", "专业", "方案", "计划书"]

sens_hits, modern_hits, chars, times, places = [], [], {}, {}, {}
all_lines = []
for ep in EPS:
    t, _ = SE.read_text(P, ep, "剧本")
    parsed = SE.parse_script(t, ep)
    for s in parsed["scenes"]:
        times.setdefault(s["time"], []).append(ep + "-" + s["id"])
        places.setdefault(s["place"], []).append(ep)
    for sh in parsed["shots"]:
        for d in sh["lines"]:
            if d.get("speaker"):
                chars.setdefault(d["speaker"], []).append(ep)
    for i, ln in enumerate(t.splitlines(), 1):
        for w in SENS:
            if w in ln:
                sens_hits.append((ep, i, w, ln.strip()))
        for w in MODERN:
            if w in ln:
                modern_hits.append((ep, i, w, ln.strip()))
        all_lines.append("%s:%d %s" % (ep, i, ln))

print("== 敏感词 ==")
for h in sens_hits:
    print(h[0], h[1], h[2], h[3][:70])
print("\n== 现代/时代词 ==")
for h in modern_hits:
    print(h[0], h[1], h[2], h[3][:70])
print("\n== 角色表 ==")
for k in sorted(chars, key=lambda x: -len(chars[x])):
    print(k, len(chars[k]), "首次", chars[k][0])
print("\n== 时间词 ==")
for k, v in times.items():
    print(repr(k), len(v))
print("\n== 地点 ==")
for k, v in places.items():
    print(k, len(v), v[:6])
open(os.path.join(HERE, "状态", "审稿_全剧文本.txt"), "w", encoding="utf-8").write("\n".join(all_lines))
