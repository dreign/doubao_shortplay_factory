"""列出仍缺人物 ref 的镜，带上下文，供人工判定该补谁（只读）。"""
import glob, json, os, re, sys

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
sys.path.insert(0, ROOT)
import worker as W
import assets as A

P = "project2"
people = set((json.load(open(os.path.join(A.proj_dir(P), "资产", "资产索引.json"), encoding="utf-8")).get("人物") or {}).keys())

eps = {}
for fp in sorted(glob.glob(os.path.join(ROOT, "projects", P, "镜头", "首帧表_E*.json"))):
    if "_bak_" in fp:
        continue
    t = json.load(open(fp, encoding="utf-8"))
    ep = t.get("ep") or os.path.basename(fp)[4:7]
    eps[ep] = t.get("shots") or []

out = []
for ep, ss in eps.items():
    for i, s in enumerate(ss):
        s["_ep"] = ep
        files, roles = W.frame_ref_files(P, s.get("refs") or [], ep, s)
        if any("（人物）" in r for r in roles):
            continue
        prev = [x.get("name") for x in ss[max(0, i - 2):i]]
        nxt = [x.get("name") for x in ss[i + 1:i + 3]]
        out.append({
            "name": s.get("name"), "plan": s.get("plan"), "loc": s.get("loc"),
            "refs": s.get("refs"), "line": (s.get("line") or "").strip(),
            "frame": (s.get("frame") or "").strip(),
            "handoff": (s.get("handoff") or "").strip(),
            "anchors": s.get("anchors") or [],
            "prev": prev, "next": nxt,
        })

print("仍缺人物 ref 的镜：", len(out))
print("其中空镜类（P04/F04）：", sum(1 for o in out if "P04" in (o["plan"] or "")))
print("=" * 30)
for o in out:
    print(f"\n[{o['name']}] {o['plan']} | {o['loc']} | refs={o['refs']}")
    print("  前后:", o["prev"], "->", o["next"])
    print("  台词:", (o["line"][:60] or "（无）"))
    print("  画面:", o["frame"][:230])
    print("  接戏:", o["handoff"][:120])
