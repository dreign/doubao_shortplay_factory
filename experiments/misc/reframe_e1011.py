# -*- coding: utf-8 -*-
"""E10/E11 frame 已重写，旧图挪走后重出。"""
import json
import os
import shutil
import sys
import time

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
P = "project2"
sys.path.insert(0, ROOT)
import worker as W

EPS = ["E10", "E11"]
FIRST = os.path.join(ROOT, "projects", P, "镜头", "首帧")
BAK = os.path.join(FIRST, "_旧_20261203_5")
os.makedirs(BAK, exist_ok=True)

todo = {}
for ep in EPS:
    spec = json.load(open(os.path.join(ROOT, "projects", P, "镜头", "首帧表_%s.json" % ep), encoding="utf-8"))
    todo[ep] = [s["name"] for s in spec["shots"]]

moved = 0
for ep, names in todo.items():
    for n in names:
        src = os.path.join(FIRST, "首帧_%s.png" % n)
        if os.path.exists(src):
            shutil.move(src, os.path.join(BAK, "首帧_%s.png" % n))
            moved += 1
print("旧图备份 %d 张" % moved, flush=True)

t_all = time.time()
done = 0
total = sum(len(v) for v in todo.values())
for ep, names in todo.items():
    print("\n=== %s %d 镜 %s" % (ep, len(names), time.strftime("%H:%M:%S")), flush=True)
    try:
        n = W.fill_frames(P, ep, only=names)
        done += n
        print("=== %s %d/%d" % (ep, n, len(names)), flush=True)
    except Exception as e:
        print("=== %s 异常 %s" % (ep, e), flush=True)
    print("累计 %d/%d %.1f min" % (done, total, (time.time() - t_all) / 60), flush=True)
print("\n全部结束 %d/%d %.1f min" % (done, total, (time.time() - t_all) / 60), flush=True)