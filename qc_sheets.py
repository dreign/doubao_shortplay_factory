# -*- coding: utf-8 -*-
"""把全剧 256 镜预览各抽一帧，拼 4×4 联系表（每格带镜名），只读产出。"""
import json, os, re, subprocess, glob
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "projects", "project1")
FF = r"C:\Users\Administrator\AppData\Local\Doubao\User Data\sandbox_runtime\bases\fa694f517e5995233c80a9a8db5212c2\python\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe"
OUT = os.path.join(ROOT, "产出", "质检", "造型")
SHEETS = os.path.join(OUT, "全剧")
def load(fp):
    with open(fp, encoding="utf-8") as f: return json.load(f)
def main():
    os.makedirs(OUT, exist_ok=True); os.makedirs(SHEETS, exist_ok=True)
    rows = []
    for f in sorted(glob.glob(os.path.join(ROOT, "镜头", "首帧表_E*.json"))):
        m = re.match(r"首帧表_(E\d+)\.json$", os.path.basename(f))
        if not m: continue
        ep = m.group(1)
        for s in load(f).get("shots", []):
            pv = os.path.join(ROOT, "产出", "预览", ep, s["name"] + ".mp4")
            if os.path.exists(pv): rows.append((s["name"], pv))
    print("出片", len(rows))
    imgs = []
    for name, pv in rows:
        jpg = os.path.join(OUT, name + ".jpg")
        if not os.path.exists(jpg):
            subprocess.run([FF, "-y", "-ss", "1", "-i", pv, "-frames:v", "1", "-vf", "scale=300:-1", jpg], capture_output=True)
        if os.path.exists(jpg): imgs.append((name, jpg))
    per, cols = 16, 4
    for i in range(0, len(imgs), per):
        chunk = imgs[i:i + per]
        args = [FF, "-y"] + sum([["-i", c[1]] for c in chunk], [])
        filt = []
        n = len(chunk)
        for k, (name, _) in enumerate(chunk):
            filt.append("[%d:v]scale=300:534,drawtext=text='%s':x=6:y=6:fontsize=19:fontcolor=yellow:box=1:boxcolor=black@0.6[o%d]" % (k, name, k))
        for k in range(n, per):
            filt.append("color=c=black:s=300x534[o%d]" % k)
        layout = "|".join("%d_%d" % ((k % cols) * 300, (k // cols) * 534) for k in range(per))
        filt.append("".join("[o%d]" % k for k in range(per)) + "xstack=inputs=%d:layout=%s[out]" % (per, layout))
        args += ["-filter_complex", ";".join(filt), "-map", "[out]", "-frames:v", "1",
                 os.path.join(SHEETS, "all_%02d.jpg" % (i // per + 1))]
        subprocess.run(args, capture_output=True)
    print("表", len(glob.glob(os.path.join(SHEETS, "all_*.jpg"))))
if __name__ == "__main__": main()
