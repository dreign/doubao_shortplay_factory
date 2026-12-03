"""算出需要重跑首帧的镜：无人物参考 + 本次补过 refs + refs 带括号别名。"""
import glob, json, os, sys

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
P = "project2"
sys.path.insert(0, ROOT)
import worker as W

ADDED = {"EP002_S04","EP004_S07","EP007_S16","EP014_S13","EP016_S03","EP016_S05","EP016_S10",
         "EP016_S12","EP017_S08","EP017_S10","EP017_S15","EP017_S19","EP017_S20","EP018_S01",
         "EP018_S11","EP018_S17","EP018_S19","EP019_S01","EP019_S08","EP020_S02","EP020_S18",
         "EP022_S03","EP022_S18","EP023_S11","EP023_S13","EP023_S18","EP027_S03","EP027_S18",
         "EP028_S06","EP028_S15","EP030_S08"}

todo = {}
for fp in sorted(glob.glob(os.path.join(ROOT, "projects", P, "镜头", "首帧表_E*.json"))):
    if "_bak_" in fp:
        continue
    d = json.load(open(fp, encoding="utf-8"))
    ep = d.get("ep") or os.path.basename(fp)[4:7]
    for s in d.get("shots") or []:
        s["_ep"] = ep
        refs = s.get("refs") or []
        files, roles = W.frame_ref_files(P, refs, ep, s)
        no_person = not any("（人物）" in r for r in roles)
        alias = any(("（" in str(r) or "(" in str(r)) for r in refs)
        if no_person or s["name"] in ADDED or alias:
            why = []
            if no_person:
                why.append("无人物")
            if s["name"] in ADDED:
                why.append("补refs")
            if alias:
                why.append("别名")
            todo.setdefault(ep, []).append({"name": s["name"], "why": "+".join(why), "refs": refs})

n = sum(len(v) for v in todo.values())
print("待重跑", n, "镜 /", len(todo), "集")
for ep, v in todo.items():
    print(f"  {ep}: {len(v)}  " + ", ".join(x["name"] for x in v))
out = os.path.join(ROOT, "projects", P, "状态", "重跑首帧清单_20261203.json")
json.dump(todo, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("清单 ->", out)
