# -*- coding: utf-8 -*-
"""首帧废图检测：把「三格拼版 / 多重曝光 / 无主体」筛成清单。

为什么不是纯图像识别
------------------
没有检测模型时，纯像素统计分不开「三格拼版」和「正常特写」——
特写的上下三段本来就像（脸、衣领、背景），三段相似度会和拼版一样高。
所以这里用**两条腿**：
  1) 文本规则（主判据，能解释根因）：plan 与 refs 打架 = 叠影；frame 太空 = 三格；
  2) 几何特征（辅判据，只做旁证）：分隔横带、h/3 与 2h/3 处的行间跳变、三段相似度、拉普拉斯方差。

输出
----
状态/废帧清单_20261203.json   每镜一条，含 level / flags / why / feat
状态/废帧清单_20261203.md     总览 + 按集统计 + fail 明细
状态/废帧联系表/EPxxx.jpg     每集一张缩略图网格（带镜名与判定），供人眼复核

用法
----
python detect_bad_frames.py                 # 出清单
python detect_bad_frames.py --sheets        # 同时出联系表
python detect_bad_frames.py --ep E01 E02    # 只跑指定集
"""
import argparse
import glob
import json
import os
import re
import sys

import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

P = "project2"
ROOT = os.path.join(HERE, "projects", P)
FRAME_DIR = os.path.join(ROOT, "镜头", "首帧")
OUT_JSON = os.path.join(ROOT, "状态", "废帧清单_20261203.json")
OUT_MD = os.path.join(ROOT, "状态", "废帧清单_20261203.md")
SHEET_DIR = os.path.join(ROOT, "状态", "废帧联系表")

# ---------------- 文本规则 ----------------
SPACE_WORDS = ("画面左", "画面右", "画面中", "正中", "前景", "后景", "背景", "左侧", "右侧",
               "中央", "上方", "下方", "靠近", "身后", "身前", "门口", "窗边", "桌")
BODY_WORDS = ("手", "指", "脸", "眼", "肩", "背", "袖", "脚", "发", "下巴", "额头", "脸侧",
              "纸", "玉", "剑", "刀", "门", "窗", "桌", "杯", "碗", "灯", "衣", "帽", "书", "信")
# 文学化开头：只写声音/情绪，没写画面
LIT_HEAD = re.compile(r"^[「『\"]|^[一二三四五六七八九十]+声|^(忽然|突然|猛地|缓缓|终于|片刻|片刻后)")


# 批量占位模板：E04 之后每镜都是「英文模板 + 一句中文」，中文那句没写画面
TEMPLATE_RE = re.compile(
    r"^9:16 vertical[^.]*?cinematic realism[^.]*?practical light\.\s*(.*)$", re.S)
# 明确有人体动作，却没有任何人物参考图 → 模型只能画概念图/空镜
PERSON_ACT = re.compile(r"(手|指|肩|背|脸|眼|下巴|袖|脚|膝|跪|站|坐|转身|抬头|低头|递|接|握|推|拉)")


def frame_template(frame):
    """返回 (是否模板, 中文正文, 中文字数)。"""
    m = TEMPLATE_RE.match((frame or "").strip())
    if not m:
        return False, "", 0
    cn = m.group(1).strip()
    return True, cn, len(re.sub(r"\s", "", cn))


def frame_is_thin(frame):
    f = (frame or "").strip()
    n = len(re.sub(r"\s", "", f))
    if n < 45:
        return True, "frame 仅 %d 字" % n
    has_space = any(w in f for w in SPACE_WORDS)
    has_body = any(w in f for w in BODY_WORDS)
    if not has_space and not has_body:
        return True, "frame 无空间位置/无具体主体"
    if LIT_HEAD.match(f) and not has_space:
        return True, "frame 以文学句开头且无空间锚"
    return False, ""


# ---------------- 几何特征 ----------------

def low_std_bands(g):
    """窄的、横贯整幅的低方差带（纯色缝）。"""
    h = g.shape[0]
    std = g.std(axis=1)
    low = std < 10.0
    out, i = [], 0
    while i < h:
        if low[i]:
            j = i
            while j < h and low[j]:
                j += 1
            if 2 <= (j - i) <= max(6, int(h * 0.08)):
                out.append((i, j))
            i = j
        else:
            i += 1
    return out


def seam_ratio(g):
    """h/3、2h/3 附近 ±5% 的行间跳变，相对全图中位数的倍数。"""
    h = g.shape[0]
    gf = g.astype(np.float32)
    d = np.abs(np.diff(gf, axis=0)).mean(axis=1)
    med = float(np.median(d)) + 1e-6
    out = []
    for frac in (1 / 3, 2 / 3):
        y0 = int(h * frac)
        lo, hi = max(1, int(y0 - h * 0.05)), min(h - 1, int(y0 + h * 0.05))
        out.append(float(d[lo:hi].max() / med))
    return out


def seg_corr(g, n):
    parts = np.array_split(g, n, axis=0)
    vs = []
    for p in parts:
        im = Image.fromarray(p).resize((40, 40), Image.BILINEAR)
        vs.append(np.asarray(im, dtype=np.float32).ravel())
    cs = []
    for i in range(n):
        for j in range(i + 1, n):
            a, b = vs[i] - vs[i].mean(), vs[j] - vs[j].mean()
            den = (np.linalg.norm(a) * np.linalg.norm(b)) or 1e-6
            cs.append(float(a @ b / den))
    return min(cs)


def lap_var(g):
    f = g.astype(np.float32)
    lap = (-4 * f[1:-1, 1:-1] + f[:-2, 1:-1] + f[2:, 1:-1] + f[1:-1, :-2] + f[1:-1, 2:])
    return float(lap.var())


def inspect(fp):
    im = Image.open(fp)
    g = np.asarray(im.convert("L"))
    if max(g.shape) > 900:
        g2 = np.asarray(im.convert("L").resize((g.shape[1] // 2, g.shape[0] // 2)))
    else:
        g2 = g
    bands = low_std_bands(g2)
    s13, s23 = seam_ratio(g2)
    return {
        "w": im.size[0], "h": im.size[1],
        "bands": len(bands),
        "seam13": round(s13, 2), "seam23": round(s23, 2),
        "hlines": count_hlines(fp, im.size[0]),
        "lapvar": int(lap_var(g2)),
    }


def count_hlines(fp, w):
    """贯穿 ≥55% 宽度的近水平长线，按 8px 聚类后计数。cv2 在中文路径下必须 imdecode。"""
    g = cv2.imdecode(np.fromfile(fp, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if g is None:
        return 0
    edges = cv2.Canny(g, 60, 160)
    ls = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=80,
                         minLineLength=int(w * 0.55), maxLineGap=int(w * 0.06))
    if ls is None:
        return 0
    ys = []
    for x1, y1, x2, y2 in ls.reshape(-1, 4):
        if x2 == x1:
            continue
        if abs(np.degrees(np.arctan2(y2 - y1, x2 - x1))) < 3.0:
            ys.append(int(min(y1, y2)))
    ys.sort()
    n, last = 0, -99
    for y in ys:
        if y - last > 8:
            n += 1
        last = y
    return n


def classify(feat, shot, persons, refs_n):
    flags, why = [], []
    plan = shot.get("plan") or ""
    # 0) 图比首帧表旧：frame 已经重写，图还是旧 frame 出的，必须重出
    if feat.get("stale"):
        flags.append("stale")
        why.append("图比首帧表旧（frame 已改，图没重出）")
    # 1) 叠影：单人档挂了多张人脸（plan 与 refs 打架，模型只能多重曝光硬塞）
    single = any(re.fullmatch(r"[PF]0?1", x.strip()) for x in plan.split("/") if x.strip())
    if persons >= 2 and single:
        flags.append("ghost")
        why.append("plan=%s 是单人档，却挂了 %d 张人物参考" % (plan, persons))
    # 2) frame 还是批量占位模板：中文那句没写画面，必出三格 / 概念设定图
    is_tpl, cn, n = frame_template(shot.get("frame"))
    if is_tpl:
        if n < 70:
            flags.append("frame_todo")
            why.append("frame 仍是占位模板（中文 %d 字，没写景别/主体/位置）" % n)
        elif n < 110:
            flags.append("frame_weak")
            why.append("frame 中文 %d 字，信息偏少" % n)
    # 3) 有明确人物动作却没有人物参考图
    body = (shot.get("frame") or "") + " " + (shot.get("line") or "")
    if persons == 0 and PERSON_ACT.search(body):
        flags.append("no_person_ref")
        why.append("画面有人物动作，但 refs 里没有人物图")
    # 4) 整幅几乎没有细节
    if feat["lapvar"] < 25:
        flags.append("flat")
        why.append("拉普拉斯方差 %d，画面近乎空白" % feat["lapvar"])
    # 5) 几何旁证，只用于 suspect
    if feat.get("hlines", 0) >= 2:
        flags.append("hline2")
        why.append("检出 %d 条贯穿长横线（可能是拼版边）" % feat["hlines"])

    # 硬判：结构性错误（重出也救不回来，必须先改 plan / 重写 frame）
    hard = {"ghost", "frame_todo", "stale"}
    if hard & set(flags):
        level = "fail"
    elif flags:
        level = "suspect"
    else:
        level = "ok"
    return level, flags, why


def load_shots(eps=None):
    idx = {}
    for fp in sorted(glob.glob(os.path.join(ROOT, "镜头", "首帧表_E[0-9][0-9].json"))):
        try:
            d = json.load(open(fp, encoding="utf-8"))
        except Exception:
            continue
        ep = d.get("ep") or os.path.basename(fp)[5:8]
        if eps and ep not in eps:
            continue
        jt = os.path.getmtime(fp)
        for s in d.get("shots", []):
            s["_ep"] = ep
            s["_json_mtime"] = jt
            idx[s["name"]] = s
    return idx


def persons_of(shot):
    n = 0
    for r in shot.get("refs") or []:
        base = re.sub(r"[（(][^）)]*[）)]", "", r)
        if base in ("掌柜", "大娘"):
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheets", action="store_true")
    ap.add_argument("--ep", nargs="*")
    a = ap.parse_args()

    shots = load_shots(set(a.ep) if a.ep else None)
    files = sorted(glob.glob(os.path.join(FRAME_DIR, "*.png")))
    name_of = {}
    for fp in files:
        m = re.match(r"首帧_(EP\d{3}_S\d{2,3})\.png$", os.path.basename(fp))
        if m:
            name_of[m.group(1)] = fp

    # 人物参考张数：靠 refs 里的名字在资产索引中属于「人物」
    import assets as A
    idx = A.load_index(P)
    people = set((idx.get("人物") or {}).keys())

    def person_refs(shot):
        n = 0
        for r in shot.get("refs") or []:
            if A.base_name(r) in people:
                n += 1
        return n

    rows, missing = [], []
    for nm, s in shots.items():
        fp = name_of.get(nm)
        if not fp:
            missing.append(nm)
            continue
        try:
            feat = inspect(fp)
        except Exception as e:
            rows.append({"name": nm, "ep": s["_ep"], "file": os.path.basename(fp),
                         "level": "error", "flags": ["read_error"], "why": [str(e)[:80]], "feat": {}})
            continue
        feat["stale"] = os.path.getmtime(fp) < (s.get("_json_mtime") or 0) - 1
        pr = person_refs(s)
        level, flags, why = classify(feat, s, pr, len(s.get("refs") or []))
        rows.append({"name": nm, "ep": s["_ep"], "file": os.path.basename(fp),
                     "level": level, "flags": flags, "why": why, "feat": feat,
                     "plan": s.get("plan"), "frame_len": len(re.sub(r"\s", "", s.get("frame") or "")),
                     "refs": s.get("refs") or [], "person_refs": pr})

    rows.sort(key=lambda r: (r["ep"], int(r["name"].rsplit("S", 1)[-1])))
    summary = {
        "shots_total": len(shots),
        "frames_found": len(rows),
        "frames_missing": len(missing),
        "fail": sum(1 for r in rows if r["level"] == "fail"),
        "suspect": sum(1 for r in rows if r["level"] == "suspect"),
        "ok": sum(1 for r in rows if r["level"] == "ok"),
        "fail_frame_todo": sum(1 for r in rows if "frame_todo" in r["flags"]),
        "fail_ghost": sum(1 for r in rows if "ghost" in r["flags"]),
        "fail_both": sum(1 for r in rows if "ghost" in r["flags"] and "frame_todo" in r["flags"]),
        "fail_stale": sum(1 for r in rows if "stale" in r["flags"]),
    }
    json.dump({"summary": summary, "rows": rows, "missing": sorted(missing)},
              open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # ---- md ----
    per_ep = {}
    for r in rows:
        d = per_ep.setdefault(r["ep"], {"n": 0, "fail": 0, "suspect": 0, "ok": 0})
        d["n"] += 1
        d[r["level"]] = d.get(r["level"], 0) + 1
    L = ["# 首帧废图检测 · project2", "",
         "生成时间：2026-12-03 · 判据见 `detect_bad_frames.py` 顶部说明", "",
         "> **口径**：fail = 结构性必返工，不是「图难看」。三条判据：",
         "> ① `frame_todo` —— frame 仍是批量占位模板（`9:16 vertical … practical light.` + 一句十几字中文），",
         "> 重出也只会得到三格 / 全身站姿 / 概念设定图；",
         "> ② `ghost` —— plan 是单人档（P01/F01）却挂了 ≥2 张人物定妆图，模型只能多重曝光，或把几个人并排画进来。",
         "> ③ `stale` —— 图比首帧表旧：frame 或 refs 改过，图还是改之前出的，必须重出。",
         "> 本次 frame_todo %d、ghost %d、stale %d，三者有重叠，并集 %d。" % (
             summary["fail_frame_todo"], summary["fail_ghost"], summary["fail_stale"], summary["fail"]),
         "> `stale` 不代表图难看，只代表图不是当前 frame / refs 出的——按流程同样要重出，否则改了等于没改。",
         "> suspect = 图像有拼版/空白迹象，或画面有人物动作却没有人物参考图，需人眼复核（见 `废帧联系表/`）。", "",
         "> **局限**：没有检测模型时，纯像素统计分不开「三格拼版」和「正常特写」——特写的上下三段本来就相似。",
         "> 所以三格靠 frame 文本反推（frame 没写画面的镜必出三格），图像只做旁证（LapLacian 方差、贯穿横线）。", "",
         "## 总览", "",
         "| 项 | 数 |", "|---|---|",
         "| 剧集总镜数 | %d |" % summary["shots_total"],
         "| 已出首帧 | %d |" % summary["frames_found"],
         "| 尚未出图 | %d |" % summary["frames_missing"],
         "| **fail（必返工）** | **%d** |" % summary["fail"],
         "| suspect（可疑） | %d |" % summary["suspect"],
         "| ok | %d |" % summary["ok"], "",
         "## 按集", "",
         "| 集 | 有图 | fail | suspect | ok |", "|---|---|---|---|---|"]
    for ep in sorted(per_ep):
        d = per_ep[ep]
        L.append("| %s | %d | **%d** | %d | %d |" % (ep, d["n"], d["fail"], d["suspect"], d.get("ok", 0)))
    L += ["", "## fail 明细（每集列前 3 条，全量见 json）", ""]
    for ep in sorted(per_ep):
        rs = [r for r in rows if r["ep"] == ep and r["level"] == "fail"]
        if not rs:
            continue
        L.append("### %s（%d）" % (ep, len(rs)))
        for r in rs[:3]:
            L.append("- `%s` %s — %s" % (r["name"], "/".join(r["flags"]), "；".join(r["why"])))
        if len(rs) > 3:
            L.append("- …… 其余 %d 条见 `废帧清单_20261203.json`" % (len(rs) - 3))
        L.append("")
    L += ["## 缺图镜", "", "、".join("`%s`" % x for x in sorted(missing)) or "无", ""]
    open(OUT_MD, "w", encoding="utf-8", newline="\n").write("\n".join(L))

    print(json.dumps(summary, ensure_ascii=False))
    from collections import Counter
    print("flags:", json.dumps(dict(Counter(f for r in rows for f in r["flags"])), ensure_ascii=False))

    if a.sheets:
        os.makedirs(SHEET_DIR, exist_ok=True)
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 22)
        except Exception:
            font = ImageFont.load_default()
        by_ep = {}
        for r in rows:
            by_ep.setdefault(r["ep"], []).append(r)
        for ep, rs in sorted(by_ep.items()):
            cols, cw, ch = 6, 240, 440
            rowsn = (len(rs) + cols - 1) // cols
            sheet = Image.new("RGB", (cols * cw, rowsn * ch + 40), (24, 24, 26))
            dr = ImageDraw.Draw(sheet)
            dr.text((10, 8), "%s 首帧检测（fail=红 suspect=黄）" % ep, fill=(235, 235, 235), font=font)
            for i, r in enumerate(rs):
                x, y = (i % cols) * cw, (i // cols) * ch + 40
                im = Image.open(os.path.join(FRAME_DIR, r["file"])).convert("RGB")
                im.thumbnail((cw - 12, ch - 60))
                sheet.paste(im, (x + 6, y + 6))
                color = {"fail": (255, 90, 90), "suspect": (255, 200, 90)}.get(r["level"], (140, 140, 140))
                dr.rectangle([x + 2, y + 2, x + cw - 3, y + ch - 2], outline=color, width=3)
                dr.text((x + 8, y + ch - 48), r["name"], fill=color, font=font)
            sheet.save(os.path.join(SHEET_DIR, "%s.jpg" % ep), quality=88)
        print("sheets ->", SHEET_DIR)


if __name__ == "__main__":
    main()
