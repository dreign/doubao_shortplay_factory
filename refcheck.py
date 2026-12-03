# -*- coding: utf-8 -*-
"""分镜资产解析校验（lint 前移）+ 群演卡。

为什么单独一层：
- worker.frame_ref_files 解析不到 refs 名字时是 continue，静默丢掉，图就这么错了；
- refs 里常写「陈知白·钦差蟒袍」这种造型全名，assets.resolve_file 只按本名查，整条丢；
- 群演（守卒/百姓/甲士）本来就不在资产库，写得再清楚也进不了参考图。

本模块给三样东西：
  resolve_ref()  名字 -> 资产文件 / 群演卡 / 造型缺失 / 不存在（四态，不再静默）
  audit()        全剧扫描，产出「未解析名字 + 出现镜数」报告（json + md）
  preflight()    单镜/整集生成前的阻塞式校验

群演卡不是三视图，是一张结构化文字卡：项目/资产/群演.json
  {"cards": {"守卒": {"look": "青灰短褐、束发包巾", "face": "面部不清，侧后景",
                      "count": 5, "note": "城门岗哨，腰挎朴刀", "eps": ["E01","E03"]}}}
"""
import glob
import json
import os
import re
import time

import assets as A

GC_NOTE = ("群演卡：不进参考图，编译成文字约束。look=服饰，face=面部处理，"
           "count=默认人数，note=补充（身份/器物），eps=出现集")
KINDS = ("人物", "场景", "道具")
SCENE_HINT = ("府", "殿", "院", "街", "城", "门", "场", "屋", "房", "楼", "阁", "营", "牢",
              "岗", "廊", "厅", "桥", "巷", "庙", "寺", "村", "田", "坟", "山", "河", "祠", "堂")
PROP_HINT = ("刀", "剑", "枪", "弓", "书", "箱", "杖", "印", "符", "灯", "烛", "案", "桌",
             "椅", "杯", "壶", "碗", "盘", "扇", "伞", "旗", "幡", "榜", "卷", "册", "匣",
             "锁", "链", "镣", "枷", "药", "囊", "车", "马", "轿", "船", "炉", "钟", "磬",
             "旨", "画像", "路引", "银票", "账册")
# 服饰词：refs 里出现这些，几乎都是把「造型」当资产名写，不是缺资产
WEAR_HINT = ("服", "袍", "衫", "衣", "甲", "胄", "裙", "冠", "帽", "巾", "靴", "裳", "蟒", "龙袍", "官服")
# 群演词：只在正文里出现，refs 根本不写；不建卡就是每次随机一张脸
CROWD_WORDS = ("守卒", "甲士", "衙役", "差役", "百姓", "众人", "路人", "侍从", "侍女", "婢女",
               "家丁", "随从", "兵士", "亲卫", "宫人", "太监", "宫女", "伙计", "小二", "宾客",
               "考生", "举子", "囚犯", "死囚", "乞儿", "流民", "商贩", "护卫", "轿夫", "马夫",
               "围观者", "人群", "众官", "群臣", "侍立", "两侧")
# 景别：特写/大特写里只有一只手、一件袍角，没有人物参考是正常的，不该报错
SIZE_CLOSE = ("大特写", "特写", "近景", "extreme close", "close-up", "close shot", "微距")
SIZE_FAR = ("大全景", "全景", "中景", "wide shot", "medium shot", "远景")
# 文字载体：人名可能只作为「画面里的字」出现（红榜、圣旨、告示、书信…），
# 这时人并不在画面内，不该按「人物裸奔」算。古装剧全靠这一条压误报。
# 强载体：这个词一出现，基本就说明镜头在拍「字」，人不在画内。
TEXT_STRONG = ("圣旨", "诏书", "告示", "匾额", "名册", "名录", "文书", "卷宗", "案卷",
               "令牌", "腰牌", "牌位", "碑文", "碑帖", "条陈", "题本", "奏折", "折子",
               "路引", "银票", "账册", "字条", "纸条", "名单", "榜文", "皇榜", "金榜",
               "红榜", "榜单", "告身", "敕书", "邸报", "通缉", "私印", "官印", "毛笔")
# 弱载体：可能是「榜下站着」这种方位用法，必须同时有书写动作才算。
TEXT_WEAK = ("榜", "贴", "契", "墨字", "题名", "手书", "字", "信")
WRITE_VERB = ("写", "书", "题", "刻", "印", "钤", "署", "注", "标", "落款", "墨", "钞", "划")
# 集体词：远景里人名常指「兵马/军阵/仪仗」这类整体，不是某一张脸
COLLECTIVE = ("兵马", "军阵", "队伍", "仪仗", "车驾", "銮驾", "人马", "车马", "队列",
              "人群", "众人", "众官", "群臣", "街市", "长街", "两旁", "两侧")
SENT_END = "。；;！!？?\n"


def _sentence_at(body, pos):
    """取 pos 所在的那一句，避免把上一句的「红榜」算到下一句的人名头上。"""
    a = max([body.rfind(c, 0, pos) for c in SENT_END] + [-1]) + 1
    ends = [i for i in (body.find(c, pos) for c in SENT_END) if i >= 0]
    return body[a:(min(ends) if ends else len(body))]


def _name_in_text(body, name, win=20):
    """这个名字在正文里的每一次出现，是否都落在「画面文字」的语境里。

    只看同一句内的词：强载体单独出现即可；弱载体（榜/字/信）必须配上书写动作，
    否则「陈知白站在榜下抬头看」也会被当成文字，把真裸奔放过去。
    """
    i = body.find(name)
    if i < 0:
        return False
    while i >= 0:
        sent = _sentence_at(body, i)
        strong = any(w in sent for w in TEXT_STRONG)
        weak = any(w in sent for w in TEXT_WEAK) and any(v in sent for v in WRITE_VERB)
        if not (strong or weak):
            return False
        i = body.find(name, i + 1)
    return True


def _named_only_as_text(body, names):
    """正文点到的名字，是不是全都只作画面文字（一处不满足就不豁免）。"""
    names = [n for n in (names or []) if n]
    return bool(names) and all(_name_in_text(body, n) for n in names)


# ---------------- 群演卡 ----------------

def gc_path(p):
    return os.path.join(A.proj_dir(p), "资产", "群演.json")


def gc_load(p):
    fp = gc_path(p)
    if os.path.exists(fp):
        try:
            d = json.load(open(fp, encoding="utf-8"))
            d.setdefault("cards", {})
            return d
        except Exception:
            pass
    return {"_note": GC_NOTE, "cards": {}}


def gc_save(p, d):
    fp = gc_path(p)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    if os.path.exists(fp):
        import shutil
        shutil.copy2(fp, fp + ".bak_" + time.strftime("%Y%m%d_%H%M%S"))
    json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def gc_names(p):
    d = gc_load(p)
    out = set((d.get("cards") or {}))
    for nm, c in (d.get("cards") or {}).items():
        for a in (c.get("aliases") or []):
            if str(a).strip():
                out.add(str(a).strip())
    return out


def gc_get(p, name):
    """按卡名或别名取卡。别名是为了让「人群/两侧/围观者」共用一张背景群演卡。"""
    name = str(name or "").strip()
    cards = gc_load(p).get("cards") or {}
    if name in cards:
        return cards[name]
    for nm, c in cards.items():
        if name in [str(a).strip() for a in (c.get("aliases") or [])]:
            return dict(c, name=nm)
    return None


def gc_line(p, name):
    """一张卡 -> 一句画面约束。没有这张卡返回 ''。"""
    c = gc_get(p, name)
    if not c:
        return ""
    disp = c.get("name") or str(name).strip()
    bits = []
    if c.get("look"):
        bits.append(str(c["look"]).strip("。 "))
    if c.get("note"):
        bits.append(str(c["note"]).strip("。 "))
    if c.get("face"):
        bits.append("面部处理：" + str(c["face"]).strip("。 "))
    n = c.get("count")
    if n:
        bits.append("%s 人左右" % n)
    return "%s：%s" % (disp, "，".join(b for b in bits if b)) if bits else ""


def gc_lines(p, names):
    """多个名字（含别名）-> 去重后的句子列表。同一张卡被多个别名命中只出一次。"""
    out, seen = [], set()
    for nm in names or []:
        c = gc_get(p, nm)
        if not c:
            continue
        key = c.get("name") or str(nm).strip()
        if key in seen:
            continue
        seen.add(key)
        ln = gc_line(p, key)
        if ln:
            out.append(ln)
    return out


def gc_upsert(p, name, **kw):
    name = str(name or "").strip()
    if not name:
        raise ValueError("名字不能为空")
    d = gc_load(p)
    cards = d.setdefault("cards", {})
    c = cards.setdefault(name, {})
    for k in ("look", "face", "note"):
        if k in kw and kw[k] is not None:
            c[k] = str(kw[k]).strip()
    if "count" in kw and kw["count"] is not None:
        try:
            c["count"] = int(kw["count"])
        except Exception:
            c["count"] = 0
    if "eps" in kw and kw["eps"] is not None:
        v = kw["eps"]
        c["eps"] = [x.strip() for x in (v if isinstance(v, list) else re.split(r"[,，、\s]", str(v))) if x.strip()]
    if "aliases" in kw and kw["aliases"] is not None:
        v = kw["aliases"]
        c["aliases"] = [x.strip() for x in (v if isinstance(v, list) else re.split(r"[,，、\s]", str(v))) if x.strip()]
    c.setdefault("at", time.strftime("%Y-%m-%d %H:%M:%S"))
    gc_save(p, d)
    return c


def gc_delete(p, name):
    d = gc_load(p)
    d.get("cards", {}).pop(str(name or "").strip(), None)
    gc_save(p, d)


# ---------------- 名字解析（四态） ----------------

def resolve_ref(p, nm, ep=None, shot=None):
    """(status, info)；status ∈ asset / groupcast / look_missing / None

    refs 里三种写法都要认：
      陈知白                 本名
      陈知白（陈大人）        带别名
      陈知白·钦差蟒袍         造型全名（原逻辑会整条丢）
    """
    s = str(nm or "").strip()
    if not s:
        return None, {}
    if "·" in s:
        base, _, look = s.partition("·")
        base = A.base_name(base)
        idx = A.load_index(p)
        for kind in KINDS:
            entry = (idx.get(kind) or {}).get(base)
            if not entry:
                continue
            for l in entry.get("looks") or []:
                if look in (l.get("id"), l.get("name"), (l.get("file") or "")[:-4]):
                    fp = os.path.join(A.proj_dir(p), "资产", kind, l.get("file") or "")
                    if os.path.exists(fp):
                        return "asset", {"kind": kind, "file": fp, "look": look}
            # 角色在、造型名对不上：这一镜会退回默认服装，属于要修的错误
            return "look_missing", {"kind": kind, "look": look, "base": base}
    for kind in KINDS:
        try:
            fp = A.resolve_file(p, kind, s, ep, shot)
        except Exception:
            fp = ""
        if fp:
            return "asset", {"kind": kind, "file": fp}
    # 造型名兜底：refs 里只写了「明黄龙袍」这种造型名，全库唯一就认到那个角色的那一套。
    # 只在唯一时生效，两个角色都有同名造型时宁可报错也不猜。
    idx = A.load_index(p)
    hits = []
    for kind in KINDS:
        for who, e in (idx.get(kind) or {}).items():
            for l in e.get("looks") or []:
                if s in (l.get("id"), l.get("name")):
                    fp = os.path.join(A.proj_dir(p), "资产", kind, l.get("file") or "")
                    if os.path.exists(fp):
                        hits.append((kind, who, l, fp))
    if len(hits) == 1:
        kind, who, l, fp = hits[0]
        return "asset", {"kind": kind, "file": fp, "look": l.get("id"), "inferred": who}
    if s in gc_names(p):
        return "groupcast", {"kind": "群演"}
    return None, {}


def guess_kind(name):
    n = str(name or "")
    if any(w in n for w in WEAR_HINT):
        return "造型"
    if any(w in n for w in SCENE_HINT):
        return "场景"
    if any(w in n for w in PROP_HINT):
        return "道具"
    return "人物"


def suggest(name, kind):
    n = str(name or "")
    if kind == "造型":
        return ("这是服装/造型名，不是角色名：refs 里删掉，改在镜头 looks 指定「角色·造型」，"
                "或直接写成「陈知白·玄色蟒袍」这种全名")
    if kind == "场景":
        return "确认是否已出场景空镜；没有就建场景资产，或在分镜里挂分场标题让场景自动补齐"
    if kind == "道具":
        return "道具当人物用会毁构图。补一张道具图，或从 refs 里摘掉、只写在 frame 正文里"
    if re.search(r"卒|兵|士|卫|仆|婢|百姓|众人|路人|侍|衙役|差役|婆子|小厮|家丁|随从|掌柜|小二", n):
        return "群演：建群演卡（服饰+面部处理+人数），不要当主角立资产"
    if re.search(r"大人|公子|小姐|夫人|老爷|将军|太监|嬷嬷", n):
        return "疑似角色称谓写法不统一：核对资产库本名，refs 里改成同一写法"
    return "确认是漏建资产还是名字写错；两者都不改就会静默丢参考图"


# ---------------- 全剧扫描 ----------------

def _ep_of(path):
    m = re.search(r"首帧表_(E\d+)\.json$", os.path.basename(path))
    return m.group(1) if m else ""


def all_shots(p, eps=None):
    """[(ep, shot)]，首帧表全量。"""
    out = []
    for fp in sorted(glob.glob(os.path.join(A.proj_dir(p), "镜头", "首帧表_*.json"))):
        ep = _ep_of(fp)
        if not ep or (eps and ep not in eps):
            continue
        try:
            d = json.load(open(fp, encoding="utf-8"))
        except Exception:
            continue
        for s in d.get("shots") or []:
            out.append((ep, s))
    return out


def audit(p, eps=None, write=True):
    """全剧 refs 解析扫描。返回报告 dict，同时落 状态/refs校验.json + .md"""
    rows, shots_n, ref_n = {}, 0, 0
    look_miss = []
    crowd = {}
    bare_shots = []
    bare_text = []          # 人名只作画面文字 / 远景集体，不拦，只供核对
    bare_empty = []
    waived_bare = 0
    gc_shots = 0
    gc_kinds = set()
    inferred = {}
    # 人物名单取本项目的资产索引键。不能用 A._names(p,"人物")：那个函数对"人物"
    # 读的是全局 声音设定.json（一直是项目1 的音色表），换项目后名单是别人的角色，
    # 「正文点名了角色却没挂参考图」这一档永远匹配不到，bare_shots 恒为 0。
    pn = [n for n in (A.load_index(p).get("人物") or {}) if n]
    gcn = gc_names(p)
    for ep, s in all_shots(p, eps):
        shots_n += 1
        refs = [str(x).strip() for x in (s.get("refs") or []) if str(x).strip()]
        ref_n += len(refs)
        body = (s.get("frame") or "") + (s.get("motion") or "")
        hit_cast = [w for w in CROWD_WORDS if w in body and w in gcn]
        if hit_cast:
            gc_shots += 1
            gc_kinds.update(hit_cast)
        for w in CROWD_WORDS:
            if w not in body:
                continue
            c = crowd.setdefault(w, {"word": w, "shots": 0, "eps": [], "has_card": w in gcn})
            c["shots"] += 1
            if ep not in c["eps"]:
                c["eps"].append(ep)
        # 先把本镜 refs 全解析一遍：只有知道「这镜还有没有别的可用人物」，
        # 才能判断某个名字丢掉是「少一张图」还是「整镜人物裸奔」
        parsed = [(nm, ) + resolve_ref(p, nm, ep, s) for nm in refs]
        person_ok = [nm for nm, st, info in parsed if st == "asset" and info.get("kind") == "人物"]
        cast_ok = [nm for nm, st, info in parsed if st == "groupcast"]
        bare = not person_ok and not cast_ok
        if bare and refs:
            bl = ((s.get("frame") or "") + (s.get("motion") or ""))
            is_close = any(w in bl for w in SIZE_CLOSE) and not any(w in bl for w in SIZE_FAR)
            named = [n for n in pn if n and n in bl]
            crowd_hit = [w for w in CROWD_WORDS if w in bl]
            is_far = any(w in bl for w in SIZE_FAR)
            if named:
                # 先排两种「人名在、人不在」的情况，免得把红榜、远景军阵误判成裸奔
                if _named_only_as_text(bl, named):
                    bare_text.append({"ep": ep, "shot": s.get("name") or "", "refs": refs,
                                      "named": named[:4], "kind": "文字",
                                      "why": "「%s」只出现在画面文字里（榜单/告示/书信等），人不在画内"
                                             % "、".join(named[:3]),
                                      "frag": bl[:50]})
                elif is_far and (crowd_hit or any(w in bl for w in COLLECTIVE)):
                    bare_text.append({"ep": ep, "shot": s.get("name") or "", "refs": refs,
                                      "named": named[:4], "kind": "远景",
                                      "why": "远景，「%s」指兵马/人群整体，挂人物参考反而会把人放大"
                                             % "、".join(named[:3]),
                                      "frag": bl[:50]})
                else:
                    # 正文点名了具体角色、却一张人物参考图都没挂上：最严重
                    bare_shots.append({"ep": ep, "shot": s.get("name") or "", "refs": refs,
                                       "named": named[:4], "crowd": crowd_hit[:4],
                                       "why": "正文写了 %s 却没有参考图" % "、".join(named),
                                       "frag": bl[:50]})
            elif hit_cast:
                waived_bare += 1          # 纯群戏镜，群演卡已经给了服饰与人数约束
            elif crowd_hit:
                bare_shots.append({"ep": ep, "shot": s.get("name") or "", "refs": refs,
                                   "named": [], "crowd": crowd_hit[:4],
                                   "why": "有群体「%s」但没有人物参考，也没群演卡" % "、".join(crowd_hit[:3]),
                                   "frag": bl[:50]})
            elif not is_close:
                # 大景别、既没角色名也没群体：多半是空镜开场，只提示不强拦
                bare_empty.append({"ep": ep, "shot": s.get("name") or "", "refs": refs, "frag": bl[:50]})
            else:
                waived_bare += 1
        for nm, st, info in parsed:
            r = rows.setdefault(nm, {"name": nm, "shots": [], "eps": [], "status": "", "kind": "",
                                     "samples": [], "critical": False})
            key = [ep, s.get("name") or ""]
            if key not in r["shots"]:
                r["shots"].append(key)
            if ep not in r["eps"]:
                r["eps"].append(ep)
            rank = {None: 3, "look_missing": 2, "groupcast": 1, "asset": 0}
            if not r["status"] or rank.get(st, 3) >= rank.get(r["status"], 0):
                r["status"] = st
                r["kind"] = info.get("kind") or guess_kind(nm)
            if st is None:
                if bare:
                    r["critical"] = True
                if len(r["samples"]) < 3:
                    frag = ((s.get("frame") or "") + (s.get("motion") or ""))[:60]
                    r["samples"].append({"ep": ep, "shot": s.get("name"), "frag": frag})
            elif st == "asset" and info.get("inferred"):
                # refs 只写了造型名，被唯一认领：不拦，但要让人知道是猜的
                k = "%s → %s·%s" % (nm, info["inferred"], info.get("look") or "")
                inferred.setdefault(k, []).append([ep, s.get("name") or ""])
        # looks 显式指定但索引里没有的造型
        for who, look in (s.get("looks") or {}).items():
            st, info = resolve_ref(p, "%s·%s" % (who, look), ep, s)
            if st != "asset":
                look_miss.append({"ep": ep, "shot": s.get("name"), "who": who, "look": look})

    unresolved = sorted([r for r in rows.values() if r["status"] is None],
                        key=lambda r: -len(r["shots"]))
    missing_look = sorted([r for r in rows.values() if r["status"] == "look_missing"],
                          key=lambda r: -len(r["shots"]))
    cast_used = sorted([r for r in rows.values() if r["status"] == "groupcast"],
                       key=lambda r: -len(r["shots"]))
    for r in unresolved + missing_look:
        r["suggest"] = suggest(r["name"], r["kind"])
        r["eps"] = sorted(r["eps"])
    for r in cast_used:
        r["eps"] = sorted(r["eps"])
    crowd_list = sorted([c for c in crowd.values() if not c["has_card"]], key=lambda c: -c["shots"])
    crowd_ok = sorted([c for c in crowd.values() if c["has_card"]], key=lambda c: -c["shots"])
    for c in crowd_list + crowd_ok:
        c["eps"] = sorted(c["eps"])
    rep = {
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "p": p, "shots": shots_n, "refs": ref_n, "unique": len(rows),
        "unresolved": unresolved, "missing_look": missing_look,
        "groupcast_used": cast_used, "look_miss_shots": look_miss,
        "crowd_uncovered": crowd_list, "crowd_covered": crowd_ok,
        "bare_shots": bare_shots, "bare_text": bare_text, "bare_empty": bare_empty,
        "bare_waived": waived_bare,
        "groupcast_shots": gc_shots, "groupcast_kinds": sorted(gc_kinds),
        "inferred": [{"name": k.split(" → ")[0], "to": k.split(" → ")[1],
                      "shots": len(v), "eps": sorted({x[0] for x in v})} for k, v in inferred.items()],
        "critical": sorted([r["name"] for r in rows.values() if r.get("critical")]),
        "ok": not unresolved and not look_miss and not missing_look and not bare_shots,
    }
    if write:
        d = os.path.join(A.proj_dir(p), "状态")
        os.makedirs(d, exist_ok=True)
        json.dump(rep, open(os.path.join(d, "refs校验.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        open(os.path.join(d, "refs校验.md"), "w", encoding="utf-8").write(audit_md(rep))
    return rep


def audit_md(rep):
    L = ["# refs 解析校验 · %s" % rep["p"], "",
         "%s ｜ %d 镜 ｜ %d 条 refs ｜ %d 个唯一名" % (rep["at"], rep["shots"], rep["refs"], rep["unique"]), ""]
    L.append("**未解析 %d 个名字（%d 镜受影响）｜ 造型缺失 %d 个 ｜ 群演卡覆盖 %d 镜 ｜ 正文群演未建卡 %d 个 ｜ 人物裸奔镜 %d**"
             % (len(rep["unresolved"]), sum(len(r["shots"]) for r in rep["unresolved"]),
                len(rep["missing_look"]), rep.get("groupcast_shots", 0), len(rep["crowd_uncovered"]),
                len(rep["bare_shots"])))
    L.append("")
    if rep.get("inferred"):
        L += ["## 自动认领（refs 只写了造型名，按全库唯一认到角色）", "",
              "不是错误，但这些名字最好改写成「角色·造型」，免得以后有第二个人穿同一套。", "",
              "| 原名 | 认领为 | 镜数 | 集 |", "|---|---|---|---|"]
        for x in rep["inferred"]:
            L.append("| %s | %s | %d | %s |" % (x["name"], x["to"], x["shots"], "、".join(x["eps"][:8])))
        L.append("")
    if rep["bare_shots"]:
        L += ["## 〇、人物裸奔镜（有人物却拿不到人物参考，长相只能靠文字碰运气）", "",
              "另排除 %d 个物件特写、%d 个无人物大景（空镜开场等，见 json 的 bare_empty）。"
              % (rep.get("bare_waived", 0), len(rep.get("bare_empty") or [])), "",
              "| 集 | 镜 | refs | 为什么算问题 | 画面摘要 |", "|---|---|---|---|---|"]
        for x in rep["bare_shots"]:
            L.append("| %s | %s | %s | %s | %s |" % (x["ep"], x["shot"], "、".join(x["refs"]) or "（空）",
                                                   x.get("why", ""), (x["frag"] or "").replace("|", "/")))
        L.append("")
    if rep.get("bare_text"):
        L += ["## 〇·一、人名在、人不在（不拦，核对一遍即可）", "",
              "两类：一是人名只作画面文字（红榜、告示、书信里的字）；二是远景里指兵马人群整体。",
              "这类镜挂人物参考没有意义，反而会把人放大到画面中心。", "",
              "| 集 | 镜 | 类型 | 正文里的人名 | 豁免理由 | 画面摘要 |", "|---|---|---|---|---|---|"]
        for x in rep["bare_text"]:
            L.append("| %s | %s | %s | %s | %s | %s |" % (
                x["ep"], x["shot"], x.get("kind", ""), "、".join(x.get("named") or []),
                x.get("why", ""), (x.get("frag") or "").replace("|", "/")))
        L.append("")
    if rep["crowd_uncovered"]:
        L += ["## 零、正文里出现、但没有群演卡的群体（最容易出错的临时演员）", "",
              "refs 里根本不会写它们，全靠在正文里描述；不建卡就是每一镜随机一张脸。", "",
              "| 群演词 | 镜数 | 集 |", "|---|---|---|"]
        for c in rep["crowd_uncovered"]:
            L.append("| %s | %d | %s |" % (c["word"], c["shots"],
                                          "、".join(c["eps"][:8]) + ("…" if len(c["eps"]) > 8 else "")))
        L.append("")
    if rep["unresolved"]:
        L += ["## 一、解析不到的名字（按出现镜数排序）", "",
              "| 名字 | 猜类 | 镜数 | 集 | 处理建议 |", "|---|---|---|---|---|"]
        for r in rep["unresolved"]:
            L.append("| %s | %s | %d | %s | %s |" % (r["name"], r["kind"], len(r["shots"]),
                                                   "、".join(r["eps"][:8]) + ("…" if len(r["eps"]) > 8 else ""),
                                                   r.get("suggest", "")))
        L.append("")
    if rep["missing_look"]:
        L += ["## 二、造型名对不上（角色在、这一套没有）", "", "| 名字 | 镜数 | 集 |", "|---|---|---|"]
        for r in rep["missing_look"]:
            L.append("| %s | %d | %s |" % (r["name"], len(r["shots"]), "、".join(r["eps"][:8])))
        L.append("")
    if rep["look_miss_shots"]:
        L += ["## 三、镜头 looks 指定的造型找不到", "", "| 集 | 镜 | 人物 | 造型 |", "|---|---|---|---|"]
        for x in rep["look_miss_shots"][:60]:
            L.append("| %s | %s | %s | %s |" % (x["ep"], x["shot"], x["who"], x["look"]))
        L.append("")
    if rep["groupcast_used"]:
        L += ["## 四、已在用群演卡", "", "| 名字 | 镜数 | 集 |", "|---|---|---|"]
        for r in rep["groupcast_used"]:
            L.append("| %s | %d | %s |" % (r["name"], len(r["shots"]), "、".join(r["eps"][:10])))
        L.append("")
    if rep["crowd_covered"]:
        L += ["## 五、正文群演已建卡", "", "、".join("%s(%d镜)" % (c["word"], c["shots"])
                                                for c in rep["crowd_covered"]), ""]
    if not rep["unresolved"] and not rep["missing_look"] and not rep["look_miss_shots"]:
        L.append("全部 refs 都能解析，可以放心生成。")
    return "\n".join(L) + "\n"


# ---------------- 生成前阻塞 ----------------

def preflight(p, ep=None, only=None, mode="frame"):
    """生成前的硬校验。返回 {ok, blocks[], warns[], checked}
    blocks 一律带 shot/name/why，前端直接列给人看。"""
    blocks, warns = [], []
    shots = all_shots(p, [ep] if ep and ep != "ALL" else None)
    if ep and ep != "ALL":
        shots = [(e, s) for e, s in shots if e == ep]
    n = 0
    for e, s in shots:
        nm_shot = s.get("name") or ""
        if only and nm_shot not in only:
            continue
        n += 1
        for nm in (s.get("refs") or []):
            nm = str(nm).strip()
            if not nm:
                continue
            st, info = resolve_ref(p, nm, e, s)
            if st is None:
                blocks.append({"ep": e, "shot": nm_shot, "name": nm,
                               "why": "资产库和群演卡里都没有「%s」，这一镜会静默丢参考图" % nm,
                               "fix": "建资产 / 建群演卡 / 改 refs 写法"})
            elif st == "look_missing":
                blocks.append({"ep": e, "shot": nm_shot, "name": nm,
                               "why": "造型「%s」在「%s」名下不存在，会退回默认服装" % (info.get("look"), info.get("base")),
                               "fix": "核对造型 id，或在资产库里补这一套"})
        for who, look in (s.get("looks") or {}).items():
            st, info = resolve_ref(p, "%s·%s" % (who, look), e, s)
            if st is None:
                blocks.append({"ep": e, "shot": nm_shot, "name": "%s·%s" % (who, look),
                               "why": "镜头 looks 指定的角色/造型在资产库里没有", "fix": "改 looks 或补资产"})
            elif st == "look_missing":
                blocks.append({"ep": e, "shot": nm_shot, "name": "%s·%s" % (who, look),
                               "why": "镜头 looks 指定的这套造型不存在，会退回默认服装", "fix": "核对造型 id"})
        # 有台词却没配音，不拦（配音可后置），只提醒
        if (s.get("line") or "").strip() and not s.get("vo"):
            warns.append({"ep": e, "shot": nm_shot, "why": "有台词但 vo 未开，出片会静音口型"})
    return {"ok": not blocks, "blocks": blocks, "warns": warns, "checked": n,
            "ep": ep or "ALL", "mode": mode}


if __name__ == "__main__":
    import sys
    pp = sys.argv[1] if len(sys.argv) > 1 else "project2"
    r = audit(pp)
    print(audit_md(r))
