# -*- coding: utf-8 -*-
"""导演层：给分镜表补运镜，不改剧情、不改首帧。
用法：
  python director.py project1 camera E01 E02
  python director.py project1 camera ALL
规则：按景别与镜序选不同运镜，避开上一镜；把"机位固定"替换成可执行的运镜句。
每集首次修改自动备份 首帧表_E##.json.bak_camera_时间戳。
"""
import glob
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = ("特写", "近景", "全景", "远景", "中景", "过肩")

MOVES = {
    "特写": [("极缓推近", "The camera pushes in very slowly with minimal amplitude."),
             ("轻微手持漂移", "Handheld micro-drift, almost imperceptible."),
             ("缓慢上摇", "The camera tilts up slowly with minimal amplitude.")],
    "近景": [("缓慢横移半掌", "The camera trucks sideways slowly by half a palm."),
             ("极缓推近", "The camera pushes in very slowly with minimal amplitude."),
             ("轻微环绕", "The camera arcs slowly through about five degrees.")],
    "中景": [("沿轴线缓慢环绕", "The camera arcs slowly around the axis through about eight degrees."),
             ("缓慢横移", "The camera trucks sideways slowly with small amplitude."),
             ("缓慢后拉", "The camera pulls back slowly with small amplitude.")],
    "全景": [("缓慢升起", "The camera pedestals up slowly with small amplitude."),
             ("缓慢后拉", "The camera pulls back slowly, revealing the space."),
             ("缓慢横移", "The camera trucks sideways slowly with small amplitude.")],
    "过肩": [("轻推过肩", "The camera pushes in slowly over the shoulder."),
             ("横移半掌", "The camera trucks sideways slowly by half a palm.")],
    "?": [("极缓推近", "The camera pushes in very slowly with minimal amplitude."),
          ("缓慢横移", "The camera trucks sideways slowly with small amplitude.")],
}


def proj(p):
    return os.path.join(HERE, "projects", p)


def size_of(s):
    f = s.get("frame") or ""
    for k in SIZES:
        if k in f:
            return k
    return "?"


def fix_ep(p, ep):
    fp = os.path.join(proj(p), "镜头", "首帧表_%s.json" % ep)
    if not os.path.exists(fp):
        return 0
    d = json.load(open(fp, encoding="utf-8"))
    prev = ""
    n = 0
    for i, s in enumerate(d.get("shots") or []):
        size = size_of(s)
        opts = MOVES.get(size) or MOVES["?"]
        cand = [o for o in opts if o[0] != prev] or opts
        mv, en = cand[i % len(cand)]
        prev = mv
        zh = s.get("motion") or ""
        if not re.search(r"机位(固定|不动|保持)|固定机位|镜头不动", zh) and \
                not ("镜头" in zh and any(w in zh for w in ("推", "拉", "摇", "移", "跟", "升", "降", "环绕", "手持"))):
            continue
        zh = re.sub(r"(机位(固定|不动|保持)|固定机位|镜头不动)[，。]?", "", zh).strip()
        if not zh.endswith("。"):
            zh += "。"
        zh += "镜头%s，幅度约画幅百分之五。" % mv
        s["motion"] = zh
        en0 = (s.get("motion_en") or "").strip()
        en0 = re.sub(r"(The camera )?holds? a static shot\.?", "", en0, flags=re.I).strip()
        s["motion_en"] = (en0 + " " + en).strip() if en0 else en
        n += 1
    if n:
        bak = fp + ".bak_camera_" + time.strftime("%Y%m%d_%H%M%S")
        shutil.copy2(fp, bak)
        json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return n


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else "project1"
    cmd = sys.argv[2] if len(sys.argv) > 2 else "camera"
    eps = sys.argv[3:]
    if not eps or eps == ["ALL"]:
        eps = sorted({re.search(r"(E\d+)\.json$", f).group(1)
                      for f in glob.glob(os.path.join(proj(p), "镜头", "首帧表_E*.json"))
                      if re.search(r"(E\d+)\.json$", f)})
    total = 0
    for ep in eps:
        n = fix_ep(p, ep)
        total += n
        print("%s 补运镜 %d 镜" % (ep, n))
    print("合计 %d 镜" % total)


if __name__ == "__main__":
    main()
