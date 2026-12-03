"""查 plan 与「实际解析到的人物数」是否一致（只读）。"""
import glob, json, os, sys
from collections import Counter

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
sys.path.insert(0, ROOT)
import worker as W

P = "project2"
bad = []
cnt = Counter()
for fp in sorted(glob.glob(os.path.join(ROOT, "projects", P, "镜头", "首帧表_E*.json"))):
    if "_bak_" in fp:
        continue
    d = json.load(open(fp, encoding="utf-8"))
    ep = d.get("ep") or os.path.basename(fp)[4:7]
    for s in d.get("shots") or []:
        s["_ep"] = ep
        files, roles = W.frame_ref_files(P, s.get("refs") or [], ep, s)
        n = sum(1 for r in roles if "（人物）" in r)
        plan = str(s.get("plan") or "").split("/")[0]
        want = {"P01": 1, "P02": 2, "P03": 3, "P04": 0}.get(plan, -1)
        cnt[(plan, n)] += 1
        if plan in ("P01", "P02", "P03") and n != want:
            bad.append((s["name"], plan, n, [r.split("（")[0] for r in roles if "（人物）" in r],
                        (s.get("frame") or "")[:70]))

print("plan / 实际人物数 分布：")
for k, v in sorted(cnt.items()):
    print(f"  {k[0]} 人物{k[1]}  -> {v} 镜")
print(f"\n不一致 {len(bad)} 镜")
for b in bad[:40]:
    print(f"  {b[0]}  {b[1]} 但{n}人 {b[3]}  | {b[4]}")
