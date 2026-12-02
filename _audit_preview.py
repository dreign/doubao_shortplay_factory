# -*- coding: utf-8 -*-
"""核对用：扫描 产出/预览 每集的片源，报告缺镜、尺寸、音轨、时长。"""
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
P = "project1"
FF = os.path.join(HERE, "recipes.json")
CFG = json.load(open(FF, encoding="utf-8"))
FFMPEG = CFG["ffmpeg"]


def probe(path):
    r = subprocess.run([FFMPEG, "-hide_banner", "-i", path],
                       capture_output=True, encoding="utf-8", errors="ignore")
    t = r.stderr or ""
    m = re.search(r"Video:.*?, (\d{2,5})x(\d{2,5})", t)
    wh = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    d = re.search(r"Duration: (\d{2}):(\d{2}):(\d{2})\.(\d{2})", t)
    sec = (int(d.group(1)) * 3600 + int(d.group(2)) * 60 + int(d.group(3))
           + float("0." + d.group(4))) if d else 0.0
    has_a = "Audio:" in t
    return wh, round(sec, 2), has_a


def main():
    pdir = os.path.join(HERE, "projects", P)
    rows = []
    for ep in ["E%02d" % i for i in range(1, 19)]:
        spec = os.path.join(pdir, "镜头", "首帧表_%s.json" % ep)
        if not os.path.exists(spec):
            rows.append({"ep": ep, "error": "没有首帧表"})
            continue
        shots = [s["name"] for s in json.load(open(spec, encoding="utf-8"))["shots"]]
        vdir = os.path.join(pdir, "产出", "预览", ep)
        have, miss, sizes, noa = {}, [], {}, []
        total = 0.0
        for n in shots:
            f = os.path.join(vdir, n + ".mp4")
            if not os.path.exists(f):
                miss.append(n)
                continue
            wh, sec, has_a = probe(f)
            have[n] = f
            sizes.setdefault("%dx%d" % wh, []).append(n)
            if not has_a:
                noa.append(n)
            total += sec
        rows.append({"ep": ep, "shots": len(shots), "have": len(have),
                     "miss": miss, "sizes": {k: len(v) for k, v in sizes.items()},
                     "odd": {k: v for k, v in sizes.items() if len(v) < len(have)} if len(sizes) > 1 else {},
                     "no_audio": noa, "sec": round(total, 2),
                     "order": [n for n in shots if n in have]})
    with open(os.path.join(HERE, "_audit_preview.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)

    print("%-5s %-6s %-6s %-22s %-8s %s" % ("集", "镜数", "有片", "尺寸分布", "总时长", "缺/异常"))
    for r in rows:
        if r.get("error"):
            print("%-5s %s" % (r["ep"], r["error"]))
            continue
        flag = []
        if r["miss"]:
            flag.append("缺 " + ",".join(r["miss"]))
        if r["no_audio"]:
            flag.append("无音轨 " + ",".join(r["no_audio"]))
        if len(r["sizes"]) > 1:
            flag.append("混尺寸 " + json.dumps(r["sizes"], ensure_ascii=False))
        print("%-5s %-6d %-6d %-22s %-8.1fs %s" % (
            r["ep"], r["shots"], r["have"], json.dumps(r["sizes"], ensure_ascii=False),
            r["sec"], " | ".join(flag) or "ok"))


if __name__ == "__main__":
    main()
