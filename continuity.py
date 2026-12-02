# -*- coding: utf-8 -*-
"""连续性状态（P1-lite）：把首帧表里的接戏字段落成每集一份 JSON。
不猜剧情，只整理表里已经写死的：地点 / 在场人物 / 造型 / 空间锚 / 本镜入场状态。
出提示词时由 worker 直接读表字段，这份 JSON 用于审片、对稿和下一步自动补状态。
CLI:
  python continuity.py project1 E01
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def proj_dir(p):
    return os.path.join(HERE, "projects", p)


def load_table(p, ep):
    fp = os.path.join(proj_dir(p), "镜头", "首帧表_%s.json" % ep)
    if not os.path.exists(fp):
        return None, fp
    return json.load(open(fp, encoding="utf-8")), fp


def build(p, ep):
    tab, fp = load_table(p, ep)
    if not tab:
        raise SystemExit("没有首帧表：%s" % fp)
    shots = []
    for i, s in enumerate(tab.get("shots") or []):
        people = [r for r in (s.get("refs") or []) if isinstance(r, str) and "（人物）" not in r]
        # refs 里人物名不带“（人物）”，靠资产索引判定
        try:
            import assets as A
            idx = A.load_index(p).get("人物") or {}
            people = [r for r in (s.get("refs") or []) if r in idx]
        except Exception:
            people = []
        shots.append({
            "name": s.get("name"),
            "sec": s.get("sec"),
            "loc": s.get("loc"),
            "characters": people,
            "looks": s.get("looks") or {},
            "handoff": s.get("handoff") or "",
            "anchors": s.get("anchors") or [],
            "state_en": s.get("continuity_en") or "",
            "hook": s.get("hook") or "",
        })
    out = {"ep": ep, "version": tab.get("version") or "", "shots": shots}
    dst = os.path.join(proj_dir(p), "状态", "连续性_%s.json" % ep)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return dst, out


if __name__ == "__main__":
    p = sys.argv[1] if len(sys.argv) > 1 else "project1"
    ep = sys.argv[2] if len(sys.argv) > 2 else "E01"
    dst, out = build(p, ep)
    print("写出", dst, "镜数", len(out["shots"]))
