# -*- coding: utf-8 -*-
"""把 剧集/EPxxx/分镜.md 回填成工厂分集数据 镜头/首帧表_E0x.json

工厂字段（对齐 project1）：
name / len(帧) / sec / loc / refs / frame / motion / motion_en / line / vo
/ anchors / handoff / continuity_en / hook / looks / seed / plan
"""
import os, re, json, sys

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project2"
FPS = 24

# ---------- 剧本解析 ----------
SCENE_RE = re.compile(r"^##\s+(EP\d{3}-SC\d{3})\s*(内|外)\s*[·\.]\s*(.*?)\s*[·\.]\s*(.*)$")
SHOT_RE = re.compile(r"^\*\*\s*(S\d{2,3})\s*[｜|]\s*(.*?)\s*\*\*$")
DLG_RE = re.compile(r"^\[(心声|OS|VO|画外音|旁白)\]\s*(.+?)[：:]\s*(.*)$|^([^\s（(【\[]+?)(?:（[^）]*）)?[：:]\s*(.*)$")


def parse_script(ep):
    """返回 {S01: {...}, ...}，含场景、台词、心声"""
    txt = open(os.path.join(ROOT, "剧本", ep, "剧本.md"), encoding="utf-8").read()
    out, scene, cur = {}, None, None
    for ln in txt.splitlines():
        ln = ln.rstrip()
        m = SCENE_RE.match(ln)
        if m:
            scene = {"id": m.group(1), "ie": m.group(2), "place": m.group(3), "time": m.group(4)}
            continue
        m = SHOT_RE.match(ln)
        if m:
            sid = m.group(1)
            cur = {"id": sid, "desc": m.group(2), "scene": scene, "line": [], "vo": []}
            out[sid] = cur
            continue
        if not cur or not ln.strip():
            continue
        if ln.startswith(">"):
            continue
        m = re.match(r"^\[(心声|OS|VO|画外音|旁白)\]\s*(.*)$", ln)
        if m:
            body = m.group(2)
            if "：" in body or ":" in body:
                who, txt2 = re.split(r"[：:]", body, 1)
                cur["vo"].append(f"{who.strip()}（{m.group(1)}）：{txt2.strip()}")
            else:
                cur["vo"].append(body.strip())
            continue
        m = re.match(r"^([^\s：:（(]{1,12})(?:（[^）]*）)?[：:]\s*(.+)$", ln)
        if m:
            cur["line"].append(f"{m.group(1)}：{m.group(2).strip()}")
            continue
        if ln.startswith("（") and ln.endswith("）"):
            cur["vo"].append(ln[1:-1])
    return out


# ---------- 分镜解析 ----------
HEAD_RE = re.compile(r"^##\s+SHOT-(EP\d{3})-(\d{2,3})\s*·\s*(.+)$")


def parse_board(ep):
    p = os.path.join(ROOT, "剧集", ep, "分镜.md")
    if not os.path.exists(p):
        return {}
    rows, cur = {}, None
    for ln in open(p, encoding="utf-8").read().splitlines():
        m = HEAD_RE.match(ln)
        if m:
            cur = {"name": f"{m.group(1)}_S{m.group(2)}", "title": m.group(3), "f": {}, "kf": ""}
            rows[cur["name"]] = cur
            continue
        if ln.startswith("## ") and not HEAD_RE.match(ln):
            cur = None
            continue
        if cur is None:
            continue
        if ln.startswith("### 首帧提示词"):
            cur["inKf"] = True
            continue
        if ln.startswith("### "):
            cur["inKf"] = False
            continue
        if cur.get("inKf") and ln.startswith(">"):
            cur["kf"] = (cur["kf"] + " " + ln.lstrip("> ").strip()).strip()
            continue
        m = re.match(r"^-\s*([^：]+)：(.*)$", ln)
        if m:
            cur["f"][m.group(1).strip()] = m.group(2).strip()
    return rows


# ---------- 运镜英译（有限集） ----------
MOTION_EN = [
    ("固定", "Static camera, no movement."),
    ("急推", "Fast push-in."),
    ("缓推", "Slow push-in."),
    ("缓拉", "Slow pull-back."),
    ("后拉", "Pull-back."),
    ("横移", "Lateral truck."),
    ("跟拍", "Follow shot."),
    ("下摇", "Tilt down."),
    ("升起", "Pedestal up."),
    ("环绕", "Slow arc."),
]


def motion_en(zh):
    for k, v in MOTION_EN:
        if zh.startswith(k) or k in zh[:6]:
            extra = ""
            if "手持" in zh:
                extra = " Handheld drift."
            return v + extra
    return "Static camera."


ASSET_RE = re.compile(r"(人物|造型|地点|道具)「([^」]+)」")

SHOT_EN = [("大特写", "extreme close-up"), ("特写", "close-up"), ("近景", "close shot"),
           ("中景", "medium shot"), ("全景", "wide shot"), ("大全景", "extreme wide shot")]
ANGLE_EN = [("俯拍", "high angle"), ("仰拍", "low angle"), ("跟拍", "tracking shot"),
            ("贴地", "ground-level camera")]
FALLBACK = ("9:16 vertical, %s, cinematic realism, cold desaturated palette, fine film grain, "
            "practical light. %s")

# 剧本场景名 -> 视觉设定 地点条目
PLACE_MAP = {
    "贡院门口": "贡院门口", "贡院": "贡院门口", "梦境": "梦境·贡院",
    "乱葬岗土坑": "乱葬岗土坑", "乱葬岗": "城外乱坟（陈父坟）",
    "驿道": "驿亭", "驿亭": "驿亭",
    "清河县城门": "清河县城门", "城中街市": "城中街市", "清河县街道": "清河县街道",
    "县衙门口": "县衙门口", "县衙大堂": "县衙前堂",
    "清河县衙后堂": "县衙二堂", "县衙后堂": "县衙二堂",
    "周德海书房": "县衙书房", "县衙客房": "县衙东厢客房", "县衙东厢客房": "县衙东厢客房",
    "县衙大牢": "县衙大牢", "县衙证物房": "县衙证物房", "县衙外": "县衙门口",
    "县衙回廊": "县衙回廊", "县衙庭院": "县衙庭院",
    "客栈雅间": "清河客栈", "清河县茶馆": "清河茶馆",
    "宫墙": "宫墙夹道", "太后宫殿": "太后宫殿",
    "大殿": "金銮大殿", "大殿侧门": "金銮大殿",
    "回京马车": "回京马车", "马车": "马车（车厢）",
}

# 人物条目 + 别名（顺序即 refs 顺序）
CAST = [("陈知白", ["陈知白", "知白"]),
        ("沈照夜", ["沈照夜", "照夜", "沈姑娘", "沈医女"]),
        ("周德海", ["周德海", "周县令", "周大人"]),
        ("李大人（李崇）", ["李大人", "李崇"]),
        ("太后", ["太后"]),
        ("摄政王", ["摄政王", "王叔"]),
        ("赵文远", ["赵文远"]),
        ("陈母", ["陈母", "疯婆子"]),
        ("陈父", ["陈父"])]

PROPS = [("半块玉", ["半块玉", "那块玉", "白玉", "龙纹", "断口"]),
         ("夹带纸条", ["纸条", "那张纸"]),
         ("兵部铜牌", ["铜牌"]),
         ("拓片", ["拓片"]),
         ("木牌", ["木牌"]),
         ("旧布鞋", ["布鞋"]),
         ("圣旨（黄绫）", ["圣旨", "密旨", "黄绫"]),
         ("钦差服（玄色蟒袍）", ["蟒袍", "钦差服"]),
         ("银票", ["银票"]),
         ("账册", ["账册", "账本"]),
         ("通缉画像", ["画像"]),
         ("匕首", ["匕首"]),
         ("路引", ["路引"]),
         ("漆盒", ["漆盒"]),
         ("科考试卷", ["试卷", "那卷纸", "一卷纸"]),
         ("团扇", ["团扇"]),
         ("包袱", ["包袱"]),
         ("长剑", ["长剑", "剑柄", "剑尖", "剑锋", "一把剑", "剑身"]),
         ("酒坛", ["酒坛"]),
         ("酒壶", ["酒壶", "一壶酒"]),
         ("红榜", ["红榜", "榜文"])]

CHAR_EN = {"陈知白": "Chen Zhibai", "沈照夜": "Shen Zhaoye", "周德海": "Zhou Dehai",
           "李大人（李崇）": "Li Chong", "太后": "the Empress Dowager", "摄政王": "the Regent",
           "赵文远": "Zhao Wenyuan", "陈母": "Chen's mother", "陈父": "Chen's father"}


def vs_titles():
    p = os.path.join(ROOT, "项目设定", "视觉设定.md")
    out = set()
    for ln in open(p, encoding="utf-8"):
        m = re.match(r"^##\s+(人物|造型|地点|道具)\s*·\s*(.+?)\s*$", ln)
        if m:
            out.add((m.group(1), m.group(2)))
    return out


def _eps_of(spec):
    """'EP001–EP002' / 'EP027、EP029–EP030' -> {1,2,27,29,30}"""
    out = set()
    for a, b in re.findall(r"EP(\d{3})(?:\s*[–\-~—]\s*EP?(\d{3}))?", spec):
        a = int(a)
        b = int(b) if b else a
        out.update(range(a, b + 1))
    return out


_WARD = {}


def vs_wardrobes():
    """解析视觉设定： (人物, 造型) -> 生效集集合"""
    if _WARD:
        return _WARD
    p = os.path.join(ROOT, "项目设定", "视觉设定.md")
    cur = None
    for ln in open(p, encoding="utf-8"):
        m = re.match(r"^##\s+造型\s*·\s*(.+?)·\s*(.+?)\s*$", ln)
        if m:
            cur = (m.group(1).strip(), m.group(2).strip())
            _WARD.setdefault(cur, set())
            continue
        if re.match(r"^##\s+", ln):
            cur = None
            continue
        if cur:
            mm = re.match(r"^生效[：:]\s*(.+)$", ln.strip())
            if mm:
                _WARD[cur] |= _eps_of(mm.group(1))
    return _WARD


# 文本线索 -> 造型名（同一人物命中多个区间时用于消歧）
WARD_KW = [("龙袍", "明黄龙袍"), ("明黄", "明黄龙袍"), ("太子常服", "太子常服"),
           ("蟒袍", "钦差蟒袍"), ("钦差服", "钦差蟒袍"), ("青衫", "青衫书生"),
           ("素色常服", "素色常服"), ("素衣", "素衣医女"), ("窄袖", "暗卫窄袖"),
           ("暗卫", "暗卫窄袖"), ("宫装", "宫装"), ("软巾", "逃命软巾"),
           ("囚服", "囚服"), ("绯袍", "绯袍"), ("朝服", "朝服"), ("甲胄", "蟒袍")]


def wardrobe(epn, who, text):
    """按视觉设定的「生效：EP…」区间定造型；多命中时用文本线索消歧"""
    W = vs_wardrobes()
    short = who.split("（")[0]
    cand = [(s, eps) for (w, s), eps in W.items() if w in (who, short) and eps]
    if not cand:
        return ""
    hit = [(s, eps) for s, eps in cand if epn in eps]
    if len(hit) == 1:
        return hit[0][0]
    pool = hit or cand
    names = [s for s, _ in pool]
    for kw, s in WARD_KW:
        if kw in text and s in names:
            return s
    if hit:
        return hit[0][0]
    return min(pool, key=lambda c: min(abs(epn - e) for e in c[1]))[0]


def infer_cast(s, scn, epn, VST):
    # 出场判定只看画面描述 + 说话人；台词/旁白正文里提到名字不算出场
    desc = s["desc"]
    for a, b in (("陈父坟", "坟"), ("陈父的坟", "坟"), ("我爹的坟", "坟"),
                 ("太后那半", "另一半"), ("太后懿旨", "旨意"), ("太后旨意", "旨意"),
                 ("太后宫殿", "宫殿")):
        desc = desc.replace(a, b)
    text = desc
    chars = set()
    for canon, aliases in CAST:
        d2 = desc
        for a in aliases:  # "太后的兵马""摄政王的军阵"属所属物，不算人物出场
            d2 = re.sub(re.escape(a) + r"的", "", d2)
        if any(a in d2 for a in aliases):
            chars.add(canon)
    if epn == 29 and "书生" in desc:  # EP029 茶馆里的"青衫书生"就是陈知白（尚未亮明身份）
        chars.add("陈知白")
    lines = list(s["line"])
    for blk in s["vo"]:
        lines += [x for x in re.split(r"\s{2,}", blk) if x.strip()]
    for ln in lines:
        sp = re.split(r"[：:]", ln, maxsplit=1)[0].strip()
        sp = re.sub(r"[（(].*?[）)]", "", sp).strip()
        for canon, aliases in CAST:
            if sp == canon or sp in aliases:
                chars.add(canon)
    place = PLACE_MAP.get(scn["place"], "")
    if not place or ("地点", place) not in VST:
        place = scn["place"] if ("地点", scn["place"]) in VST else ""
    props = [nm for nm, kws in PROPS if any(k in text for k in kws) and ("道具", nm) in VST]
    refs = [c for c, _ in CAST if c in chars]
    if place:
        refs.append(place)
    refs += props[:2]
    looks = {}
    for c in refs:
        if c in CHAR_EN:
            w = wardrobe(epn, c, text)
            short = c.split("（")[0]
            if w and (("造型", c + "·" + w) in VST or ("造型", short + "·" + w) in VST):
                looks[c] = w
    return refs, looks


def fallback_motion(raw, sen):
    """兜底运镜：按动作动词 + 景别给可执行的机位描述"""
    if any(k in raw for k in ("追", "冲", "跑", "扑", "抢", "摔")):
        return "手持跟拍，轻微晃动"
    if any(k in raw for k in ("转身", "起身", "退", "跪下", "走")):
        return "横移跟拍，保持人物在中轴"
    if sen in ("extreme close-up", "close-up"):
        return "固定机位，极缓推近"
    if sen == "close shot":
        return "固定机位，轻微呼吸感"
    if sen in ("wide shot", "extreme wide shot"):
        return "缓拉远，带出空间关系"
    return "固定机位，稳定构图"


def build(ep_short, force=False):
    """ep_short: E01 -> EP001；无分镜时按剧本镜头描述兜底，标记 storyboard=false"""
    n = int(ep_short[1:])
    ep = "EP%03d" % n
    sc = parse_script(ep)
    bd = parse_board(ep)
    VST = vs_titles()
    shots = []
    prev_end, prev_sid = "", ""
    order = sorted(sc.keys(), key=lambda s: int(s[1:]))

    def clip(s, n=14):
        s = (s or "").strip()
        return s if len(s) <= n else s[:n]

    for sid in order:
        s = sc[sid]
        key = f"{ep}_{sid}"
        b = bd.get(key)
        scn = s["scene"]
        loc = f"{scn['ie']} · {scn['place']} · {scn['time']}"
        if b:
            f = b["f"]
            cast = f.get("出场设定", "").split("；画外：")[0]   # 画外不入画，不进参考图
            looks, refs = {}, []
            for kind, nm in ASSET_RE.findall(cast):
                if kind == "造型" and "·" in nm:
                    who, wear = nm.split("·", 1)
                    looks[who] = wear
                if kind in ("人物", "地点", "道具") and nm not in refs:
                    refs.append(nm)
            # 分镜漏写地点时按场头补一个场景参考，避免整镜没有空间锚
            if not any(("地点", r) in VST for r in refs):
                pl = PLACE_MAP.get(scn["place"], "")
                if not pl or ("地点", pl) not in VST:
                    pl = scn["place"] if ("地点", scn["place"]) in VST else ""
                if pl:
                    refs.append(pl)
            starts = re.split(r"[，；。]", f.get("起点", ""))
            ends = re.split(r"[，；。]", f.get("终点", ""))
            anchors = [clip(x) for x in starts[:2] if x.strip()]
            if ends and ends[0].strip() and clip(ends[0]) not in anchors:
                anchors.append(clip(ends[0]))
            hand = (f"接 {prev_sid}：{prev_end}；本镜起点：{f.get('起点','')}。" if prev_end else
                    f"开场：{f.get('起点','')}。")
            frame = b["kf"]
            mzh = f.get("运镜", "")
            sb = True
        else:
            # 兜底：剧本镜头描述 + 统一画风，供控制台先看到全 30 集
            raw = s["desc"]
            sen = next((v for k, v in SHOT_EN if raw.startswith(k)), "medium shot")
            ang = next((v for k, v in ANGLE_EN if k in raw[:6]), "")
            dsc = re.sub(r"^(大特写|特写|近景|中景|全景|大全景|跟拍|俯拍)[：:]\s*", "", raw)
            frame = FALLBACK % (sen + (", " + ang if ang else ""), dsc)
            mzh = fallback_motion(raw, sen)
            anchors = [clip(x, 12) for x in re.split(r"[，；。：]", dsc) if x.strip()][:3]
            hand = (f"接 {prev_sid}（{clip(prev_end, 18)}）；本镜：{clip(dsc, 26)}。" if prev_end
                    else f"开场：{clip(dsc, 30)}。")
            sb = False
            refs, looks = infer_cast(s, scn, n, VST)
        if sb and not looks:
            # 分镜只写了局部/背影、没点造型的镜，按出场人物补默认造型，保持与项目1 同构
            txt = s["desc"] + " " + " ".join(s["line"])
            for c_ in refs:
                if c_ not in CHAR_EN:
                    continue
                w = wardrobe(n, c_, txt)
                short = c_.split("（")[0]
                if w and (("造型", c_ + "·" + w) in VST or ("造型", short + "·" + w) in VST):
                    looks[c_] = w
        # 兜底补齐项目1 同款字段
        idx = int(sid[1:])
        cast_en = ", ".join(CHAR_EN[c] for c in refs if c in CHAR_EN)
        cont = ("Continuity: same location, light and wardrobe as the previous shot"
                + ("; positions and props carried over (%s)." % cast_en if cast_en else "."))
        shots.append({
            "name": key,
            "len": 192,
            "sec": f"SC{scn['id'][-3:]}",
            "loc": loc,
            "refs": refs,
            "frame": frame,
            "motion": mzh,
            "motion_en": motion_en(mzh),
            "line": "  ".join(s["line"]),
            "vo": "  ".join(s["vo"]),
            "anchors": anchors[:3],
            "handoff": hand,
            "continuity_en": cont,
            "hook": "",
            "looks": looks,
            "seed": 2026120000 + n * 100 + idx,
            "plan": ["P01/F01", "P02/F02", "P03/F03"][idx % 3],
            "storyboard": sb,
        })
        prev_sid = sid
        prev_end = (b["f"].get("终点", "") if b else s["desc"])
    # 集末钩子：优先取剧本末尾 `> 钩子：`
    hook = ""
    stxt = open(os.path.join(ROOT, "剧本", ep, "剧本.md"), encoding="utf-8").read()
    m = re.search(r"^>\s*钩子[：:]\s*(.+)$", stxt, re.M)
    if m:
        hook = m.group(1).strip()
    if shots and hook:
        shots[-1]["hook"] = hook
    first = sc[order[0]]["scene"]
    n_sb = sum(1 for x in shots if x["storyboard"])
    data = {
        "ep": ep_short,
        "version": "v4",
        "storyboard_done": n_sb == len(shots),
        "storyboard_shots": n_sb,
        "note": ("正式分镜回填" if n_sb == len(shots) else
                 ("部分分镜（%d/%d），其余按剧本镜头描述占位，待出分镜后覆盖" % (n_sb, len(shots)))),
        "scene": first["place"],
        "shots": shots,
    }
    out = os.path.join(ROOT, "镜头", f"首帧表_{ep_short}.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(data, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return len(shots), n_sb


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args:
        eps = args
    else:
        eps = ["E%02d" % i for i in range(1, 31)]
    for e in eps:
        t, sb = build(e)
        print(e, t, "镜（分镜 %d）" % sb)
