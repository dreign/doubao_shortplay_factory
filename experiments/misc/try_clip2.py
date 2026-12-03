# -*- coding: utf-8 -*-
"""第二轮：双人/过肩镜加裁切契约，看能不能压成半身。"""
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

TAIL1 = "两个人的画框下缘都切在腰带处，膝盖和脚在画外，不必全身入画。"
TAIL2 = "取两人的胸部以上，画框下缘压过胸口，腰以下在画外。"

CASES = [
    ("EP007_S02", "E", TAIL1),
    ("EP007_S02", "F", TAIL2),
    ("EP007_S10", "G", TAIL2),
    ("EP007_S06", "H", TAIL2),
]

d = json.load(open(os.path.join(ROOT, "镜头", "首帧表_E07.json"), encoding="utf-8"))
stamp = time.strftime("%H%M%S")
for name, tag, tail in CASES:
    base = next(x for x in d["shots"] if x["name"] == name)
    files, roles = [], []
    for r in base["refs"]:
        k = kind_of.get(r)
        fp = A.resolve_file(P, k, r) if k else ""
        if fp:
            files.append(fp)
            roles.append("%s（%s）" % (r, k))
    s = dict(base)
    s["frame"] = base["frame"] + tail
    prompt = W.frame_prompt(s, roles, P)
    out = os.path.join(CAND, "%s_%s_%s.png" % (name, tag, stamp))
    t0 = time.time()
    try:
        FE.generate(files, prompt, out, seed=20261203, tag=name + tag)
        print("%s-%s OK %.1fs refs=%d" % (name, tag, time.time() - t0, len(files)), flush=True)
    except Exception as e:
        print("%s-%s FAIL %s" % (name, tag, str(e)[:160]), flush=True)