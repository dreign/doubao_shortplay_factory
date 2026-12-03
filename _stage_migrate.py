# -*- coding: utf-8 -*-
"""阶段化造型迁移（project2）
把「按集区间写 eps」改成「阶段表给默认 + 单集例外留 eps」。

- 多集区间（如 E03-E24）→ 清空 eps，改由 阶段表.cast 表达，并在 look.stages 记归属
- 单集区间（如 E28 龙袍、E19 下狱、E22 逃命）→ 原样保留，仍是精确例外
- 镜头级 shot.looks 一律不动（它比阶段更精确）

只跑一次；重复跑是幂等的（已清空的不再动）。
"""
import json
import sys

import assets as A

P = "project2"

STAGES = {
    "_note": ("阶段=连续集段，一段一套造型。改造型只改 cast 里那几行，不用逐集翻 eps。"
              "单集例外写 look.eps 或镜头 looks，不另立阶段。"),
    "stages": [
        {"id": "P1", "name": "书生蒙冤", "eps": "E01-E02", "cue": "青衫、书箱、布鞋"},
        {"id": "P2", "name": "假钦差",   "eps": "E03-E24", "cue": "玄色蟒袍、乌纱、玉带"},
        {"id": "P3", "name": "身份揭晓", "eps": "E25-E26", "cue": "太子常服／入宫换装"},
        {"id": "P4", "name": "回京查案", "eps": "E27-E29", "cue": "素色常服"},
        {"id": "P5", "name": "终局",     "eps": "E30-E31", "cue": "素色常服；E31 为预告，逐镜 looks 指定"},
    ],
    "cast": {
        "陈知白": {"P1": "青衫书生", "P2": "钦差蟒袍", "P3": "太子常服", "P4": "素色常服", "P5": "素色常服"},
        "沈照夜": {"P2": "素衣医女", "P3": "暗卫窄袖", "P4": "宫装", "P5": "暗卫窄袖"},
        "周德海": {"P2": "青袍县令", "P5": "青袍县令"},
        "李大人": {"P2": "绯袍"},
        "摄政王": {"P2": "蟒袍", "P3": "朝服", "P5": "甲胄"},
        "太后":   {"P3": "朝服"},
        "赵文远": {"P1": "驿丞皂衣"},
        "陈父":   {"P2": "粗布短褐"},
        "陈母":   {"P2": "囚服"},
    },
    "overrides": [
        {"who": "陈知白", "eps": "E28", "look": "明黄龙袍", "why": "朝堂对峙，单集换龙袍"},
        {"who": "李大人", "eps": "E19", "look": "绯袍下狱", "why": "下狱换囚服"},
        {"who": "周德海", "eps": "E22", "look": "逃命软巾", "why": "出逃，衣冠不整"},
    ],
}

# 哪些 look 的 eps 要被阶段接管（多集区间的那批）
TAKEOVER = {
    ("人物", "陈知白", "青衫书生"), ("人物", "陈知白", "钦差蟒袍"),
    ("人物", "陈知白", "太子常服"), ("人物", "陈知白", "素色常服"),
    ("人物", "沈照夜", "素衣医女"), ("人物", "沈照夜", "暗卫窄袖"), ("人物", "沈照夜", "宫装"),
    ("人物", "周德海", "青袍县令"), ("人物", "李大人", "绯袍"),
    ("人物", "摄政王", "朝服"),
}


def stage_ids_for(eps_list):
    """look 的旧 eps -> 它覆盖哪些阶段。"""
    st = A.load_stages(P)
    out = []
    for s in st.get("stages") or []:
        if any(A.ep_hit(eps_list, e) for e in _eps_of(s.get("eps"))):
            out.append(s["id"])
    return out


def _eps_of(spec):
    """把 'E03-E24' 展开成逐集（够用即可，最多 40 集）。"""
    out = []
    for part in str(spec or "").split(","):
        part = part.strip()
        m = __import__("re").match(r"(E\d+)\s*[-–~]\s*(E\d+)", part)
        if m:
            a, b = int(m.group(1)[1:]), int(m.group(2)[1:])
            out += ["E%02d" % i for i in range(a, b + 1)]
        elif part:
            out.append(part)
    return out


def main():
    A.save_stages(P, STAGES)
    idx = A.load_index(P)
    changed, kept = [], []
    for kind, name, lid in sorted(TAKEOVER):
        entry = (idx.get(kind) or {}).get(name) or {}
        for l in entry.get("looks") or []:
            if l.get("id") != lid:
                continue
            old = list(l.get("eps") or [])
            l["stages"] = stage_ids_for(old) if old else l.get("stages") or []
            l["eps"] = []
            l["_migrated"] = "阶段化：原 eps %s" % (",".join(old) or "-")
            changed.append((name, lid, ",".join(old), l["stages"]))
    for kind in A.KINDS:
        for name, entry in (idx.get(kind) or {}).items():
            for l in entry.get("looks") or []:
                if l.get("eps") and (kind, name, l.get("id")) not in TAKEOVER:
                    kept.append((name, l.get("id"), ",".join(l["eps"])))
    A.save_index(P, idx)
    print("阶段表 ->", A.stage_path(P))
    print("\n被阶段接管（eps 已清空）:")
    for r in changed:
        print("  %-6s %-8s 原 %-10s -> %s" % r)
    print("\n保留为单集例外:")
    for r in kept:
        print("  %-6s %-8s %s" % r)


if __name__ == "__main__":
    main()
