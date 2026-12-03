# -*- coding: utf-8 -*-
"""anchors 按句子取，不按逗号取。

旧写法 parts = split(r"[，；。]") 会把"近景，85mm，平视，浅景深。"切成四段，
anchors=parts[1:4] 于是拿到"85mm、平视、浅景深"，接戏段就成了机位复读。
改成：按句号断句，丢掉第一句（景别/机位），取接下来的两句（主体、背景）。
"""
import json
import os
import re

P = "project2"
ROOT = os.path.join(r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂", "projects", P)
EPS = ["E04", "E05", "E06", "E07", "E08", "E09"]


def anchors_of(frame):
    sents = [x.strip(" 。，") for x in re.split(r"。", frame or "") if x.strip(" 。，")]
    body = sents[1:] if len(sents) > 1 else sents
    body = [x for x in body if "画框" not in x and "前景有一道" not in x]
    out = []
    for x in body[:2]:
        out.append(x if len(x) <= 30 else x[:29] + "…")
    return out


for ep in EPS:
    fp = os.path.join(ROOT, "镜头", "首帧表_%s.json" % ep)
    d = json.load(open(fp, encoding="utf-8"))
    prev = ""
    for s in d["shots"]:
        s["anchors"] = anchors_of(s["frame"])
        first = s["anchors"][0] if s["anchors"] else "同一机位"
        s["handoff"] = ("接 %s（同一场景、同一束光，陈设位置延续）；本镜起点：%s。" % (prev, first)
                        if prev else ("开场：%s。" % first))
        prev = s["name"]
    json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(ep, "->", d["shots"][0]["handoff"][:60])
print("done")