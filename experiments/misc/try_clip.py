# -*- coding: utf-8 -*-
"""对照实验：站姿人物镜怎么才能压成半身/近景。基线 = E07_S05 现在的 frame。"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import assets as A  # noqa: E402
import worker as W  # noqa: E402
import frame_engine as FE  # noqa: E402

P = "project2"
ROOT = os.path.join(HERE, "projects", P)
CAND = os.path.join(ROOT, "镜头", "首帧", "候选", "裁切实验")
os.makedirs(CAND, exist_ok=True)

idx = A.load_index(P)
kind_of = {}
for k in ("人物", "场景", "道具"):
    for nm in (idx.get(k) or {}):
        kind_of[nm] = k

d = json.load(open(os.path.join(ROOT, "镜头", "首帧表_E07.json"), encoding="utf-8"))
base = next(x for x in d["shots"] if x["name"] == "EP007_S05")
BASE = base["frame"]

VARIANTS = {
    "A": BASE,
    "B": BASE + "画框下缘切在他的腰带处，腰以下全部在画外，画面里只有胸口到头顶。",
    "C": BASE + "镜头贴近，画面下三分之一横过一道牢门木栏，把他腰以下整个挡住。",
    "D": "近景，135mm 长焦，平视，浅景深压缩空间。" + BASE.split("。", 1)[1] + "画框只收他的上半身，肩膀以下切掉。",
}

files, roles = [], []
for r in base["refs"]:
    k = kind_of.get(r)
    fp = A.resolve_file(P, k, r) if k else ""
    if fp:
        files.append(fp)
        roles.append("%s（%s）" % (r, k))

stamp = time.strftime("%H%M%S")
for tag, fr in VARIANTS.items():
    s = dict(base)
    s["frame"] = fr
    prompt = W.frame_prompt(s, roles, P)
    out = os.path.join(CAND, "EP007_S05_%s_%s.png" % (tag, stamp))
    t0 = time.time()
    try:
        FE.generate(files, prompt, out, seed=20261203, tag="S05" + tag)
        print("%s OK %.1fs -> %s" % (tag, time.time() - t0, os.path.basename(out)), flush=True)
    except Exception as e:
        print("%s FAIL %s" % (tag, str(e)[:160]), flush=True)