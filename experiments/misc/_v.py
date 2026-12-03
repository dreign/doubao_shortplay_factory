# -*- coding: utf-8 -*-
import json
d=json.load(open("projects/project2/资产/资产索引.json",encoding="utf-8"))
print("顶层键:", list(d.keys()))
for kind in ("人物","场景","道具"):
    print("\n=====",kind,"=====")
    for nm,e in (d.get(kind) or {}).items():
        looks=e.get("looks") or []
        if len(looks)<=1: continue
        print(nm,"default=",e.get("default"))
        for l in looks:
            print("   %-8s eps=%-16s %s" % (l.get("id"), ",".join(l.get("eps") or []) or "-", l.get("file")))
