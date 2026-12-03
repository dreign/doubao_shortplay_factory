# -*- coding: utf-8 -*-
import json
c = json.load(open("recipes.json", encoding="utf-8"))
for k in ("comfy", "comfy_input", "comfy_output", "ffmpeg"):
    print(k, "=", c.get(k))
print("recipes:", list((c.get("recipes") or {}).keys()))
print("gate:", c.get("gate"))
v = c.get("voices") or {}
print("voices:", len(v), "个 ->", list(v)[:12])
