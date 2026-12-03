# -*- coding: utf-8 -*-
"""实验：把"画面内容"提到提示词最前，看 frame 的权重够不够。"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import assets as A  # noqa: E402
import worker as W  # noqa: E402
import frame_engine as FE  # noqa: E402

P = "project2"
ROOT = os.path.join(HERE, "projects", P)
CAND = os.path.join(ROOT, "镜头", "首帧", "候选", "权重实验")
os.makedirs(CAND, exist_ok=True)

idx = A.load_index(P)
kind_of = {}
for k in ("人物", "场景", "道具"):
    for nm in (idx.get(k) or {}):
        kind_of[nm] = k

CASES = [("E07", "EP007_S06"), ("E07", "EP007_S09")]

d = json.load(open(os.path.join(ROOT, "镜头", "首帧表_E07.json"), encoding="utf-8"))
stamp = time.strftime("%H%M%S")
for ep, name in CASES:
    s = next(x for x in d["shots"] if x["name"] == name)
    files, roles = [], []
    for r in s["refs"]:
        k = kind_of.get(r)
        fp = A.resolve_file(P, k, r) if k else ""
        if fp:
            files.append(fp)
            roles.append("%s（%s）" % (r, k))
    full = W.frame_prompt(s, roles, P)
    m = re.search(r"画面内容（定格在这一镜的第一帧）：(.+?)(?=。接戏|。保持|。9:16|。电影|。只输出|$)", full, re.S)
    body = m.group(1) if m else s["frame"]
    head = ("9:16 竖屏，电影级写实质感。先定构图：%s。参考图只提供长相、发型、服装与场景陈设，"
            "不要照搬设定稿的排版、分格、白底、多视角排列。人物服装照参考图，不另加衣物。"
            "只输出一幅完整画面：整幅一张照片，不分格、不做多视角拼版、不并排小图、不加边框。"
            "画面无任何文字、字幕、水印。" % body)
    out = os.path.join(CAND, "%s_ov_%s.png" % (name, stamp))
    t0 = time.time()
    try:
        FE.generate(files, head, out, seed=20261203, tag=name + "ov")
        print("%s OK %.1fs" % (name, time.time() - t0), flush=True)
    except Exception as e:
        print("%s FAIL %s" % (name, str(e)[:160]), flush=True)
    print("   prompt:", head[:150], flush=True)