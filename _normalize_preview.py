# -*- coding: utf-8 -*-
"""核对版整集：只重编音频做 loudnorm，视频流原样 copy（画质零损失）。"""
import glob
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "recipes.json"), encoding="utf-8"))
FF = CFG["ffmpeg"]
OUT = os.path.join(HERE, "projects", "project1", "产出", "核对_预览18集")
I, TP, LRA = -16.0, -1.5, 11.0


def measure(path):
    r = subprocess.run([FF, "-hide_banner", "-nostats", "-i", path,
                        "-af", "loudnorm=I=%g:TP=%g:LRA=%g:print_format=json" % (I, TP, LRA),
                        "-f", "null", "-"],
                       capture_output=True, encoding="utf-8", errors="ignore")
    t = (r.stderr or "") + (r.stdout or "")
    m = re.search(r"\{[\s\S]*?\}", t)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
        return {k: d[k] for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}
    except Exception:
        return None


def main():
    files = sorted(glob.glob(os.path.join(OUT, "E*_预览_核对.mp4")))
    print("待处理 %d 集" % len(files))
    for f in files:
        m = measure(f)
        if not m:
            print(os.path.basename(f), "测量失败，跳过")
            continue
        tmp = f + ".norm.mp4"
        af = ("loudnorm=I=%g:TP=%g:LRA=%g:measured_I=%s:measured_TP=%s:measured_LRA=%s:"
              "measured_thresh=%s:offset=%s:linear=true:print_format=summary"
              % (I, TP, LRA, m["input_i"], m["input_tp"], m["input_lra"],
                 m["input_thresh"], m["target_offset"]))
        r = subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", f,
                            "-map", "0:v", "-map", "0:a", "-c:v", "copy",
                            "-af", af, "-c:a", "aac", "-b:a", "128k", "-ar", "32000",
                            "-movflags", "+faststart", tmp],
                           capture_output=True, encoding="utf-8", errors="ignore")
        if r.returncode != 0 or not os.path.exists(tmp):
            print(os.path.basename(f), "处理失败", (r.stderr or "")[-120:])
            continue
        os.replace(tmp, f)
        print("%s  %.1f -> -16 LUFS (视频未重编码)" % (os.path.basename(f), float(m["input_i"])))


if __name__ == "__main__":
    main()
