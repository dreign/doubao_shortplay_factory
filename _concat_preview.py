# -*- coding: utf-8 -*-
"""把 18 集预览片按首帧表顺序拼成整集，供人工核对。

输出：产出/核对_预览18集/E01_预览_核对.mp4 ...
优先 stream copy（无损、快）；参数不一致时自动退回重编码。
"""
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
P = "project1"
CFG = json.load(open(os.path.join(HERE, "recipes.json"), encoding="utf-8"))
FFMPEG = CFG["ffmpeg"]
PDIR = os.path.join(HERE, "projects", P)
OUT = os.path.join(PDIR, "产出", "核对_预览18集")


def probe(path):
    r = subprocess.run([FFMPEG, "-hide_banner", "-i", path],
                       capture_output=True, encoding="utf-8", errors="ignore")
    t = r.stderr or ""
    m = re.search(r"Video:.*?, (\d{2,5})x(\d{2,5})", t)
    wh = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    d = re.search(r"Duration: (\d{2}):(\d{2}):(\d{2})\.(\d{2})", t)
    sec = (int(d.group(1)) * 3600 + int(d.group(2)) * 60 + int(d.group(3))
           + float("0." + d.group(4))) if d else 0.0
    return wh, round(sec, 2), "Audio:" in t


def lufs(path):
    r = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", path,
                        "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, encoding="utf-8", errors="ignore")
    t = (r.stderr or "") + (r.stdout or "")
    m = re.findall(r"I:\s+(-?\d+\.\d+) LUFS", t)
    return float(m[-1]) if m else 0.0


def main():
    os.makedirs(OUT, exist_ok=True)
    report = []
    for ep in ["E%02d" % i for i in range(1, 19)]:
        spec = os.path.join(PDIR, "镜头", "首帧表_%s.json" % ep)
        shots = [s["name"] for s in json.load(open(spec, encoding="utf-8"))["shots"]]
        vdir = os.path.join(PDIR, "产出", "预览", ep)
        files, miss = [], []
        for n in shots:
            f = os.path.join(vdir, n + ".mp4")
            (files.append(f) if os.path.exists(f) else miss.append(n))
        if not files:
            report.append({"ep": ep, "error": "无片"})
            continue
        lst = os.path.join(OUT, "_%s.txt" % ep)
        with open(lst, "w", encoding="utf-8") as fh:
            for f in files:
                fh.write("file '" + f.replace("\\", "/") + "'\n")
        out = os.path.join(OUT, "%s_预览_核对.mp4" % ep)
        tmp = os.path.join(OUT, "_%s.cat.mp4" % ep)
        r = subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
                            "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", tmp],
                           capture_output=True, encoding="utf-8", errors="ignore")
        mode = "copy"
        if r.returncode != 0 or not os.path.exists(tmp):
            # 参数不一致 → 统一到首镜尺寸重编码
            w, h, _ = probe(files[0])
            args = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "concat", "-safe", "0", "-i", lst,
                    "-vf", "scale=%d:%d:force_original_aspect_ratio=decrease,"
                           "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:black" % (w, h, w, h),
                    "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "32000", tmp]
            r2 = subprocess.run(args, capture_output=True, encoding="utf-8", errors="ignore")
            mode = "re-encode" if r2.returncode == 0 else "failed"
        if mode != "failed" and os.path.exists(tmp):
            os.replace(tmp, out)
        if os.path.exists(lst):
            os.remove(lst)
        if mode == "failed":
            report.append({"ep": ep, "error": "拼接失败", "miss": miss})
            continue
        wh, sec, has_a = probe(out)
        report.append({"ep": ep, "out": out, "shots": len(shots), "used": len(files),
                       "miss": miss, "wh": "%dx%d" % wh, "sec": sec,
                       "mode": mode, "lufs": lufs(out) if has_a else None,
                       "mb": round(os.path.getsize(out) / 1048576.0, 1)})
        print("%s %d/%d 镜 %.1fs %s %s %.1fMB LUFS=%s %s" % (
            ep, len(files), len(shots), sec, "%dx%d" % wh, mode,
            os.path.getsize(out) / 1048576.0,
            ("%.1f" % report[-1]["lufs"]) if report[-1]["lufs"] is not None else "-",
            ("缺 " + ",".join(miss)) if miss else ""))
    with open(os.path.join(HERE, "_concat_preview.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    total = sum(r.get("sec") or 0 for r in report)
    print("\n18 集合计 %.1f s = %.1f min" % (total, total / 60))


if __name__ == "__main__":
    main()
