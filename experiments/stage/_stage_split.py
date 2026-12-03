# -*- coding: utf-8 -*-
"""把 E31 预告从「终局」里拆出来：预告是混剪，任何阶段默认都会给错，
必须逐镜 looks。拆出来后无阶段可依，最多退回定妆底图，不会冒充某一段。"""
import assets as A

P = "project2"
st = A.load_stages(P)
for s in st["stages"]:
    if s["id"] == "P5":
        s["eps"] = "E30"
        s["cue"] = "素色常服"
st["stages"].append({"id": "P6", "name": "预告（混剪）", "eps": "E31",
                     "cue": "跨所有阶段，必须逐镜 looks 指定；不给默认造型"})
A.save_stages(P, st)
print([(x["id"], x["eps"], x["name"]) for x in st["stages"]])
