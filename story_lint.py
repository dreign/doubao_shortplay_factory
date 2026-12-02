# -*- coding: utf-8 -*-
"""叙事与镜头体检：在渲之前把"僵硬、台词赶、节奏平"量出来。
用法：
  python story_lint.py project1            # 全剧
  python story_lint.py project1 E01 E02    # 指定集
输出：
  projects/<p>/状态/叙事体检_全剧.md / .json
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = ("特写", "近景", "全景", "远景", "中景", "过肩")
CPS = 4.2          # 自然中文口播语速，字/秒
MOVE_WORDS = ("推", "拉", "摇", "移", "跟", "升", "降", "环绕", "手持", "甩", "变焦")


def proj(p):
    return os.path.join(HERE, "projects", p)


def clean(t):
    t = re.sub(r"^[^：:]{2,6}[：:]", "", t or "")
    return re.sub(r"[\s，。！？、；：“”‘’…—]", "", t)


def secs(txt):
    return round(len(clean(txt)) / CPS, 2)


def size_of(s):
    f = s.get("frame") or ""
    for k in SIZES:
        if k in f:
            return k
    return "?"


def moving(s):
    m = (s.get("motion") or "") + " " + (s.get("motion_en") or "")
    if any(w in m for w in MOVE_WORDS):
        return True
    return False


def analyze(p, ep):
    fp = os.path.join(proj(p), "镜头", "首帧表_%s.json" % ep)
    if not os.path.exists(fp):
        return None
    return analyze_file(fp, ep)


def analyze_file(fp, ep):
    d = json.load(open(fp, encoding="utf-8"))
    ss = d.get("shots") or []
    n = len(ss)
    lens = [s.get("len", 124) / 24.0 for s in ss]
    total = sum(lens)
    static = sum(1 for s in ss if "机位固定" in (s.get("motion") or "") or not moving(s))
    sizes = [size_of(s) for s in ss]
    same_run, run = 0, 1
    for i in range(1, len(sizes)):
        if sizes[i] == sizes[i - 1] and sizes[i] != "?":
            run += 1
        else:
            run = 1
        same_run = max(same_run, run)
    lines = [s for s in ss if s.get("line")]
    over = []
    for s in lines:
        need = secs(s["line"])
        got = s.get("len", 124) / 24.0
        if need > got + 0.2:
            over.append({"shot": s["name"], "need": need, "got": round(got, 2),
                         "chars": len(clean(s["line"]))})
    chars = [len(clean(s["line"])) for s in lines]
    last = ss[-1] if ss else {}
    end_hook = bool((last.get("line") or "").strip() or (last.get("vo") or "").strip())
    # 同景别连用、镜头长度重复
    dup_len = 0
    for i in range(1, len(lens)):
        if abs(lens[i] - lens[i - 1]) < 0.05:
            dup_len += 1
    issues = []
    if static >= max(3, n * 0.5):
        issues.append("静止机位 %d/%d：画面靠人物动，镜头不参与叙事" % (static, n))
    if dup_len >= max(3, n * 0.4):
        issues.append("相邻同长 %d 处：剪辑节奏像节拍器" % dup_len)
    if same_run >= 3:
        issues.append("同景别连用 %d 镜：没有插入/反打调节呼吸" % same_run)
    if over:
        worst = max(over, key=lambda x: x["need"] - x["got"])
        issues.append("台词超镜长 %d 处，最紧 %s：需 %.1fs / 只有 %.1fs"
                      % (len(over), worst["shot"], worst["need"], worst["got"]))
    if lines and sum(chars) / len(chars) > 18:
        issues.append("平均台词 %d 字：偏书面、缺少短句与打断" % int(sum(chars) / len(chars)))
    if not end_hook:
        issues.append("结尾镜无台词/心声：收在氛围上，没有留钩子")
    score = max(0, 100 - 12 * len(issues))
    return {
        "ep": ep, "shots": n, "seconds": round(total, 1), "mean": round(total / n, 1) if n else 0,
        "min": round(min(lens), 1) if lens else 0, "max": round(max(lens), 1) if lens else 0,
        "static": static, "same_size_run": same_run, "dup_len": dup_len,
        "lines": len(lines), "avg_chars": int(sum(chars) / len(chars)) if chars else 0,
        "over": over, "end_hook": end_hook, "score": score, "issues": issues,
    }


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else "project1"
    eps = [x for x in sys.argv[2:] if re.match(r"E\d+", x)] or \
          sorted({re.search(r"(E\d+)\.json$", f).group(1)
                  for f in glob.glob(os.path.join(proj(p), "镜头", "首帧表_E*.json"))
                  if re.search(r"(E\d+)\.json$", f)})
    rows = [r for r in (analyze(p, ep) for ep in eps) if r]
    out = os.path.join(proj(p), "状态")
    os.makedirs(out, exist_ok=True)
    json.dump(rows, open(os.path.join(out, "叙事体检_全剧.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    md = ["# 叙事与镜头体检（%s）" % p, "",
          "| 集 | 镜数 | 时长 | 均值 | 静止机位 | 同长相邻 | 平均台词 | 评分 |",
          "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append("| %s | %d | %.0fs | %.1fs | %d/%d | %d | %d字 | %d |" % (
            r["ep"], r["shots"], r["seconds"], r["mean"], r["static"], r["shots"],
            r["dup_len"], r["avg_chars"], r["score"]))
    md += ["", "## 具体问题", ""]
    for r in rows:
        if not r["issues"]:
            continue
        md.append("**%s**（%d 分）" % (r["ep"], r["score"]))
        for x in r["issues"]:
            md.append("- " + x)
        md.append("")
    open(os.path.join(out, "叙事体检_全剧.md"), "w", encoding="utf-8").write("\n".join(md))
    for r in rows:
        print("%s 镜%d %.0fs 静止%d/%d 同长%d 均字%d 分%d | %s" % (
            r["ep"], r["shots"], r["seconds"], r["static"], r["shots"], r["dup_len"],
            r["avg_chars"], r["score"], "；".join(r["issues"])[:90]))
    print("->", os.path.join(out, "叙事体检_全剧.md"))


if __name__ == "__main__":
    main()
