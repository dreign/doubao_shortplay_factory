# -*- coding: utf-8 -*-
"""资产索引：人物/场景/道具都能分造型、分版本、分剧集区间。
- 索引文件 projects/<p>/资产/资产索引.json，首次使用自动扫描建库（不覆盖人工写的 desc/eps）
- 出帧/出片按「镜头显式指定 > 该集区间的造型 > 默认图」解析参考图
- 同一角色不同时期（婚前/婚后/病号服/婚纱）就是同一条目下的多个 look
CLI：
  python assets.py project1                 # 扫描并补齐索引，打印清单
  python assets.py project1 --add 人物 苏念念 睡袍 --file 苏念念_睡袍.png --eps E05
  python assets.py project1 --eps E05       # 列出该集实际会用的每角色造型
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = ("人物", "场景", "道具")
BASE_IDS = ("定妆底图", "base", "default", "日", "默认")


def proj_dir(p):
    return os.path.join(HERE, "projects", p)


def base_name(name):
    """refs 里常写成「李大人（李崇）」「城外乱坟（陈父坟）」这种带别名的形式，
    索引只按本名登记；查表前把括号部分去掉，否则整条参考图会静默丢失。"""
    s = str(name or "").strip()
    n = re.sub(r"[（(][^）)]*[）)]", "", s).strip()
    return n or s


def index_path(p):
    return os.path.join(proj_dir(p), "资产", "资产索引.json")


def stage_path(p):
    return os.path.join(proj_dir(p), "项目设定", "阶段表.json")


def load_stages(p):
    """阶段表：{stages:[{id,name,eps,cue}], cast:{角色:{阶段id:造型id}}, overrides:[...]}
    没有这张表就返回空结构，pick_look 自动退回旧的按集区间逻辑。"""
    fp = stage_path(p)
    if os.path.exists(fp):
        try:
            d = json.load(open(fp, encoding="utf-8"))
            d.setdefault("stages", [])
            d.setdefault("cast", {})
            return d
        except Exception:
            pass
    return {"stages": [], "cast": {}}


def save_stages(p, d):
    fp = stage_path(p)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    if os.path.exists(fp):
        import shutil, time
        shutil.copy2(fp, fp + ".bak_" + time.strftime("%Y%m%d_%H%M%S"))
    json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def stage_of(p, ep, stages=None):
    """集 -> 阶段 id；没有阶段表或不覆盖返回 ''。"""
    if not ep:
        return ""
    for s in ((stages or load_stages(p)).get("stages") or []):
        if ep_hit(s.get("eps"), ep):
            return s.get("id") or ""
    return ""


def _names(p, kind):
    if kind == "人物":
        fp = os.path.join(HERE, "声音设定.json")
        try:
            ch = json.load(open(fp, encoding="utf-8")).get("characters") or {}
            return [k for k in ch if not k.startswith("_")]
        except Exception:
            return []
    d = os.path.join(proj_dir(p), "资产", kind)
    names = []
    for f in glob.glob(os.path.join(d, "*.png")):
        nm = os.path.basename(f)[:-4]
        names.append(nm.split("_")[0])
    return sorted(set(names))


def load_index(p):
    fp = index_path(p)
    if os.path.exists(fp):
        try:
            return json.load(open(fp, encoding="utf-8"))
        except Exception:
            pass
    return {"_note": "人物/场景/道具造型索引；looks 的 eps 支持 *、E03、E03-E05",
            "人物": {}, "场景": {}, "道具": {}}


def save_index(p, idx):
    fp = index_path(p)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    if os.path.exists(fp):
        import shutil, time
        shutil.copy2(fp, fp + ".bak_" + time.strftime("%Y%m%d_%H%M%S"))
    json.dump(idx, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def scan(p, write=True):
    """把资产目录里的图片按「名字_造型」拆进索引；已有条目（eps/desc）保留。"""
    idx = load_index(p)
    for kind in KINDS:
        idx.setdefault(kind, {})
        for nm in _names(p, kind):
            entry = idx[kind].setdefault(nm, {"default": "", "looks": []})
            d = os.path.join(proj_dir(p), "资产", kind)
            for f in sorted(glob.glob(os.path.join(d, nm + "_*.png")) + glob.glob(os.path.join(d, nm + ".png"))):
                base = os.path.basename(f)
                stem = base[:-4]
                if stem == nm:
                    vid, label = "base", "默认"
                elif stem.startswith(nm + "_"):
                    vid = stem[len(nm) + 1:]
                    label = vid
                else:
                    continue
                looks = entry.setdefault("looks", [])
                if not any(l.get("file") == base for l in looks):
                    looks.append({"id": vid, "name": label, "file": base,
                                  "eps": ["*"] if vid in BASE_IDS or not entry.get("default") else [],
                                  "desc": ""})
                if not entry.get("default"):
                    entry["default"] = base
    if write:
        save_index(p, idx)
    return idx


def ep_hit(spec, ep):
    if not spec:
        return False
    if isinstance(spec, str):
        spec = [x.strip() for x in re.split(r"[,，、]", spec) if x.strip()]
    for s in spec:
        if s == "*" or s == ep:
            return True
        m = re.match(r"(E\d+)\s*[-–~]\s*(E\d+)", s)
        if m and m.group(1) <= ep <= m.group(2):
            return True
    return False


def _resolve_name(idx, kind, name):
    """refs 名 -> 索引里的实际 key。
    1) 道具库里真有「钦差服（玄色蟒袍）.png」这种名字自带括号的条目，无脑去括号会把它查丢；
    2) 但「李大人（李崇）」又确实该归到「李大人」名下（造型按集区间挂在那边）。
    所以：两个写法都在索引里时，谁的「非默认造型」多就用谁；一样多再用原名。"""
    nm = str(name or "").strip()
    ent = idx.get(kind) or {}
    nm2 = base_name(nm)
    cands = [x for x in dict.fromkeys([nm, nm2]) if x in ent]
    if not cands:
        return nm2

    def n_looks(c):
        e = ent.get(c) or {}
        return sum(1 for l in (e.get("looks") or []) if l.get("file") != e.get("default"))

    return sorted(cands, key=lambda c: (-n_looks(c), cands.index(c)))[0]


def _span(spec):
    """区间覆盖多少集（用于判断「谁更精确」）。字符串和列表都要能吃。"""
    if isinstance(spec, str):
        spec = [x.strip() for x in re.split(r"[,，、]", spec) if x.strip()]
    n = 0
    for part in (spec or []):
        part = str(part).strip()
        m = re.match(r"(E\d+)\s*[-–~]\s*(E\d+)", part)
        if m:
            n += max(0, int(m.group(2)[1:]) - int(m.group(1)[1:]) + 1)
        elif part:
            n += 1
    return n


def pick_look(p, kind, name, ep=None, shot=None):
    """选出这一镜实际该用的造型条目；没有则返回 None。
    优先级：镜头 looks 指定 > **比阶段更窄的** look.eps（单集例外）> 阶段表 cast > 默认图。

    为什么 eps 要「更窄」才覆盖：沈照夜暗卫窄袖写着 E01-E26 兜底，比 P2 整段还宽；
    如果宽区间也优先，阶段默认永远轮不到，医女在 E05 就会被暗卫顶掉。
    E28 龙袍（1 集）比 P4（3 集）窄，仍然能准确覆盖——这才是例外该有的样子。
    """
    idx = load_index(p)
    name = _resolve_name(idx, kind, name)
    entry = (idx.get(kind) or {}).get(name) or {}
    looks = entry.get("looks") or []
    want = (shot or {}).get("looks", {}).get(name) if isinstance((shot or {}).get("looks"), dict) else None
    if want:
        for l in looks:
            if want in (l.get("id"), l.get("name"), l.get("file"), (l.get("file") or "")[:-4]):
                return l
    if ep:
        hits = [l for l in looks
                if l.get("eps") and ep_hit(l["eps"], ep)
                and (l.get("file") != entry.get("default") or l.get("alias_default"))]
        stage = None
        if kind == "人物":
            sts = load_stages(p)
            sid = stage_of(p, ep, sts)
            if sid:
                stage = next((x for x in sts.get("stages") or [] if x.get("id") == sid), None)
        if hits:
            if not stage:
                return sorted(hits, key=lambda l: _span(l["eps"]))[0]
            # 只有比阶段更窄的 eps 才算「精确例外」
            narrow = [l for l in hits if _span(l["eps"]) < _span([stage.get("eps")])]
            if narrow:
                return sorted(narrow, key=lambda l: _span(l["eps"]))[0]
        if stage:
            cast = (load_stages(p).get("cast") or {}).get(name) or {}
            lid = cast.get(stage["id"])
            if lid:
                for l in looks:
                    if lid in (l.get("id"), l.get("name"), (l.get("file") or "")[:-4]):
                        return l
    d = entry.get("default")
    pick = next((l for l in looks if l.get("file") == d and not l.get("alias_default")), None) or \
           next((l for l in looks if l.get("id") in BASE_IDS), None) or \
           (looks[0] if len(looks) == 1 else None)
    return pick


def resolve_file(p, kind, name, ep=None, shot=None):
    """名字 -> 实际图片路径；找不到返回 ''。"""
    idx = load_index(p)
    name = _resolve_name(idx, kind, name)
    entry = (idx.get(kind) or {}).get(name) or {}
    try:
        pick = pick_look(p, kind, name, ep, shot)
    except Exception:
        pick = None
    if pick:
        fp = os.path.join(proj_dir(p), "资产", kind, pick["file"])
        if os.path.exists(fp):
            return fp
    # 造型图还没生成/上传：退回该条目的默认图，别让这个角色整镜丢参考
    d = entry.get("default")
    if d:
        fp2 = os.path.join(proj_dir(p), "资产", kind, d)
        if os.path.exists(fp2):
            return fp2
    for l in (entry.get("looks") or []):
        fp2 = os.path.join(proj_dir(p), "资产", kind, l.get("file") or "")
        if l.get("file") and os.path.exists(fp2):
            return fp2
    return ""


def look_label(p, kind, name, ep=None, shot=None):
    """这一镜该显示的角色造型名（如"灰色卫衣"），默认/底图返回 ''。"""
    l = pick_look(p, kind, name, ep, shot)
    if not l:
        return ""
    fid = l.get("id") or ""
    idx = load_index(p)
    nm = _resolve_name(idx, kind, name)
    return "" if fid in BASE_IDS or (l.get("file") == (load_index(p).get(kind, {}).get(nm, {}) or {}).get("default") and not l.get("alias_default")) else (l.get("name") or fid)


def look_desc(p, kind, name, ep=None, shot=None):
    """该镜实际用的造型描述（人工填的 desc 优先），没有返回 ''。"""
    idx = load_index(p)
    entry = (idx.get(kind) or {}).get(_resolve_name(idx, kind, name)) or {}
    l = pick_look(p, kind, name, ep, shot)
    if not l:
        return ""
    fp = os.path.join(proj_dir(p), "资产", kind, l.get("file") or "")
    if not os.path.exists(fp):
        return ""
    if l.get("file") == entry.get("default") and not l.get("alias_default"):
        return ""
    return (l.get("desc") or "").strip()


def add_look(p, kind, name, look_id, file=None, eps="", desc=""):
    idx = load_index(p)
    entry = idx.setdefault(kind, {}).setdefault(name, {"default": "", "looks": []})
    looks = entry.setdefault("looks", [])
    file = file or "%s_%s.png" % (name, look_id)
    for l in looks:
        if l.get("id") == look_id or l.get("file") == file:
            l.update({"eps": [x for x in re.split(r"[,，、]", eps) if x] or l.get("eps"),
                      "desc": desc or l.get("desc")})
            break
    else:
        looks.append({"id": look_id, "name": look_id, "file": file,
                      "eps": [x for x in re.split(r"[,，、]", eps) if x], "desc": desc})
    save_index(p, idx)
    return file


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else "project1"
    if "--add" in sys.argv:
        i = sys.argv.index("--add")
        kind, name, look_id = sys.argv[i + 1:i + 4]
        kv = {sys.argv[j].lstrip("-"): sys.argv[j + 1] for j in range(len(sys.argv) - 1)
              if sys.argv[j].startswith("--") and sys.argv[j] not in ("--add",)}
        print("已写入", add_look(p, kind, name, look_id, kv.get("file"), kv.get("eps", ""), kv.get("desc", "")))
        return
    idx = scan(p)
    total = 0
    for kind in KINDS:
        for nm, e in (idx.get(kind) or {}).items():
            looks = e.get("looks") or []
            total += len(looks)
            if len(looks) > 1:
                print("%s/%s：默认 %s；变体 %s" % (
                    kind, nm, e.get("default"),
                    "、".join("%s(%s)" % (l["id"], ",".join(l.get("eps") or []) or "-")
                              for l in looks if l.get("file") != e.get("default"))))
    print("索引条目 %d 条 look -> %s" % (total, index_path(p)))


if __name__ == "__main__":
    main()
