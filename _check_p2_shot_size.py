# -*- coding: utf-8 -*-
"""按镜头表标注的景别（close-up / close shot / medium shot / wide shot）核对首帧实际景别。
判据：Haar 人脸框高度占画面高度的比例 fhr。
  close-up    期望 fhr >= 0.26
  close shot  期望 0.14 ~ 0.60
  medium shot 期望 0.07 ~ 0.30
  wide shot   期望 <= 0.14
道具/空镜（无脸）不计。产出 状态/校验_景别.json
"""
import json, os, re, sys
import numpy as np
import cv2

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "projects", "project2")
SHOTDIR = os.path.join(ROOT, "镜头")
FRAMEDIR = os.path.join(ROOT, "镜头", "首帧")
OUT = os.path.join(ROOT, "状态", "校验_景别.json")
CAS = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))

RANGE = {"close-up": (0.26, 1.0), "close shot": (0.14, 0.60),
         "medium shot": (0.07, 0.30), "wide shot": (0.0, 0.14)}


def label_of(text):
    t = (text or "").lower()
    for k in ("extreme close-up", "close-up", "close shot", "medium shot", "wide shot"):
        if k in t[:90]:
            return "close-up" if k == "extreme close-up" else k
    return None


def face_ratio(path):
    buf = np.fromfile(path, dtype=np.uint8)   # 中文路径必须这么读
    im = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if im is None:
        return None, 0
    h, w = im.shape[:2]
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    g = cv2.equalizeHist(g)
    faces = CAS.detectMultiScale(g, scaleFactor=1.08, minNeighbors=5, minSize=(int(h * 0.03), int(h * 0.03)))
    if len(faces) == 0:
        return 0.0, 0
    big = max(faces, key=lambda f: f[3])
    return round(big[3] / h, 3), len(faces)


def main():
    out = {"eps": [], "summary": {}}
    bad_total, chk_total, unreach_total = 0, 0, 0
    worst = []
    for i in range(1, 40):
        tp = os.path.join(SHOTDIR, "首帧表_E%02d.json" % i)
        if not os.path.exists(tp):
            continue
        tb = json.load(open(tp, encoding="utf-8"))
        ep = tb.get("ep") or ("EP%03d" % i)
        rows, bad = [], 0
        for s in tb.get("shots") or []:
            fp = os.path.join(FRAMEDIR, "首帧_%s.png" % s.get("name"))
            if not os.path.exists(fp):
                continue
            lab = label_of(s.get("frame") or "")
            fr, nf = face_ratio(fp)
            if lab is None or fr is None:
                continue
            if nf == 0:
                rows.append({"shot": s["name"], "label": lab, "fhr": 0.0, "state": "无脸"})
                continue
            lo, hi = RANGE[lab]
            ok = lo <= fr <= hi
            chk_total += 1
            if not ok:
                bad += 1
                bad_total += 1
            rows.append({"shot": s["name"], "label": lab, "fhr": fr, "state": "ok" if ok else "不符",
                         "hint": "" if ok else ("该近却远" if fr < lo else "该远却近")})
        noface = [r for r in rows if r["state"] == "无脸"]
        unreach_total += len(noface)
        checked = [r for r in rows if r["state"] in ("ok", "不符")]
        rate = round(1 - bad / len(checked), 3) if checked else None
        out["eps"].append({"ep": ep, "shots": len(tb.get("shots") or []),
                           "checked": len(checked), "noface": len(noface), "bad": bad, "match": rate,
                           "bad_shots": [r["shot"] for r in checked if r["state"] == "不符"]})
        worst.append((ep, bad, len(checked), rate))
    out["summary"] = {"checked": chk_total, "bad": bad_total,
                      "overall_match": round(1 - bad_total / chk_total, 3) if chk_total else None,
                      "noface_skipped": unreach_total}
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("总检 %d 镜，不符 %d，符合率 %.1f%%，少数（无脸跳过）%d" %
          (chk_total, bad_total, 100 * (1 - bad_total / chk_total), unreach_total))
    worst.sort(key=lambda x: -(x[1] / max(1, x[2])))
    for ep, bad, n, rate in worst[:12]:
        print("  %s  不符 %2d/%2d  符合率 %s" % (ep, bad, n, "%.0f%%" % (100 * rate) if rate is not None else "-"))


if __name__ == "__main__":
    main()
