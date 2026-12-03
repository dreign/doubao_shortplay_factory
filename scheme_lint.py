# -*- coding: utf-8 -*-
"""分镜方案编号校验：把首帧表的 plan 字段对照 方案注册表.json 过一遍。

用法
----
    python scheme_lint.py project1            # 全剧
    python scheme_lint.py project1 E01 E14    # 指定集
    python scheme_lint.py project2 --apply    # 只补空的
    python scheme_lint.py project2 --apply --force   # 全部按规则重算

检查项
------
1. plan 缺失
2. 编号不在注册表
3. 格式不对（应为 "P01/F01"）
4. 入画人物数与方案不匹配（单/双/群/空镜）
5. 镜长与方案不匹配（>8 s 却挂在单镜主档上）

入画人数判定（cast_of）
----------------------
只数「有资产造型的人物」，按 frame/motion 文本判：
  a. 命中 ≥2 个人物名 / 拼音名 → 双人起
  b. 出现「两人 / 二人 / 双方 / 对峙 / 对视 / 面对面 / 过肩 / 并肩」→ 双人起
  c. 他 + 她 同时出现，且 refs 挂了 2 个以上人物 → 双人
  d. 「三人 / 众臣 / 群臣 / 满堂 / 文武百官 / 百姓挤满 / 两列排开」→ 群戏
  e. 无人名但写了手/眼/脸/肩/背影等身体部位 → 单人
  f. 以上都没有 → 空镜
台词说话人不参与计数：对话双方同框 ≠ 两人在画（对切镜头只有一人在画）。

输出 `状态/方案校验_全剧.md`，同时打印摘要。
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = "project1"
EXCLUDE = {"旁白", "_default"}

# 角色名 → 别名（含拼音）。剧本前半段 frame 是英文，靠这张表才认得出人。
ALIAS = {
    "陈知白": ["陈知白", "Chen Zhibai", "Zhibai"],
    "沈照夜": ["沈照夜", "Shen Zhaoye", "Zhaoye"],
    "周德海": ["周德海", "Zhou Dehai", "Dehai"],
    "李大人": ["李大人", "李崇", "Li Daren", "Li Chong"],
    "太后": ["太后", "Dowager", "Empress Dowager"],
    "摄政王": ["摄政王", "Prince Regent", "the Regent"],
    "赵文远": ["赵文远", "Zhao Wenyuan", "Wenyuan"],
    "陈母": ["陈母", "Chen's mother"],
    "陈父": ["陈父", "Chen's father"],
    "苏念念": ["苏念念", "Su Niannian"],
    "顾北辰": ["顾北辰", "Gu Beichen"],
    "顾夫人": ["顾夫人"],
    "顾老爷子": ["顾老爷子"],
    "小美": ["小美"],
    "苏母": ["苏母"],
    "王姨": ["王姨"],
    "苏强": ["苏强"],
}

# 人工复核后的定点修正（规则看得出、但画面上不是那回事的镜）
PLAN_FIX = {
    "project2": {
        # 陈知白凑近一名守卫耳边——守卫无资产造型，喂不了第二张参考图，仍按单人
        "EP003_S10": "P01/F01",
        # 沈照夜特写，他在画外，"两人之间"只是灯影
        "EP005_S18": "P01/F01",
        # "只有两人能听见"是音量描述，画面只有陈知白俯身
        "EP015_S08": "P01/F01",
        # 陈知白把玉举在自己与对方之间，画面主体是他与玉
        "EP017_S09": "P01/F01",
        # 兵马对冲的大全景，两人名但两支军队；没有人物参考图可喂，走首帧驱动档
        "EP022_S01": "P01/F01",
    }
}

BODY = re.compile(r"手|指尖|袖口|背影|侧脸|下巴|眼睛|眼睫|肩|手腕|脚|头发|脸|额|眉|唇|脖颈|喉结")
BODY_EN = re.compile(r"\b(hand|hands|finger|fingers|wrist|palm|knuckle|face|cheek|jaw|chin|eye|eyes|"
                     r"eyelash|shoulder|shoulders|nape|hair|lips|mouth|boots?|shoes?|sleeve|forearm)\b", re.I)
NEG_EN = re.compile(r"no face|face is not|not visible", re.I)
HE = re.compile(r"\bhe\b|\bhis\b|他")
SHE = re.compile(r"\bshe\b|\bher\b|她")
TWOSHOT = re.compile(r"两人|二人|双方|对峙|对视|面对面|过肩|一左一右|并肩")
TWOSHOT_EN = re.compile(r"two-shot|two shot|both of them|the two of them|face to face|"
                        r"facing (him|her|each other)", re.I)
THREE = re.compile(r"三人|众臣|群臣|满堂|一干人|众人|两侧各|左右各|列队|衙役们|家丁们|"
                   r"文武百官|众衙役|众百姓|百姓挤满|挤满堂下|两列排开")
THREE_EN = re.compile(r"three (people|figures|men)|a crowd|the crowd|several figures|group of", re.I)
OUT_SCENE = re.compile(r"画外|OS|VO|旁白")


def chars_of(p):
    """项目的入画候选人物：优先取资产索引里的「人物」，没有造型就不进这个名单。"""
    fp = os.path.join(HERE, "projects", p, "资产", "资产索引.json")
    if os.path.exists(fp):
        try:
            names = list((json.load(open(fp, encoding="utf-8")).get("人物") or {}).keys())
            if names:
                return names
        except Exception:
            pass
    rec = json.load(open(os.path.join(HERE, "recipes.json"), encoding="utf-8"))
    return [k for k in rec.get("speakers", {}) if k not in EXCLUDE]


def alias_flat(chars):
    """(别名, 正名) 列表，长别名优先，避免「李大人」被「李」类短串抢先。"""
    out = []
    for c in chars:
        for a in ALIAS.get(c, [c]):
            out.append((a, c))
    return sorted(out, key=lambda x: -len(x[0]))


def load_all(p=PROJ):
    reg = json.load(open(os.path.join(HERE, "方案注册表.json"), encoding="utf-8"))
    return reg, chars_of(p)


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


def cast_of(shot, chars):
    """入画人物数：frame / motion 里的角色名 + 双人词 + 身体部位线索。"""
    txt = " ".join(str(shot.get(k) or "") for k in ("frame", "motion"))
    if OUT_SCENE.search(txt):
        txt = re.sub(r"（[^）]*画外[^）]*）", "", txt)
    who = []
    for alias, canon in alias_flat(chars):
        if canon in chars and alias in txt and canon not in who:
            who.append(canon)
    n = len(who)
    refs = [r for r in (shot.get("refs") or []) if r in chars]
    if n < 2 and (TWOSHOT.search(txt) or TWOSHOT_EN.search(txt)):
        n = 2
    if n < 2 and HE.search(txt) and SHE.search(txt) and len(set(refs)) >= 2:
        n = 2
    if THREE.search(txt) or (THREE_EN.search(txt) and len(set(refs)) >= 2):
        n = max(n, 3)
    if n == 0 and (BODY.search(txt) or (BODY_EN.search(txt) and not NEG_EN.search(txt))):
        n = 1
    return min(n, 3), who


def suggest(cast):
    if cast == 0:
        return "P04/F04"
    if cast == 1:
        return "P01/F01"
    if cast == 2:
        return "P02/F02"
    return "P03/F03"


def _asset_people(p):
    """项目里真有造型图的人物名。ref2va 档要靠人物参考图，没有图就没有第二张脸可喂。"""
    fp = os.path.join(HERE, "projects", p, "资产", "资产索引.json")
    try:
        d = json.load(open(fp, encoding="utf-8"))
        return set((d.get("人物") or {}).keys())
    except Exception:
        return set()


def plan_for(shot, chars, p=PROJ):
    fix = (PLAN_FIX.get(p) or {})
    if shot.get("name") in fix:
        return fix[shot["name"]], -1, []
    cast, who = cast_of(shot, chars)
    if cast >= 2:
        people = _asset_people(p)
        if not any(r in people for r in (shot.get("refs") or [])):
            cast = 1        # 双人/群戏但一张人物参考都没挂，ref2va 只会白慢，退回单镜主档
    return suggest(cast), cast, who


def lint(p=PROJ, eps=None):
    reg, chars = load_all(p)
    schemes = reg["schemes"]
    rows, counts = [], {"ok": 0, "warn": 0, "error": 0}
    for ep, fp in tables(p, eps):
        d = json.load(open(fp, encoding="utf-8"))
        for s in d.get("shots", []):
            name = s.get("name")
            plan = (s.get("plan") or "").strip()
            sug, cast, who = plan_for(s, chars, p)
            sec = round((s.get("len") or 0) / 24.0, 1)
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
                    lv, msg = "warn", "入画 %d 人（%s），建议 %s" % (
                        cast if cast >= 0 else 0, "、".join(who) or "人工判定", sug)
                elif sec > 8 and pv == "P01":
                    lv, msg = "warn", "镜长 %.1fs 偏长，单镜主档建议 ≤8s 或拆镜" % sec
            counts[lv] = counts.get(lv, 0) + 1
            rows.append({"ep": ep, "shot": name, "plan": plan or "-", "cast": cast,
                         "who": "、".join(who), "sec": sec, "suggest": sug,
                         "level": lv, "msg": msg})
    return {"rows": rows, "counts": counts, "schemes": schemes}


def to_md(res, p=PROJ):
    L = ["# 分镜方案编号校验 · %s" % p, ""]
    c = res["counts"]
    L.append("共 %d 镜：通过 %d / 提示 %d / 错误 %d" % (
        len(res["rows"]), c.get("ok", 0), c.get("warn", 0), c.get("error", 0)))
    L.append("")
    dist = {}
    for r in res["rows"]:
        dist[r["plan"]] = dist.get(r["plan"], 0) + 1
    L.append("| 方案 | 镜数 | 占比 |")
    L.append("|---|---|---|")
    for k in sorted(dist):
        L.append("| %s | %d | %.1f%% |" % (k, dist[k], 100.0 * dist[k] / len(res["rows"])))
    L.append("")
    bad = [r for r in res["rows"] if r["level"] != "ok"]
    if not bad:
        L.append("全部镜头方案编号合法。")
        L.append("")
        return "\n".join(L)
    L.append("| 集 | 镜 | plan | 入画 | 时长 | 建议 | 级别 | 说明 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for r in bad:
        L.append("| %s | %s | %s | %s（%s） | %.1fs | %s | %s | %s |" % (
            r["ep"], r["shot"], r["plan"], "-" if r["cast"] < 0 else r["cast"],
            r["who"] or "-", r["sec"], r["suggest"], r["level"], r["msg"]))
    L.append("")
    L.append("## 方案速查")
    L.append("")
    for k, v in res["schemes"].items():
        L.append("- **%s** %s · %s · %s · %s · %.0f s/镜%s" % (
            k, v["label"], v["mode"], v["size"], "%d 步" % v["steps"],
            v["sec"], "" if v.get("verified") else "（未整集验证）"))
    L.append("")
    return "\n".join(L)


def write_json(fp, data):
    tmp = fp + ".tmp"
    json.dump(data, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, fp)


def apply_plan(p=PROJ, eps=None, dry=False, force=False):
    """按入画人物数把建议方案写进首帧表；已有一版 plan 的不覆盖（force 时覆盖）。"""
    reg, chars = load_all(p)
    done, changes = [], []
    for ep, fp in tables(p, eps):
        d = json.load(open(fp, encoding="utf-8"))
        n = 0
        for s in d.get("shots", []):
            old = (s.get("plan") or "").strip()
            if old and not force:
                continue
            sug, cast, who = plan_for(s, chars, p)
            if old != sug:
                changes.append((ep, s["name"], old or "-", sug, cast, "、".join(who)))
            s["plan"] = sug
            n += 1
        if n and not dry:
            bak = fp + (".bak_plan2" if force else ".bak_plan")
            if not os.path.exists(bak):
                os.replace(fp, bak)
            write_json(fp, d)
        done.append((ep, n))
    return done, changes


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    flags = [x for x in sys.argv[1:] if x.startswith("--")]
    p = a[0] if a else PROJ
    eps = a[1:] or None
    if "--apply" in flags:
        done, changes = apply_plan(p, eps, force="--force" in flags)
        print("已回填 plan：")
        for ep, n in done:
            print("  %s +%d" % (ep, n))
        print("改动 %d 镜" % len(changes))
        if changes:
            rows = ["# 方案调整明细 · %s" % p, "", "| 集 | 镜 | 原方案 | 新方案 | 入画 | 人物 |",
                    "|---|---|---|---|---|---|"]
            for ep, nm, old, new, cast, who in changes:
                rows.append("| %s | %s | %s | %s | %s | %s |" % (
                    ep, nm, old, new, "-" if cast < 0 else cast, who or "人工判定"))
            out2 = os.path.join(HERE, "projects", p, "状态", "方案调整_明细.md")
            os.makedirs(os.path.dirname(out2), exist_ok=True)
            open(out2, "w", encoding="utf-8").write("\n".join(rows) + "\n")
            print("-> %s" % out2)
    res = lint(p, eps)
    md = to_md(res, p)
    out = os.path.join(HERE, "projects", p, "状态", "方案校验_全剧.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write(md)
    print(md)
    print("-> %s" % out)


if __name__ == "__main__":
    main()
