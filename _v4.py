# -*- coding: utf-8 -*-
import json,glob,re,collections
import assets as A
PEOPLE=set((A.load_index("project2").get("人物") or {}).keys())
tab=collections.defaultdict(collections.Counter)
for f in sorted(glob.glob("projects/project2/镜头/首帧表_E*.json")):
    if "_bak_" in f: continue
    ep=re.search(r"(E\d+)\.json",f).group(1)
    for s in json.load(open(f,encoding="utf-8")).get("shots",[]):
        for who in (s.get("refs") or []):
            who=str(who).strip()
            if who not in PEOPLE: continue
            lk=(s.get("looks") or {}).get(who)
            if not lk:
                p=A.pick_look("project2","人物",who,ep,s); lk="auto:"+((p or {}).get("id") or "-")
            tab[who][(ep,lk)]+=1
for who in ["陈知白","沈照夜","周德海","李大人","摄政王","太后","赵文远","陈父","陈母"]:
    rows=tab.get(who) or {}
    if not rows: continue
    print("\n###",who)
    byep=collections.defaultdict(list)
    for (ep,lk),n in rows.items(): byep[ep].append((lk,n))
    for ep in sorted(byep):
        print("  %s  %s" % (ep, "  ".join("%s×%d"%(l,n) for l,n in sorted(byep[ep]))))
