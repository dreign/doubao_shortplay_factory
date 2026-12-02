# -*- coding: utf-8 -*-
"""分镜自检：字段齐全、场景覆盖、出场设定条目是否存在于《视觉设定.md》"""
import os, re, sys, json

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project2"
VS = os.path.join(ROOT, "项目设定", "视觉设定.md")

REQ = ["来源", "时长", "目的", "景别/机位", "运镜", "起点", "动作", "终点",
       "输入参考图", "出场设定", "声音"]
HEAD = re.compile(r"^##\s+SHOT-([A-Z0-9-]+)\s*·\s*(.+)$")
SCENE = re.compile(r"^##\s+(EP\d{3}-SC\d{3})\s*(内|外)\s*[·\.]\s*(.*?)\s*[·\.]\s*(.*)$")


def assets():
    names = set()
    for line in open(VS, encoding="utf-8"):
        m = re.match(r"^##\s+(人物|造型|地点|道具)\s*·\s*(.+?)\s*$", line)
        if m:
            names.add((m.group(1), m.group(2)))
    return names


def check(ep, bad_only=True):
    d = os.path.join(ROOT, "剧集", ep)
    sp = os.path.join(d, "分镜.md")
    scr = os.path.join(ROOT, "剧本", ep, "剧本.md")
    if not os.path.exists(sp):
        return {"ep": ep, "err": "无分镜.md"}
    txt = open(sp, encoding="utf-8").read()
    lines = txt.splitlines()
    shots, cur, probs = [], None, []
    for ln in lines:
        m = HEAD.match(ln)
        if m:
            cur = {"id": m.group(1), "name": m.group(2), "fields": {}, "has_kf": False}
            shots.append(cur)
            continue
        if ln.startswith("## "):
            cur = None
            continue
        if cur is None:
            continue
        if ln.startswith("### 首帧提示词"):
            cur["has_kf"] = True
        km = re.match(r"^-\s*([^：]+)：(.*)$", ln)
        if km:
            cur["fields"][km.group(1).strip()] = km.group(2).strip()

    A = assets()
    scenes_in_script = set(SCENE.match(l).group(1) for l in open(scr, encoding="utf-8").read().splitlines() if SCENE.match(l))
    used = set()
    for s in shots:
        for f in REQ:
            if f not in s["fields"] or not s["fields"][f]:
                probs.append(f"{s['id']} 缺 {f}")
        if not s["has_kf"]:
            probs.append(f"{s['id']} 无首帧提示词")
        src = s["fields"].get("来源", "")
        m = re.match(r"^(EP\d{3}-SC\d{3})", src)
        if not m:
            probs.append(f"{s['id']} 来源未以场景 ID 开头")
        else:
            used.add(m.group(1))
        for kind, name in re.findall(r"(人物|造型|地点|道具)「([^」]+)」", s["fields"].get("出场设定", "")):
            if (kind, name) not in A:
                probs.append(f"{s['id']} 引用不存在条目 {kind}「{name}」")
        dur = s["fields"].get("时长", "")
        if not re.match(r"^\d+\s*秒$", dur):
            probs.append(f"{s['id']} 时长格式 {dur!r}")

    miss = sorted(scenes_in_script - used)
    total_sec = sum(int(re.match(r"(\d+)", s["fields"].get("时长", "0")).group(1)) for s in shots if re.match(r"(\d+)", s["fields"].get("时长", "")))
    return {"ep": ep, "shots": len(shots), "sec": total_sec,
            "kf": sum(1 for s in shots if s["has_kf"]),
            "miss_scenes": miss, "probs": probs}


if __name__ == "__main__":
    eps = sys.argv[1:] or ["EP001"]
    allp = 0
    for ep in eps:
        r = check(ep)
        if "err" in r:
            print(f"[{ep}] {r['err']}")
            continue
        print(f"[{ep}] {r['shots']} 镜 / {r['sec']} 秒 / 首帧 {r['kf']} / 未覆盖场景 {r['miss_scenes'] or '无'} / 问题 {len(r['probs'])}")
        for p in r["probs"][:20]:
            print("   -", p)
        allp += len(r["probs"])
    print("TOTAL 问题", allp)
