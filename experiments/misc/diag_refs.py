"""诊断：无台词镜的 refs 是否漏挂人物（只读，不改任何文件）。"""
import glob, json, os, re, sys

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
P = os.path.join(ROOT, "projects", "project2")

# 人物名：视觉设定的人物标题 + 资产/人物 文件名
vs = open(os.path.join(P, "项目设定", "视觉设定.md"), encoding="utf-8").read()
people = set(re.findall(r"^## 人物 · (\S+)", vs, re.M))
locs = set(re.findall(r"^## 地点 · (\S+)", vs, re.M))
props = set(re.findall(r"^## 道具 · (\S+)", vs, re.M))
for f in glob.glob(os.path.join(P, "资产", "人物", "*.png")):
    people.add(os.path.splitext(os.path.basename(f))[0].split("_")[0])

def kind(name):
    for p in people:
        if not p:
            continue
        if name == p or name.startswith(p) or p in name:
            return "人"
    for l in locs:
        if name == l or l in name or name in l:
            return "景"
    for d in props:
        if name == d or d in name or name in d:
            return "物"
    return "?"

rows = []
for fp in sorted(glob.glob(os.path.join(P, "镜头", "首帧表_E*.json"))):
    if "_bak_" in fp:
        continue
    try:
        t = json.load(open(fp, encoding="utf-8"))
    except Exception as e:
        print("skip", fp, e); continue
    for s in t.get("shots") or []:
        line = (s.get("line") or "").strip()
        refs = s.get("refs") or []
        ks = [kind(r) for r in refs]
        rows.append({
            "ep": t.get("ep") or os.path.basename(fp)[4:7],
            "name": s.get("name"), "line": line, "refs": refs, "kinds": "".join(ks),
            "has_person": "人" in ks, "nref": len(refs),
            "plan": s.get("plan"), "loc": s.get("loc"),
        })

nospeak = [r for r in rows if not r["line"]]
speak = [r for r in rows if r["line"]]
print(f"总镜 {len(rows)}  有台词 {len(speak)}  无台词 {len(nospeak)} ({len(nospeak)/max(1,len(rows)):.0%})")
print(f"无台词里 refs 含人物 {sum(1 for r in nospeak if r['has_person'])} / {len(nospeak)}"
      f" = {sum(1 for r in nospeak if r['has_person'])/max(1,len(nospeak)):.0%}")
print(f"有台词里 refs 含人物 {sum(1 for r in speak if r['has_person'])} / {len(speak)}"
      f" = {sum(1 for r in speak if r['has_person'])/max(1,len(speak)):.0%}")
print(f"无台词且 refs 为空 {sum(1 for r in nospeak if r['nref']==0)}")

print("\n--- 无台词且无人物 ref，按集分布 ---")
from collections import Counter
c = Counter(r["ep"] for r in nospeak if not r["has_person"])
print(" ".join(f"{k}:{v}" for k, v in sorted(c.items())))

print("\n--- 抽样 15 条 ---")
for r in [x for x in nospeak if not x["has_person"]][:15]:
    print(f"{r['name']} | {r['plan']} | refs={r['refs']} | kinds={r['kinds']} | {r['loc']}")

print("\n--- 有台词但也没人物 ref 的（说明不是台词决定）---")
for r in [x for x in speak if not x["has_person"]][:10]:
    print(f"{r['name']} | refs={r['refs']} | line={r['line'][:30]}")
