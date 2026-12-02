# -*- coding: utf-8 -*-
"""分镜方案编号校验：把首帧表的 plan 字段对照 方案注册表.json 过一遍。

用法
----
    python scheme_lint.py project1            # 全剧
    python scheme_lint.py project1 E01 E14    # 指定集

检查项
------
1. plan 缺失
2. 编号不在注册表
3. 格式不对（应为 "P01/F01"）
4. 入画人物数与方案不匹配（单/双/群/空镜）
5. 镜长与方案不匹配（>8 s 却挂在单镜主档上）

输出 `状态/方案校验_全剧.md`，同时打印摘要。
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = "project1"
EXCLUDE = {"旁白", "_default"}


def load_all(p=PROJ):
    reg = json.load(open(os.path.join(HERE, "方案注册表.json"), encoding="utf-8"))
    rec = json.load(open(os.path.join(HERE, "recipes.json"), encoding="utf-8"))
    chars = [k for k in rec.get("speakers", {}) if k not in EXCLUDE]
    # 长的名字优先匹配，避免「顾夫人」被「顾」类短词抢先
    chars.sort(key=len, reverse=True)
    return reg, chars


def tables(p=PROJ, eps=None):
    d = os.path.join(HERE, "projects", p, "镜头")
    if not os.path.isdir(d):
        return []
    out = []
    for fn in sorted(os.listdir(d)):
        m = re.match(r"^首帧表_(E\d{2,3})\.json$", fn)
        if not m:
            continue
        ep = m.group(1)
        if eps and ep not in eps:
            continue
        out.append((ep, os.path.join(d, fn)))
    return out


BODY = re.compile(r"手|指尖|袖口|背影|侧脸|下巴|眼睛|肩|手腕|脚|头发|脸")
TWOSHOT = re.compile(r"两人|二人|双方|过肩|对面|之间|前景.*后景|左右两侧")
OUT_SCENE = re.compile(r"画外|OS|VO|旁白")


def cast_of(shot, chars):
    """入画人物数：frame / motion 里的角色名 + 台词说话人 + 身体部位线索。"""
    txt = " ".join(str(shot.get(k) or "") for k in ("frame", "motion"))
    if OUT_SCENE.search(txt):
        txt = re.sub(r"（[^）]*画外[^）]*）", "", txt)
    hit = []
    for c in chars:
        if c in txt:
            hit.append(c)
    # 「顾北辰」命中后，避免把「顾北」类子串再算一次
    uniq = []
    for c in hit:
        if not any(c != u and c in u for u in uniq):
            uniq.append(c)
    n = len(uniq)
    # 有台词且没标画外 → 说话人在画内
    line = str(shot.get("line") or "").strip()
    vo = str(shot.get("vo") or "").strip()
    if line and "画外" not in vo:
        n = max(n, 1)
    if body := BODY.search(txt):
        n = max(n, 1)
    if TWOSHOT.search(txt):
        n = max(n, 2)
    return min(n, 6), uniq


def suggest(cast):
    if cast == 0:
        return "P04/F04"
    if cast == 1:
        return "P01/F01"
    if cast == 2:
        return "P02/F02"
    return "P03/F03"


def lint(p=PROJ, eps=None):
    reg, chars = load_all(p)
    schemes = reg["schemes"]
    rows, counts = [], {"ok": 0, "warn": 0, "error": 0}
    for ep, fp in tables(p, eps):
        d = json.load(open(fp, encoding="utf-8"))
        for s in d.get("shots", []):
            name = s.get("name")
            plan = (s.get("plan") or "").strip()
            cast, who = cast_of(s, chars)
            sec = round((s.get("len") or 0) / 24.0, 1)
            sug = suggest(cast)
            lv, msg = "ok", ""
            if not plan:
                lv, msg = "warn", "缺 plan"
            elif "/" not in plan:
                lv, msg = "error", "格式应为 Pxx/Fxx"
            else:
                pv, fn = [x.strip() for x in plan.split("/", 1)]
                if pv not in schemes:
                    lv, msg = "error", "未知预览编号 %s" % pv
                elif fn not in schemes:
                    lv, msg = "error", "未知正式编号 %s" % fn
                elif not pv.startswith("P") or not fn.startswith("F"):
                    lv, msg = "error", "预览须 P 开头、正式须 F 开头"
                elif pv != sug.split("/")[0]:
                    lv, msg = "warn", "入画 %d 人（%s），建议 %s" % (cast, "、".join(who) or "无", sug)
                elif sec > 8 and pv == "P01":
                    lv, msg = "warn", "镜长 %.1fs 偏长，单镜主档建议 ≤8s 或拆镜" % sec
            counts[lv] = counts.get(lv, 0) + 1
            rows.append({"ep": ep, "shot": name, "plan": plan or "-", "cast": cast,
                         "who": "、".join(who), "sec": sec, "suggest": sug,
                         "level": lv, "msg": msg})
    return {"rows": rows, "counts": counts, "schemes": schemes}


def to_md(res):
    L = ["# 分镜方案编号校验", ""]
    c = res["counts"]
    L.append("共 %d 镜：通过 %d / 提示 %d / 错误 %d" % (len(res["rows"]), c.get("ok", 0), c.get("warn", 0), c.get("error", 0)))
    L.append("")
    bad = [r for r in res["rows"] if r["level"] != "ok"]
    if not bad:
        L.append("全部镜头方案编号合法。")
        L.append("")
        return "\n".join(L)
    L.append("| 集 | 镜 | plan | 入画 | 时长 | 建议 | 级别 | 说明 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for r in bad:
        L.append("| %s | %s | %s | %d（%s） | %.1fs | %s | %s | %s |" % (
            r["ep"], r["shot"], r["plan"], r["cast"], r["who"] or "-", r["sec"],
            r["suggest"], r["level"], r["msg"]))
    L.append("")
    L.append("## 方案速查")
    L.append("")
    for k, v in res["schemes"].items():
        L.append("- **%s** %s · %s · %s · %s · %.0f s/镜%s" % (
            k, v["label"], v["mode"], v["size"], "%d 步" % v["steps"],
            v["sec"], "" if v.get("verified") else "（未整集验证）"))
    L.append("")
    return "\n".join(L)


def apply_plan(p=PROJ, eps=None, dry=False, force=False):
    """按入画人物数把建议方案写进首帧表；已有一版 plan 的不覆盖（force 时覆盖）。"""
    reg, chars = load_all(p)
    done = []
    for ep, fp in tables(p, eps):
        d = json.load(open(fp, encoding="utf-8"))
        n = 0
        for s in d.get("shots", []):
            if (s.get("plan") or "").strip() and not force:
                continue
            cast, _ = cast_of(s, chars)
            s["plan"] = suggest(cast)
            n += 1
        if n and not dry:
            bak = fp + (".bak_plan2" if force else ".bak_plan")
            if not os.path.exists(bak):
                os.replace(fp, bak)
                json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            else:
                json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        done.append((ep, n))
    return done


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    flags = [x for x in sys.argv[1:] if x.startswith("--")]
    p = a[0] if a else PROJ
    eps = a[1:] or None
    if "--apply" in flags:
        done = apply_plan(p, eps, force="--force" in flags)
        print("已回填 plan：")
        for ep, n in done:
            print("  %s +%d" % (ep, n))
    res = lint(p, eps)
    md = to_md(res)
    out = os.path.join(HERE, "projects", p, "状态", "方案校验_全剧.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(md)
    print(md)
    print("-> %s" % out)


if __name__ == "__main__":
    main()
