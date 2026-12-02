# -*- coding: utf-8 -*-
"""按 worker 的新 prompt 构建器渲染单镜，验证原生语音（多说话人）。"""
import os, shutil, sys, time
root = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
sys.path.insert(0, root)
os.chdir(root)
import worker as W

shot = sys.argv[1] if len(sys.argv) > 1 else "E06_S02"
ep = shot.split("_")[0]
s = next(x for x in W.shots_of("project1", ep) if x["name"] == shot)
print("=== PROMPT ===")
p = W.h3_prompt(s)
print(p)
print("=== /PROMPT ===")
first = os.path.join(root, "projects", "project1", "镜头", "首帧", "首帧_%s.png" % shot)
shutil.copy2(first, os.path.join(W.INP, "首帧_%s.png" % shot))
tag = "_h3voice_%s" % shot
t0 = time.time()
st = W.wait(W.post(W.graph(shot, s["len"], p, "preview", tag)), timeout=900)
src = os.path.join(W.OUT, tag + ".mp4")
print("status", st, "exists", os.path.exists(src), "min", round((time.time() - t0) / 60, 2))
print(src)
