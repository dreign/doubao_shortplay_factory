# -*- coding: utf-8 -*-
"""全剧造型质检的前半段：把每条预览抽一帧，按“可能含苏念念 + 出片早于世界锁定改动”筛出可疑镜，
再拼成联系表供人工/视觉复核。只读，不动任何产出。
用法：python qc_look.py [--all]
"""
import json, os, re, subprocess, sys, glob, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "projects", "project1")
FF = r"C:\Users\Administrator\AppData\Local\Doubao\User Data\sandbox_runtime\bases\fa694f517e5995233c80a9a8db5212c2\python\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe"
OUT = os.path.join(ROOT, "产出", "质检", "造型")
SHEETS = os.path.join(OUT, "联系表")
LOCK = os.path.join(ROOT, "项目设定", "世界锁定.json")

def load(fp):
    with open(fp, encoding="utf-8") as f:
        return json.load(f)

def eps():
    return sorted({re.match(r"首帧表_(E\d+)", os.path.basename(f)).group(1)
                   for f in glob.glob(os.path.join(ROOT, "镜头", "首帧表_E*.json"))
                   if re.match(r"首帧表_(E\d+)", os.path.basename(f)) and "bak" not in f})

def main():
    lock_mtime = os.path.getmtime(LOCK)
    names = list((load(os.path.join(HERE, "声音设定.json")).get("characters") or {}).keys())
    names = [n for n in names if not n.startswith("_")]
    rows = []
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(SHEETS, exist_ok=True)
    for ep in eps():
        table = load(os.path.join(ROOT, "镜头", f"首帧表_{ep}.json"))
        for s in table.get("shots", []):
            pv = os.path.join(ROOT, "产出", "预览", ep, s["name"] + ".mp4")
            if not os.path.exists(pv):
                continue
            txt = " ".join([s.get("frame") or "", s.get("motion") or "", s.get("line") or ""])
            who = [n for n in names if n in txt or n in (s.get("refs") or [])]
            mt = os.path.getmtime(pv)
            rows.append({"ep": ep, "shot": s["name"], "who": who,
                         "sec": s.get("len", 124), "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(mt)),
                         "old": mt < lock_mtime, "pv": pv})
    # 只抽可疑：含苏念念且出片早于锁定改动
    suspects = [r for r in rows if "苏念念" in r["who"] and r["old"]]
    others = [r for r in rows if r not in suspects]
    print("总出片 %d 镜；疑似旧造型 %d 镜（含苏念念且早于锁定改动）" % (len(rows), len(suspects)))
    for r in suspects:
        jpg = os.path.join(OUT, r["shot"] + ".jpg")
        if not os.path.exists(jpg):
            subprocess.run([FF, "-y", "-ss", "1", "-i", r["pv"], "-frames:v", "1",
                            "-vf", "scale=300:-1", jpg], capture_output=True)
        r["jpg"] = jpg
    # 联系表：4×4，每格标镜名
    per, cols = 16, 4
    for i in range(0, len(suspects), per):
        chunk = suspects[i:i + per]
        args = [FF, "-y"]
        for r in chunk:
            args += ["-i", r["jpg"]]
        filt = []
        for k in range(len(chunk)):
            filt.append("[%d:v]scale=300:534,drawtext=text='%s':x=6:y=6:fontsize=20:fontcolor=yellow"
                        ":box=1:boxcolor=black@0.6[o%d]" % (k, chunk[k]["shot"], k))
        while len(chunk) < per:
            filt.append("color=c=black:s=300x534[o%d]" % len(chunk))
            chunk = chunk + [None]
        layout = "|".join("%d_%d" % ((k % cols) * 300, (k // cols) * 534) for k in range(per))
        filt.append("".join("[o%d]" % k for k in range(per)) +
                    "xstack=inputs=%d:layout=%s[out]" % (per, layout))
        args += ["-filter_complex", ";".join(filt), "-map", "[out]",
                 "-frames:v", "1", os.path.join(SHEETS, "sheet_%02d.jpg" % (i // per + 1))]
        subprocess.run(args, capture_output=True)
    outj = os.path.join(ROOT, "状态", "造型质检.json")
    json.dump({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "lock_mtime": lock_mtime,
               "suspects": [{k: v for k, v in r.items() if k != "pv"} for r in suspects],
               "total": len(rows)}, open(outj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("联系表 ->", SHEETS)
    print("清单 ->", outj)

if __name__ == "__main__":
    main()
