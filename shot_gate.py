# -*- coding: utf-8 -*-
"""分镜门禁（P2-lite）：在提交 GPU 前检查镜头表的结构性硬伤。
检查项：镜长区间、相邻等长、台词超镜长、静止机位、空间锚、接戏交接、结尾钩子、
        单镜人物数、同景别连用、英文连续性字段。
输出 状态/分镜门禁_<EP>.md 与 .json；不过门返回码 1。
CLI:
  python shot_gate.py project1 E01
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = ("特写", "近景", "中景", "全景", "远景", "过肩")
STATIC = re.compile(r"机位(固定|不动|保持)|固定机位|镜头不动")


def proj_dir(p):
    return os.path.join(HERE, "projects", p)


def zh_len(t):
    return len(re.findall(r"[\u4e00-\u9fff]", t or ""))


def size_of(frame):
    for k in SIZES:
        if k in (frame or ""):
            return k
    return "未标"


def check(p, ep):
    fp = os.path.join(proj_dir(p), "镜头", "首帧表_%s.json" % ep)
    if not os.path.exists(fp):
        raise SystemExit("没有首帧表：%s" % fp)
    d = json.load(open(fp, encoding="utf-8"))
    shots = d.get("shots") or []
    issues = []

    if len(shots) < 8:
        issues.append("镜头数 %d，少于 8 镜，叙事密度不够" % len(shots))

    prev_len = None
    prev_size = None
    run = 1
    for i, s in enumerate(shots):
        name = s.get("name") or ("#%d" % (i + 1))
        ln = float(s.get("len") or 0) / 24.0
        if ln < 3.9 or ln > 6.0:
            issues.append("%s 镜长 %.1fs 超出 4–6s 区间" % (name, ln))
        if prev_len is not None and abs(ln - prev_len) < 0.02:
            issues.append("%s 与上一镜等长 %.2fs，切点会像节拍器" % (name, ln))
        prev_len = ln

        text = (s.get("line") or "") + (s.get("vo") or "")
        need = zh_len(text) / 5.0
        if need > max(ln - 0.15, 0.5):
            issues.append("%s 台词约需 %.1fs，镜长只有 %.1fs" % (name, need, ln))

        if STATIC.search(s.get("motion") or ""):
            issues.append("%s 仍是静止机位" % name)

        anchors = [a for a in (s.get("anchors") or []) if str(a).strip()]
        if len(anchors) < 2:
            issues.append("%s 空间锚不足 2 个" % name)
        if i > 0 and not (s.get("handoff") or "").strip():
            issues.append("%s 缺接戏交接（handoff）" % name)
        if not (s.get("continuity_en") or "").strip():
            issues.append("%s 缺英文连续性字段" % name)

        people = [r for r in (s.get("refs") or []) if isinstance(r, str)]
        try:
            import assets as A
            idx = A.load_index(p).get("人物") or {}
            people = [r for r in people if r in idx]
        except Exception:
            people = []
        if len(people) > 3:
            issues.append("%s 同镜 %d 人，H3 容易串脸" % (name, len(people)))

        sz = size_of(s.get("frame"))
        if sz == prev_size:
            run += 1
            if run >= 4:
                issues.append("%s 起连续 %d 镜同景别（%s）" % (name, run, sz))
        else:
            run = 1
        prev_size = sz

    last = shots[-1] if shots else {}
    if not (last.get("hook") or "").strip():
        issues.append("结尾镜没有钩子（hook）")

    score = max(0, 100 - 8 * len(issues))
    res = {"ep": ep, "shots": len(shots), "score": score, "issues": issues,
           "pass": not issues}
    out_md = os.path.join(proj_dir(p), "状态", "分镜门禁_%s.md" % ep)
    os.makedirs(os.path.dirname(out_md), exist_ok=True)
    lines = ["# 分镜门禁 · %s" % ep, "", "- 镜数：%d" % len(shots), "- 评分：%d" % score,
             "- 结论：%s" % ("通过" if not issues else "不通过，先改表再渲"), "", "## 问题"]
    lines += ["- " + x for x in issues] or ["- 无"]
    open(out_md, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    json.dump(res, open(os.path.join(proj_dir(p), "状态", "分镜门禁_%s.json" % ep), "w",
                        encoding="utf-8"), ensure_ascii=False, indent=1)
    return res, out_md


if __name__ == "__main__":
    p = sys.argv[1] if len(sys.argv) > 1 else "project1"
    ep = sys.argv[2] if len(sys.argv) > 2 else "E01"
    res, fp = check(p, ep)
    print("镜数 %d 评分 %d %s" % (res["shots"], res["score"], "PASS" if res["pass"] else "FAIL"))
    for x in res["issues"]:
        print("-", x)
    print("->", fp)
    sys.exit(0 if res["pass"] else 1)
