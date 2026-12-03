# -*- coding: utf-8 -*-
"""迁移前基线：所有 (集,镜,角色) 当前解析到的造型，落盘做回归对比。"""
import json,glob,re
import assets as A
PEOPLE=set((A.load_index("project2").get("人物") or {}).keys())
base={}
for f in sorted(glob.glob("projects/project2/镜头/首帧表_E*.json")):
    if "_bak_" in f: continue
    ep=re.search(r"(E\d+)\.json",f).group(1)
    for s in json.load(open(f,encoding="utf-8")).get("shots",[]):
        for who in (s.get("refs") or []):
            who=str(who).strip()
            if who not in PEOPLE: continue
            p=A.pick_look("project2","人物",who,ep,s)
            base["%s|%s|%s"%(ep,s.get("name"),who)]=(p or {}).get("id") or ""
json.dump(base,open("_stage_base.json","w",encoding="utf-8"),ensure_ascii=False,indent=0)
print("基线",len(base),"条；空值",sum(1 for v in base.values() if not v))
