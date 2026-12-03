# -*- coding: utf-8 -*-
"""给预告段打 mixed 标记：这段不设默认造型，逐镜 looks 说了算。"""
import assets as A

P = "project2"
st = A.load_stages(P)
for s in st["stages"]:
    if s["id"] == "P6":
        s["mixed"] = True
        s["cue"] = "跨所有阶段，逐镜 looks 指定；不给默认造型"
A.save_stages(P, st)
print([(x["id"], x["eps"], x.get("mixed")) for x in st["stages"]])
