# -*- coding: utf-8 -*-
"""资产图生成：人物定型稿 / 造型 / 场景 / 道具。

- 人物、造型走《人物参考图模板.txt》的四视图模板（上 2/3 面部特写 + 下 1/3 无头三视图）
- 造型图拿该角色已出的人物图当参考图锁脸；人物图还没出就纯文生（会提示先出人物图）
- 场景出空镜、道具出单件，另用模板
- 尺寸统一 864×1536（9:16）；每次生成都进版本：老图搬进 资产/历史/<类>/，versions.json 记一条
- 描述直接取《项目设定/视觉设定.md》的条目正文，改设定就等于改提示词，不另存一份文案

CLI:
  python asset_gen.py project2 人物 陈知白
  python asset_gen.py project2 造型 陈知白·钦差蟒袍
  python asset_gen.py project2 all            # 只补缺图
  python asset_gen.py project2 all --force    # 全部重出
"""
import hashlib
import json
import os
import random
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

W, H = 864, 1536
KINDS = ("人物", "造型", "场景", "道具")
TPL_FILE = os.path.join(HERE, "人物参考图模板.txt")

# 模板文件丢了也不至于生成不了
TPL_PERSON = ("9:16，电影级写实，纯灰平铺灰色背景，无透视畸变，人体比例标准，单张画布布局：上边2/3画面超大面部正面特写，"
              "下边区域横向等距排布无头三视图（正面全身、侧面全身，背面全身），视图间距均等，全身姿态自然直立，"
              "全身光影、肤色、五官神态、发型服饰配饰在四个视图完全统一，1:1复刻五官脸型、发色发型、身高体态、"
              "服装配色布料褶皱、腕间腕表配饰，高精度角色定型参考稿，线条干净规整，明暗柔和统一，无多余杂物，"
              "面部五官不走形，人体结构严谨。人物描述：{人物描述}")
TPL_SCENE = ("9:16，电影级写实，空镜，画面中不出现人物，{描述}。竖构图平视，景深自然，材质纹理清晰，"
             "光线方向与描述一致，无文字、无水印、无现代物件。")
TPL_PROP = ("9:16，电影级写实，纯灰平铺背景，单件道具居中，{描述}。按材质自然摆放：纸张、布匹、囊袋自然摊开铺平，"
            "器物、器具直立摆放；正面与侧面结构清楚，材质纹理可见，柔和均匀布光，无人物、无手、无文字、无水印、无现代物件。")


def proj_dir(p):
    return os.path.join(HERE, "projects", p)


def pfile(p, *rel):
    return os.path.join(proj_dir(p), *rel)


def cfg(p):
    fp = pfile(p, "项目设定", "世界锁定.json")
    try:
        return json.load(open(fp, encoding="utf-8"))
    except Exception:
        return {}


def era_anchor(p):
    c = cfg(p)
    return (c.get("anchor_zh") or "").strip()


# ---------- 视觉设定 ----------
def vs_body(p):
    """视觉设定 -> {(类, 名字): 正文}；正文已去掉标题、分隔线与加粗标记。"""
    fp = pfile(p, "项目设定", "视觉设定.md")
    out = {}
    if not os.path.exists(fp):
        return out
    cur, buf = None, []
    km = {"人物": "人物", "造型": "造型", "地点": "场景", "道具": "道具"}
    for ln in open(fp, encoding="utf-8"):
        m = re.match(r"^##\s+(人物|造型|地点|道具)\s*·\s*(.+?)\s*$", ln)
        if m:
            if cur:
                out[cur] = "\n".join(buf).strip()
            cur, buf = (km[m.group(1)], m.group(2)), []
            continue
        if ln.strip() in ("", "---"):
            if buf and buf[-1] != "":
                buf.append("")
            continue
        buf.append(ln.rstrip())
    if cur:
        out[cur] = "\n".join(buf).strip()
    return out


def _plain(txt):
    t = re.sub(r"\*\*(.+?)\*\*\s*[：:]?", r"\1：", txt or "")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{2,}", "\n", t).strip()
    return t


def person_desc(body):
    """人物条目：整段当描述（外形、发式、气质锚点都要，出图靠它定脸和站姿）。"""
    return _plain(body)


def look_desc(body):
    """造型条目：去掉「生效 / 主用」两行（那是排期信息，不是画法），保留正文与连戏锁。"""
    keep = []
    for ln in (body or "").split("\n"):
        s = ln.strip()
        if re.match(r"^(生效|主用)\s*[：:]", s):
            continue
        keep.append(ln)
    return _plain("\n".join(keep))


# ---------- 提示词 ----------
def first_look(p, who):
    """该角色生效集最早的那套造型名（人物定型图要穿基准装，不能光着给模型自己编）。"""
    vs = vs_body(p)
    best, best_ep = "", 9999
    for (kind, name) in vs:
        if kind != "造型" or name.partition("·")[0] != who:
            continue
        e = eff_eps(p, name)
        m = re.search(r"E(\d+)", e or "")
        if m and int(m.group(1)) < best_ep:
            best, best_ep = name, int(m.group(1))
    return best


def build_prompt(p, kind, name, body=None):
    vs = vs_body(p) if body is None else None
    if kind in ("人物", "造型"):
        tpl = TPL_PERSON
        try:
            tpl = open(TPL_FILE, encoding="utf-8").read().strip() or TPL_PERSON
        except Exception:
            pass
        if era_anchor(p) and "当代" not in era_anchor(p):
            # 模板里的「腕间腕表」是给现代剧写的；古装剧留着它会真给角色画一块表
            tpl = tpl.replace("腕间腕表配饰", "腕间配饰")
        if kind == "人物":
            d = person_desc(body if body is not None else vs.get(("人物", name), ""))
            lk = first_look(p, name)
            if lk:
                d = "%s\n基准造型：%s" % (d, look_desc(vs.get(("造型", lk), "")))
        else:
            who, _, look = name.partition("·")
            d = person_desc((vs or {}).get(("人物", who), ""))
            d2 = look_desc(body if body is not None else (vs or {}).get(("造型", name), ""))
            d = ("%s\n本套造型：%s" % (d, d2)).strip()
        d = d.rstrip("。.；;，, \n") + "。头顶发式完整入画，不要裁掉发髻；全身配饰一律为剧中器物。"
        era = era_anchor(p)
        if era:
            d = "%s；%s" % (era, d)
        return tpl.replace("{人物描述}", d).strip()
    d = _plain(body if body is not None else (vs or {}).get(("场景" if kind == "场景" else "道具", name), ""))
    d = d.rstrip("。.；;，, ")
    era = era_anchor(p)
    if era and ("当代" not in era):
        d = "%s；%s" % (era, d)
    return (TPL_SCENE if kind == "场景" else TPL_PROP).replace("{描述}", d).strip()


# ---------- 路径与版本 ----------
def target(p, kind, name):
    """资产 -> (图片绝对路径, versions 里的类, versions 里的键, 相对项目根的文件名)"""
    if kind == "造型":
        who, _, look = name.partition("·")
        rel = "资产/人物/%s_%s.png" % (who, look)
    else:
        rel = "资产/%s/%s.png" % (kind, name)
    return pfile(p, rel.replace("/", os.sep)), kind, name, rel


def _sha1(fp):
    h = hashlib.sha1()
    with open(fp, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def bump(p, kind, key, rel):
    """把这次生成的图记进 versions.json，并把图复制一份到 资产/历史。"""
    vfp = pfile(p, "资产", "versions.json")
    try:
        d = json.load(open(vfp, encoding="utf-8"))
    except Exception:
        d = {}
    cur = d.setdefault(kind, {}).setdefault(key, {"current": "", "versions": []})
    n = len(cur.get("versions") or []) + 1
    v = "v%d" % n
    stem = os.path.splitext(os.path.basename(rel))[0]
    hist_rel = "资产/历史/%s/%s_%s.png" % (kind if kind != "造型" else "造型", stem, v)
    hist_fp = pfile(p, hist_rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(hist_fp), exist_ok=True)
    shutil.copyfile(pfile(p, rel.replace("/", os.sep)), hist_fp)
    cur["versions"] = (cur.get("versions") or []) + [
        {"v": v, "file": hist_rel, "sha1": _sha1(hist_fp), "at": time.strftime("%Y-%m-%d %H:%M:%S")}]
    cur["current"] = v
    tmp = vfp + ".tmp"
    os.makedirs(os.path.dirname(vfp), exist_ok=True)
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, vfp)
    return v


def existing(p, kind, name):
    return os.path.exists(target(p, kind, name)[0])


# ---------- 生成 ----------
def refs_for(p, kind, name):
    """造型拿同角色人物图锁脸；人物自己可以拿造型图（重出时更稳）；场景/道具不挂参考。"""
    if kind == "造型":
        who = name.partition("·")[0]
        fp = target(p, "人物", who)[0]
        return [fp] if os.path.exists(fp) else []
    return []


def eff_eps(p, name):
    """造型条目「生效：EP001–EP002」-> 资产索引能吃的「E01-E02」。"""
    body = vs_body(p).get(("造型", name), "")
    m = re.search(r"^生效[：:]\s*(.+)$", body, re.M)
    if not m:
        return ""
    nums = re.findall(r"EP0*(\d{1,3})", m.group(1))
    if not nums:
        return ""
    if len(nums) >= 2:
        return "E%02d-E%02d" % (int(nums[0]), int(nums[1]))
    return "E%02d" % int(nums[0])


def gen_one(p, kind, name, seed=0, log=print):
    fp, vkind, vkey, rel = target(p, kind, name)
    if kind == "造型" and "·" not in name:
        return {"ok": False, "name": name, "msg": "造型名要写成「角色·造型」"}
    body = vs_body(p).get((("人物" if kind == "人物" else kind), name), "")
    if not _plain(body) and kind != "造型":
        return {"ok": False, "name": name, "msg": "视觉设定里没有这条的描述"}
    if _plain(body).strip().startswith("（"):
        return {"ok": False, "name": name, "msg": "视觉设定还是占位描述，先写实这条再出图"}
    prompt = build_prompt(p, kind, name)
    refs = refs_for(p, kind, name)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    import frame_engine
    sd = seed or random.SystemRandom().randint(1, 2 ** 31 - 1)
    ok, msg, sec = frame_engine.generate(refs, prompt, fp, seed=sd, tag="资产_" + (name.replace("·", "_")),
                                        width=W, height=H, prefix="资产")
    if not ok:
        return {"ok": False, "name": name, "msg": msg, "sec": sec}
    v = bump(p, vkind, vkey, rel)
    if kind == "造型":
        import assets as A
        who, _, look = name.partition("·")
        A.add_look(p, "人物", who, look, file="%s_%s.png" % (who, look),
                   eps=eff_eps(p, name), desc=look_desc(body))
    log("  %s · %s → %s（%s，%.1fs）" % (kind, name, os.path.basename(fp), v, sec))
    return {"ok": True, "name": name, "file": rel, "version": v, "sec": sec, "seed": sd,
            "ref": bool(refs), "bytes": os.path.getsize(fp)}


def todo(p, kinds=None, force=False):
    """按视觉设定顺序列出要出的资产；force=True 连已有的也列。"""
    vs = vs_body(p)
    out = []
    order = {"人物": 0, "造型": 1, "场景": 2, "道具": 3}
    for (kind, name) in vs:
        if kinds and kind not in kinds:
            continue
        if force or not existing(p, kind, name):
            out.append((kind, name))
    out.sort(key=lambda x: order.get(x[0], 9))
    return out


def run_all(p, kinds=None, force=False, log=print):
    vs = vs_body(p)
    items = todo(p, kinds, force)
    total = len(items)
    log("资产图：需出 %d 张（%s）" % (total, "全部重出" if force else "只补缺图"))
    if not total:
        return 0
    okn = 0
    try:
        import worker as Wk
        Wk.prog(p, "ASSETS", stage="assets", total=total, done=0, cur="", plan=[])
    except Exception:
        Wk = None
    for i, (kind, name) in enumerate(items, 1):
        if Wk:
            Wk.prog(p, "ASSETS", stage="assets", total=total, done=okn, cur="%s·%s" % (kind, name),
                    pos="%d/%d" % (i, total))
        try:
            r = gen_one(p, kind, name, log=log)
        except Exception as e:
            r = {"ok": False, "name": name, "msg": "异常：%s" % e}
        if r.get("ok"):
            okn += 1
        else:
            log("  %s · %s 失败：%s" % (kind, name, r.get("msg")))
    if Wk:
        Wk.prog(p, "ASSETS", stage="done", total=total, done=okn)
    log("资产图结束：成功 %d / %d" % (okn, total))
    return okn


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else "project2"
    kind = sys.argv[2] if len(sys.argv) > 2 else "all"
    name = sys.argv[3] if len(sys.argv) > 3 else ""
    force = "--force" in sys.argv
    if kind == "all":
        kinds = None
        if name:
            kinds = [x for x in name.split(",") if x in KINDS] or None
        run_all(p, kinds, force)
        return
    if not name:
        print("用法: python asset_gen.py <项目> <人物|造型|场景|道具|all> [名字|类别,类别] [--force]")
        sys.exit(2)
    print(json.dumps(gen_one(p, kind, name), ensure_ascii=False))


if __name__ == "__main__":
    main()
