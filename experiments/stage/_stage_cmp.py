# -*- coding: utf-8 -*-
"""回归：阶段化后每镜造型 vs 迁移前基线，必须一致（允许 E30 空值被修复）。"""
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
gone=[k for k in base if k not in now]
print("对比 %d 条 · 差异 %d 条 · 消失 %d 条" % (len(now), len(diff), len(gone)))
for k,a,b in diff: print("  %-28s 旧=%-8s 新=%s" % (k, a or "(空)", b or "(空)"))
for k in gone: print("  消失",k)
# 阶段覆盖检查：每个角色的每个阶段能否落到一套
st=A.load_stages("project2")
print("\n阶段覆盖：")
for who,m in st["cast"].items():
    eps=[]
    for s2 in st["stages"]:
        hit=[e for e in range(int(s2["eps"][1:3]),int(s2["eps"][6:8])+1)]
        ok=m.get(s2["id"])
        eps.append("%s=%s"%(s2["id"],ok or "—"))
    print("  %-5s %s"%(who,"  ".join(eps)))
