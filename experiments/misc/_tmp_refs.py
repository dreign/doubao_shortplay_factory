import json,glob,os,re,collections
d=json.load(open("projects/project2/状态/refs校验.json",encoding="utf-8"))
print("unique:",d["unique"])
rows=[]
for f in sorted(glob.glob("projects/project2/镜头/首帧表_*.json")):
    dd=json.load(open(f,encoding="utf-8"))
    for s in dd.get("shots",[]):
        for n in (s.get("refs") or []):
            rows.append(str(n).strip())
c=collections.Counter(rows)
for k,v in c.most_common():
    print("%-28s %d"%(k,v))
