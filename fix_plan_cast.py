# -*- coding: utf-8 -*-
"""修 plan 与 refs 打架：单人档（P01/F01）却挂了 ≥2 张人物定妆图的镜。

判定按「frame 里真正出现几个角色」，不是「这一场有几个人」：
  - frame 命中 ≥2 个角色 → plan 提到双人/三人档，refs 只留画面里的人
  - frame 只命中 1 个角色 → 保留这一个，其余人物 refs 拿掉
  - frame 一个都没命中（全是"她/他/众人"）→ 保留 refs 第一人，其余拿掉

不写盘时只出对比表。
"""
import argparse
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

P = "project2"
ROOT = os.path.join(HERE, "projects", P)
BAK = os.path.join(ROOT, "镜头", "_旧_plan_20261203")
OUT_MD = os.path.join(ROOT, "状态", "plan修正_20261203.md")

ALIAS = {
    "陈知白": ["陈知白", "知白"],
    "沈照夜": ["沈照夜", "照夜"],
    "周德海": ["周德海", "周县令", "周大人"],
    "李大人（李崇）": ["李大人", "李崇"],
    "太后": ["太后"],
    "摄政王": ["摄政王", "王叔"],
    "赵文远": ["赵文远"],
    "陈母": ["陈母", "疯婆子"],
    "陈父": ["陈父"],
}
ORDER = list(ALIAS.keys())


def speakers_of(line):
    """从台词行（用两个空格分隔）里取说话人，用于 frame 没点名的情况。"""
    out = []
    for seg in re.split(r"\s{2,}", line or ""):
        m = re.match(r"\s*([^：:\s]{2,12})[：:]", seg)
        if not m:
            continue
        nm = re.sub(r"[（(].*?[）)]", "", m.group(1)).strip()
        for canon, al in ALIAS.items():
            if nm == canon or nm in al:
                if canon not in out:
                    out.append(canon)
                break
    return out


def cast_in_frame(frame):
    """按出现顺序返回 frame 里点名的人。"""
    hits = []
    for canon in ORDER:
        for a in ALIAS[canon]:
            if a in (frame or ""):
                hits.append((frame.find(a), canon))
                break
    return [c for _, c in sorted(hits)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    import assets as A
    idx = A.load_index(P)
    people = set((idx.get("人物") or {}).keys())
    scenes = set((idx.get("场景") or {}).keys())
    props = set((idx.get("道具") or {}).keys())

    rows = []
    for ep in ["E%02d" % i for i in range(1, 31)]:
        fp = os.path.join(ROOT, "镜头", "首帧表_%s.json" % ep)
        if not os.path.exists(fp):
            continue
        d = json.load(open(fp, encoding="utf-8"))
        changed = False
        for s in d["shots"]:
            plan = s.get("plan") or ""
            prs = [x.strip() for x in plan.split("/") if x.strip()]
            if not prs or not all(re.fullmatch(r"[PF]0?1", x) for x in prs):
                continue
            prefs = [r for r in (s.get("refs") or []) if A.base_name(r) in people]
            if len(prefs) < 2:
                continue
            old_refs = list(s.get("refs") or [])
            cast = cast_in_frame(s.get("frame"))
            src = "frame"
            if not cast:
                cast = speakers_of(s.get("line"))
                src = "台词"
            if not cast:
                rows.append({"ep": ep, "name": s["name"], "old_plan": plan, "new_plan": plan,
                             "old_refs": old_refs, "new_refs": old_refs, "cast": [],
                             "src": "无人名", "manual": True, "frame": s.get("frame") or ""})
                continue
            keep = cast[:3]
            new_refs = [c for c in ORDER if c in keep]
            new_refs += [r for r in old_refs
                         if A.base_name(r) in scenes or A.base_name(r) in props]
            n = len(keep)
            new_plan = "P01/F01" if n == 1 else ("P02/F02" if n == 2 else "P03/F03")
            rows.append({"ep": ep, "name": s["name"], "old_plan": plan, "new_plan": new_plan,
                         "old_refs": old_refs, "new_refs": new_refs, "cast": cast,
                         "src": src, "manual": False, "frame": s.get("frame") or ""})
            if a.apply:
                s["plan"] = new_plan
                s["refs"] = new_refs
                changed = True
        if a.apply and changed:
            os.makedirs(BAK, exist_ok=True)
            shutil.copyfile(fp, os.path.join(BAK, "首帧表_%s_%s.json" % (ep, time.strftime("%Y%m%d_%H%M%S"))))
            json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    from collections import Counter
    c = Counter("%s→%s" % (r["old_plan"], r["new_plan"]) for r in rows)
    L = ["# plan / refs 修正 · project2", "",
         "口径：plan 任一段是 P01/F01、且人物 refs ≥2 的镜，按 frame 里真正点名的人重定档。",
         "生成时间：2026-12-03 · %s" % ("已落盘" if a.apply else "仅预览，未写盘"), "",
         "共 %d 镜" % len(rows), "", "| 改动 | 镜数 |", "|---|---|"]
    for k, v in sorted(c.items(), key=lambda x: -x[1]):
        L.append("| %s | %d |" % (k, v))
    L += ["", "## 明细", "",
          "| 镜 | plan | 人物 refs | 画面里的人 | 依据 |", "|---|---|---|---|---|"]
    for r in rows:
        L.append("| `%s` | %s%s | %d → %d | %s | %s |" % (
            r["name"], r["old_plan"],
            "" if r["old_plan"] == r["new_plan"] else " → **%s**" % r["new_plan"],
            len([x for x in r["old_refs"] if A.base_name(x) in people]),
            len([x for x in r["new_refs"] if A.base_name(x) in people]),
            "、".join(r["cast"]) or "无",
            "⚠ 无人名，未动" if r.get("manual") else r.get("src", "")))
    open(OUT_MD, "w", encoding="utf-8", newline="\n").write("\n".join(L))
    print(json.dumps(dict(c), ensure_ascii=False))
    print("total", len(rows), "->", OUT_MD)


if __name__ == "__main__":
    main()