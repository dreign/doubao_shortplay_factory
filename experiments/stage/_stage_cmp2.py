# -*- coding: utf-8 -*-
import json,glob,re
import assets as A
PEOPLE=set((A.load_index("project2").get("人物") or {}).keys())
base=json.load(open("_stage_base.json",encoding="utf-8"))
now={}
for f in sorted(glob.glob("projects/project2/镜头/首帧表_E*.json")):
    if "_bak_" in f: continue
    ep=re.search(r"(E\d+)\.json",f).group(1)
    for s in json.load(open(f,encoding="utf-8")).get("shots",[]):
        for who in (s.get("refs") or []):
            who=str(who).strip()
            if who not in PEOPLE: continue
            p=A.pick_look("project2","人物",who,ep,s)
            now["%s|%s|%s"%(ep,s.get("name"),who)]=(p or {}).get("id") or ""
diff=[(k,base.get(k,"<新增>"),v) for k,v in now.items() if base.get(k,"<新增>")!=v]
print("对比 %d 条 · 差异 %d 条" % (len(now), len(diff)))
for k,a,b in diff: print("  %-30s 旧=%-8s 新=%s" % (k, a or "(空)", b or "(空)"))
