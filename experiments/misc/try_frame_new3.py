# -*- coding: utf-8 -*-
"""用重写后的 frame 试出 3 张首帧（单人 / 双人 / 空镜），验证写法是否出单帧。"""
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
CAND = os.path.join(ROOT, "镜头", "首帧", "候选")
os.makedirs(CAND, exist_ok=True)

CASES = [("E04", "EP004_S01"), ("E05", "EP005_S05"), ("E06", "EP006_S06")]

idx = A.load_index(P)
kind_of = {}
for k in ("人物", "场景", "道具"):
    for nm in (idx.get(k) or {}):
        kind_of[nm] = k

stamp = time.strftime("%H%M%S")
for ep, name in CASES:
    d = json.load(open(os.path.join(ROOT, "镜头", "首帧表_%s.json" % ep), encoding="utf-8"))
    s = next(x for x in d["shots"] if x["name"] == name)
    files, roles, miss = [], [], []
    for r in s["refs"]:
        k = kind_of.get(r)
        fp = A.resolve_file(P, k, r) if k else ""
        if fp:
            files.append(fp)
            roles.append("%s（%s）" % (r, k))
        else:
            miss.append(r)
    prompt = W.frame_prompt(s, roles, P)
    out = os.path.join(CAND, "首帧_%s_new_%s.png" % (name, stamp))
    t0 = time.time()
    try:
        FE.generate(files, prompt, out, seed=20261203, tag=name)
        print("%s OK %.1fs refs=%d miss=%s -> %s" % (name, time.time() - t0, len(files), miss, os.path.basename(out)))
    except Exception as e:
        print("%s FAIL %s" % (name, str(e)[:200]))
    print("   prompt:", prompt[:220].replace("\n", " "))
