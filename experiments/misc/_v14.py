# -*- coding: utf-8 -*-
import json
d = json.load(open("方案注册表.json", encoding="utf-8"))
print("顶层:", list(d.keys()))
for k, v in d.items():
    if isinstance(v, list):
        print("\n[%s] %d 条" % (k, len(v)))
        for x in v[:14]:
            if isinstance(x, dict):
                print("   ", {kk: str(vv)[:28] for kk, vv in list(x.items())[:6]})
    elif isinstance(v, dict):
        print("\n[%s] 键 %d 个: %s" % (k, len(v), list(v)[:12]))
        for kk, vv in list(v.items())[:3]:
            print("   ", kk, "->", str(vv)[:160])
    else:
        print(k, "=", str(v)[:100])
