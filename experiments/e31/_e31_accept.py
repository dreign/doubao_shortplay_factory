# -*- coding: utf-8 -*-
"""EP031 验收：图片规格 / 重复构图 / 造型解析 / 声画提示词覆盖 / 后期素材完备性。
只读，产出 状态/验收_EP031.json 与 状态/验收_EP031.md
"""
import json, os, hashlib
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(ROOT, "projects", "project2")
FR = os.path.join(P, "镜头", "首帧")
TBL = os.path.join(P, "镜头", "首帧表_E31.json")
IDX = json.load(open(os.path.join(P, "资产", "资产索引.json"), encoding="utf-8"))

d = json.load(open(TBL, encoding="utf-8"))
shots = d["shots"]
rows, problems = [], []

# ---- 资产索引扁平化 ----
def idx_map(section):
    out = {}
    v = IDX.get(section) or {}
    for name, item in v.items():
        if isinstance(item, dict):
            out[name] = item
    return out

PEOPLE = idx_map("人物")
SCENES = idx_map("场景") or idx_map("地点")
PROPS = idx_map("道具")
STYLES = {L.get("id") for it in PEOPLE.values() for L in (it.get("looks") or [])}


def dhash(path, n=8):
    im = Image.open(path).convert("L").resize((n + 1, n), Image.LANCZOS)
    a = np.asarray(im, dtype=np.int16)
    return "".join("1" if a[y, x] < a[y, x + 1] else "0" for y in range(n) for x in range(n))


def ham(a, b):
    return sum(1 for x, y in zip(a, b) if x != y)


hashes = {}
for s in shots:
    name = s["name"]
    fp = os.path.join(FR, "首帧_%s.png" % name)
    r = {"shot": name, "file": os.path.basename(fp), "sec": round((s.get("len") or 0) / 24), "checks": {}}
    if not os.path.exists(fp):
        r["checks"]["file"] = "缺图"
        problems.append((name, "缺图"))
        rows.append(r)
        continue
    im = Image.open(fp)
    im.load()
    w, h = im.size
    g = np.asarray(im.convert("L").resize((120, int(120 * h / w)), Image.BILINEAR), dtype=np.float32)
    ok_size = (w, h) == (768, 1344)
    r["size"] = "%dx%d" % (w, h)
    r["checks"]["file"] = "ok"
    r["checks"]["size"] = "ok" if ok_size else "异常 %dx%d" % (w, h)
    r["checks"]["content"] = "ok" if g.std() >= 6 else "近乎纯色"
    r["md5"] = hashlib.md5(open(fp, "rb").read()).hexdigest()
    hashes[name] = dhash(fp)
    if not ok_size:
        problems.append((name, "尺寸 %dx%d" % (w, h)))
    if g.std() < 6:
        problems.append((name, "近乎纯色"))

    # 造型解析：looks 里每个 角色 -> look id 必须在索引里且文件存在
    look_note = []
    for who, lid in (s.get("looks") or {}).items():
        item = PEOPLE.get(who) or PEOPLE.get(who.split("（")[0])
        if not item:
            look_note.append("%s:角色未入索引" % who)
            problems.append((name, "造型 %s 角色未入索引" % who))
            continue
        looks = item.get("looks") or []
        hit = next((L for L in looks if L.get("id") == lid or L.get("name") == lid), None)
        if not hit:
            look_note.append("%s:%s 未定义" % (who, lid))
            problems.append((name, "造型 %s·%s 未定义" % (who, lid)))
            continue
        f = os.path.join(P, "资产", "人物", hit.get("file") or "")
        look_note.append("%s:%s→%s" % (who, lid, "ok" if os.path.exists(f) else "缺文件"))
        if not os.path.exists(f):
            problems.append((name, "造型文件缺 %s" % hit.get("file")))
    r["looks"] = look_note

    # refs 是否都在索引里（人/场景/道具）
    miss_ref = []
    for ref in (s.get("refs") or []):
        if ref in PEOPLE or ref in STYLES:
            continue
        if ref in PROPS or ref in SCENES:
            continue
        if ref.startswith("造型:"):
            continue
        miss_ref.append(ref)
    r["refs_missing"] = miss_ref
    if miss_ref:
        problems.append((name, "refs 未入索引：" + "、".join(miss_ref)))

    # 声画：有台词 + 露脸（人物镜，非道具/空镜）→ motion 必须写口型
    line = (s.get("line") or "").strip()
    plan = (s.get("plan") or "")
    face = plan.startswith("P01") or plan.startswith("F01") or plan.startswith("P02") or plan.startswith("F02")
    m = s.get("motion") or ""
    need_lip = bool(line) and face
    has_lip = ("口型" in m) or ("说话" in m)
    r["lip"] = {"need": need_lip, "has": has_lip}
    if need_lip and not has_lip:
        problems.append((name, "有台词露脸但 motion 无口型约束"))
    rows.append(r)

# ---- 集内重复构图 ----
dup = []
names = list(hashes)
for i in range(len(names)):
    for j in range(i + 1, len(names)):
        dd = ham(hashes[names[i]], hashes[names[j]])
        if dd <= 8:
            dup.append({"a": names[i], "b": names[j], "d": dd})
if dup:
    problems.append(("*", "集内近重复构图 %d 对" % len(dup)))

# ---- 后期素材 ----
extra = {
    "S11_全黄同机位": os.path.join(FR, "首帧_EP031_S11_全黄.png"),
    "S01_榜面已合成": os.path.join(FR, "首帧_EP031_S01.png"),
}
extra_ok = {k: os.path.exists(v) for k, v in extra.items()}

# ---- 汇总 ----
total = len(shots)
frame_ok = sum(1 for r in rows if r["checks"].get("file") == "ok" and r["checks"].get("size") == "ok"
               and r["checks"].get("content") == "ok")
lip_need = [r for r in rows if r.get("lip", {}).get("need")]
lip_ok = [r for r in lip_need if r["lip"]["has"]]
res = {
    "ep": d.get("ep"), "version": d.get("version"), "shots": total,
    "seconds": round(sum((s.get("len") or 0) for s in shots) / 24.0, 1),
    "frame_ok": frame_ok, "problems": [{"shot": a, "issue": b} for a, b in problems],
    "dup": dup, "lip": {"need": len(lip_need), "ok": len(lip_ok),
                        "missing": [r["shot"] for r in lip_need if not r["lip"]["has"]]},
    "extras": extra_ok, "rows": rows,
}
json.dump(res, open(os.path.join(P, "状态", "验收_EP031.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ---- Markdown ----
L = []
L.append("# EP031 验收单")
L.append("")
L.append("- 集：%s（%s）｜%d 镜｜%.1f s" % (d.get("ep"), d.get("version"), total, res["seconds"]))
L.append("- 图片规格合格：%d/%d（768×1344、9:16、非空白）" % (frame_ok, total))
L.append("- 集内近重复构图：%d 对" % len(dup))
L.append("- 有台词且露脸、需要口型约束：%d 镜，已写：%d 镜" % (len(lip_need), len(lip_ok)))
L.append("- 后期素材：S11 全黄同机位 %s｜S01 榜面合成版 %s" % (
    "在位" if extra_ok["S11_全黄同机位"] else "缺", "在位" if extra_ok["S01_榜面已合成"] else "缺"))
L.append("")
L.append("## 逐镜")
L.append("")
L.append("| 镜 | 秒 | 尺寸 | 造型解析 | refs 未入索引 | 口型 |")
L.append("|---|---|---|---|---|---|")
for r in rows:
    lip = "需/有" if r.get("lip", {}).get("need") and r["lip"]["has"] else (
        "需/缺" if r.get("lip", {}).get("need") else "无需")
    L.append("| %s | %s | %s | %s | %s | %s |" % (
        r["shot"][-3:], r.get("sec"), r.get("size", "-"),
        "；".join(r.get("looks") or []) or "-",
        "、".join(r.get("refs_missing") or []) or "-", lip))
L.append("")
L.append("## 问题清单")
L.append("")
if problems:
    for a, b in problems:
        L.append("- %s：%s" % (a, b))
else:
    L.append("- 无")
L.append("")
L.append("## 结论")
L.append("")
if not problems:
    L.append("**通过**。14 镜图片规格统一、造型可解析、无重复构图、口型约束齐备，可进入逐镜视频生成。")
else:
    L.append("**有条件通过**，需处理上面 %d 条。" % len(problems))
open(os.path.join(P, "状态", "验收_EP031.md"), "w", encoding="utf-8").write("\n".join(L))
print("图片合格 %d/%d｜重复 %d 对｜口型 %d/%d｜问题 %d 条" % (
    frame_ok, total, len(dup), len(lip_ok), len(lip_need), len(problems)))
for a, b in problems:
    print("  -", a, b)
print("extras", extra_ok)

