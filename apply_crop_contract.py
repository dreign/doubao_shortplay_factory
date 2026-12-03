# -*- coding: utf-8 -*-
"""给人物镜的 frame 尾部补"裁切契约"，再重出首帧。

实测（E07_S05 四变体 + S02/S10/S06）：
  - 只写"中景/近景" → 出全身证件照（定妆图是全身，模型照抄）
  - 加"画框切在腰带" → 变近景，但"切"是概念，靠运气
  - 加"前景一道木栏横在画面下缘" → 最稳，还自带景深
  - 双人档无论怎么裁都出全身：竖幅要装两个人 → 只能改"前后错开、一实一虚"

用法：
  python apply_crop_contract.py --dry     # 只打印改动
  python apply_crop_contract.py --go      # 写盘 + 备份旧图 + 重出
"""
import argparse
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

P = "project2"
ROOT = os.path.join(HERE, "projects", P)
FRAME_DIR = os.path.join(ROOT, "镜头", "首帧")
EPS = ["E07", "E08", "E09"]
MARK = "画框"

BAR = [
    ("县衙大牢", "牢门木栅"),
    ("证物房", "堆叠的木箱边沿"),
    ("县衙门口", "石阶前的石栏"),
    ("客栈", "方桌的桌沿"),
    ("客房", "门框"),
    ("二堂", "案沿"),
]


def bar_of(loc):
    for k, v in BAR:
        if k in (loc or ""):
            return v
    return "门框"


def contract(frame, loc, plan):
    """返回要追加的一句；不需要时返回空串。"""
    if MARK in frame:
        return ""
    # 跪 / 伏 / 趴 / 贴地 的镜不要腰部遮挡：遮挡物会挡住头或压在空处
    if re.search(r"跪|伏|趴|贴地|膝行|磕头|叩首", frame):
        return ""
    head = frame[:8]
    two = bool(re.search(r"[PF]0?[23]", plan or ""))
    bar = bar_of(loc)
    if head.startswith("大全景") or head.startswith("全景"):
        return ""
    if head.startswith("中景") or head.startswith("中近景"):
        if two:
            return ("两人前后错开半个身位：前方人物实焦占画面主体，后方人物退到焦外只剩轮廓和色块；"
                    "画面前景有一道虚化的%s横过下缘，挡住两人腰以下。" % bar)
        return "画面前景有一道虚化的%s横过画面下缘，挡住他腰以下。" % bar
    if head.startswith("近景"):
        if two:
            return "两人前后错开，前方人物实焦，后方只留轮廓和色块；画框下缘切在前方人物的腰带处。"
        return "画框下缘切在他的腰带处，腰以下全部在画外，画面里只有胸口到头顶。"
    return ""


def person_kinds():
    import assets as A
    idx = A.load_index(P)
    return set((idx.get("人物") or {}).keys())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    people = person_kinds()
    plan_log = []
    changed = 0
    for ep in EPS:
        fp = os.path.join(ROOT, "镜头", "首帧表_%s.json" % ep)
        d = json.load(open(fp, encoding="utf-8"))
        touched = False
        for s in d["shots"]:
            refs = s.get("refs") or []
            if not any(r in people for r in refs):
                continue
            add = contract(s.get("frame") or "", s.get("loc"), s.get("plan"))
            if not add:
                continue
            plan_log.append((s["name"], s["frame"][:14], add[:26]))
            changed += 1
            if a.go:
                s["frame"] = s["frame"].rstrip("。") + "。" + add
                parts = [x.strip(" 。") for x in re.split(r"[，；。]", s["frame"]) if x.strip()]
                s["anchors"] = parts[1:4]
                touched = True
        if a.go and touched:
            json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("需要加裁切契约 %d 镜" % changed)
    for n, h, ad in plan_log[:8]:
        print("  %-12s %-14s → %s…" % (n, h, ad))
    if not a.go:
        print("（dry run，未写盘）")
        return

    # handoff 跟着新 frame 重排
    for ep in EPS:
        fp = os.path.join(ROOT, "镜头", "首帧表_%s.json" % ep)
        d = json.load(open(fp, encoding="utf-8"))
        prev = ""
        for s in d["shots"]:
            first = (s.get("anchors") or [""])[0]
            s["handoff"] = ("接 %s（同一场景、同一束光，陈设位置延续）；本镜起点：%s。" % (prev, first)
                            if prev else ("开场：%s。" % first))
            prev = s["name"]
        json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # 旧图挪走，再补帧
    bak = os.path.join(FRAME_DIR, "_旧_20261203_2")
    os.makedirs(bak, exist_ok=True)
    moved = 0
    for ep in EPS:
        spec = json.load(open(os.path.join(ROOT, "镜头", "首帧表_%s.json" % ep), encoding="utf-8"))
        for s in spec["shots"]:
            src = os.path.join(FRAME_DIR, "首帧_%s.png" % s["name"])
            if os.path.exists(src):
                shutil.move(src, os.path.join(bak, "首帧_%s.png" % s["name"]))
                moved += 1
    print("旧图挪走 %d 张 -> %s" % (moved, bak))

    import worker as W
    for ep in EPS:
        names = [s["name"] for s in json.load(open(os.path.join(ROOT, "镜头", "首帧表_%s.json" % ep),
                                                   encoding="utf-8"))["shots"]]
        print("\n=== %s %d 镜 %s" % (ep, len(names), time.strftime("%H:%M:%S")), flush=True)
        t0 = time.time()
        n = W.fill_frames(P, ep, only=names)
        print("=== %s 完成 %d/%d %.1f min" % (ep, n, len(names), (time.time() - t0) / 60), flush=True)


if __name__ == "__main__":
    main()