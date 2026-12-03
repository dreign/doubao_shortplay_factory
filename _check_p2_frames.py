# -*- coding: utf-8 -*-
"""校验 project2 分镜图（首帧）：齐不齐 / 坏没坏 / 尺寸对不对 / 有没有重复或空图。
只读图片，不改任何素材。产出 状态/校验_分镜图.json 与 .md。
"""
import json, os, sys, hashlib
import numpy as np
from PIL import Image, ImageOps

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "projects", "project2")
SHOTDIR = os.path.join(ROOT, "镜头")
FRAMEDIR = os.path.join(ROOT, "镜头", "首帧")
OUTDIR = os.path.join(ROOT, "状态")
os.makedirs(OUTDIR, exist_ok=True)


def dhash(path, size=8):
    im = Image.open(path).convert("L").resize((size + 1, size), Image.LANCZOS)
    a = np.asarray(im, dtype=np.int16)
    return "".join("1" if a[y, x] < a[y, x + 1] else "0" for y in range(size) for x in range(size))


def ham(a, b):
    return sum(1 for x, y in zip(a, b) if x != y)


def stat(path):
    im = Image.open(path)
    im.load()
    w, h = im.size
    g = np.asarray(im.convert("L").resize((160, int(160 * h / max(1, w)) or 1), Image.BILINEAR), dtype=np.float32)
    std = float(g.std())
    dark = float((g < 12).mean())
    bright = float((g > 243).mean())
    return {"w": w, "h": h, "std": round(std, 1), "dark": round(dark, 3), "bright": round(bright, 3),
            "ratio": round(w / h, 4) if h else 0}


def main():
    eps = []
    for i in range(1, 40):
        f = os.path.join(SHOTDIR, "首帧表_E%02d.json" % i)
        if os.path.exists(f):
            eps.append((i, f))
    report = {"created": None, "eps": [], "summary": {}}
    all_shots = 0
    all_ok = 0
    problems = []
    sizes = {}

    for i, f in eps:
        tb = json.load(open(f, encoding="utf-8"))
        ep = tb.get("ep") or ("EP%03d" % i)
        shots = tb.get("shots") or []
        rows = []
        hashes = {}
        for s in shots:
            name = s.get("name") or ""
            p = os.path.join(FRAMEDIR, "首帧_%s.png" % name)
            row = {"shot": name, "file": os.path.basename(p), "exists": os.path.exists(p)}
            if not row["exists"]:
                row["issue"] = "缺图"
            else:
                try:
                    st = stat(p)
                    row.update(st)
                    sizes[(st["w"], st["h"])] = sizes.get((st["w"], st["h"]), 0) + 1
                    hh = dhash(p)
                    row["_h"] = hh
                    row["_md5"] = hashlib.md5(open(p, "rb").read()).hexdigest()
                    issues = []
                    if abs(st["ratio"] - 9 / 16) > 0.02:
                        issues.append("非9:16(%.3f)" % st["ratio"])
                    if st["std"] < 6:
                        issues.append("近乎纯色")
                    if st["dark"] > 0.97:
                        issues.append("近乎全黑")
                    if st["bright"] > 0.97:
                        issues.append("近乎全白")
                    row["issue"] = "；".join(issues)
                except Exception as e:
                    row["issue"] = "打不开(%s)" % type(e).__name__
            rows.append(row)

        # 同集重复：md5 完全相同 = 同一张图；dHash 距离 <=4 = 几乎同一张；<=8 = 构图高度相似
        dup = []
        hs = [(r["shot"], r.get("_h"), r.get("_md5")) for r in rows if r.get("_h")]
        for a in range(len(hs)):
            for b in range(a + 1, len(hs)):
                same = hs[a][2] and hs[a][2] == hs[b][2]
                d = ham(hs[a][1], hs[b][1])
                if same or d <= 8:
                    dup.append({"a": hs[a][0], "b": hs[b][0], "distance": d,
                                "level": "identical" if same else ("near" if d <= 4 else "similar")})
        for r in rows:
            r.pop("_h", None)
            r.pop("_md5", None)

        bad = [r for r in rows if not r["exists"] or r.get("issue")]
        for r in bad:
            problems.append({"ep": ep, "shot": r["shot"], "issue": r.get("issue") or "缺图"})
        all_shots += len(rows)
        all_ok += len(rows) - len(bad)
        report["eps"].append({
            "ep": ep, "table": os.path.basename(f), "shots": len(rows),
            "ok": len(rows) - len(bad), "bad": len(bad),
            "missing": [r["shot"] for r in rows if not r["exists"]],
            "issues": [{"shot": r["shot"], "issue": r["issue"]} for r in rows if r.get("issue")],
            "dups": dup,
            "seconds": round(sum((s.get("len") or 124) for s in shots) / 24.0, 1),
        })

    orphan = []
    known = set()
    for e in report["eps"]:
        known.add("EP%03d" % int(e["ep"][1:])) if e["ep"].startswith("E") else known.add(e["ep"])
    for fn in os.listdir(FRAMEDIR):
        if not fn.endswith(".png") or not fn.startswith("首帧_EP"):
            continue
        ep = fn[len("首帧_"):].split("_")[0]
        if ep not in known:
            orphan.append(fn)

    report["summary"] = {
        "episodes": len(report["eps"]),
        "shots": all_shots,
        "ok": all_ok,
        "problem_shots": len(problems),
        "problems": problems,
        "sizes": [{"w": k[0], "h": k[1], "count": v} for k, v in sorted(sizes.items(), key=lambda x: -x[1])],
        "orphan_files": orphan,
        "eps_with_issues": [e["ep"] for e in report["eps"] if e["bad"]],
        "eps_with_dups": [{"ep": e["ep"], "count": len(e["dups"])} for e in report["eps"] if e["dups"]],
    }
    json.dump(report, open(os.path.join(OUTDIR, "校验_分镜图.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
