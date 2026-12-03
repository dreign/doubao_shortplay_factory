# -*- coding: utf-8 -*-
import json,glob,re,collections
import assets as A
PEOPLE=set((A.load_index("project2").get("人物") or {}).keys())
auto=collections.Counter(); expl=collections.Counter()
per_ep=collections.defaultdict(lambda: collections.defaultdict(set))
for f in sorted(glob.glob("projects/project2/镜头/首帧表_E*.json")):
    if "_bak_" in f: continue
    ep=re.search(r"(E\d+)\.json",f).group(1)
    for s in json.load(open(f,encoding="utf-8")).get("shots",[]):
        for who in (s.get("refs") or []):
            who=str(who).strip()
            if who not in PEOPLE: continue
            lk=(s.get("looks") or {}).get(who)
            if lk: expl[who]+=1; per_ep[ep][who].add(lk)
            else:
                auto[who]+=1
                p=A.pick_look("project2","人物",who,ep,s)
                per_ep[ep][who].add((p or {}).get("id") or "（无）")
print("显式 looks 镜数:", dict(expl))
print("自动解析镜数:", dict(auto))
print("\n每角色每集出现的造型数 >1 的：")
for ep in sorted(per_ep):
    for who,lks in sorted(per_ep[ep].items()):
        if len(lks)>1:
            print(" ", ep, who, sorted(lks))
