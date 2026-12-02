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


def build(ep_short, force=False):
    """ep_short: E01 -> EP001；无分镜时按剧本镜头描述兜底，标记 storyboard=false"""
    n = int(ep_short[1:])
    ep = "EP%03d" % n
    sc = parse_script(ep)
    bd = parse_board(ep)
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
            mzh = ""
            refs, looks, anchors = [], {}, [clip(x, 12) for x in re.split(r"[，；。：]", dsc) if x.strip()][:3]
            hand = (f"接 {prev_sid}（{clip(prev_end, 18)}）；本镜：{clip(dsc, 26)}。" if prev_end
                    else f"开场：{clip(dsc, 30)}。")
            sb = False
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
            "continuity_en": "",
            "hook": "",
            "looks": looks,
            "plan": "P01/F01",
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
