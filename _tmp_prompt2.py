# -*- coding: utf-8 -*-
import importlib, worker as W
t = W.prompt_pair("project2","E09","EP009_S01")["frame_auto"]
i = t.find("群演（没有参考图")
print(t[i:i+520])
print("...")
print("背景人群出现次数:", t.count("背景人群：只保留人形轮廓"))
