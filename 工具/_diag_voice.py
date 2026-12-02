import json, re, os, sys
root = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
sys.path.insert(0, root)
import worker as W
W.CFG = json.load(open(os.path.join(root, "recipes.json"), encoding="utf-8"))
p = os.path.join(root, "projects", "project1")
for ep in ("E01", "E02"):
    ss = W.shots_of(p, ep)
    print("=====", ep, len(ss), "shots")
    for s in ss:
        line = s.get("line", "")
        if not line:
            continue
        segs = W.parse_line(line)
        for who, txt in segs:
            sp = W.voice_spec(who)
            print("%-8s %-8s -> %-22s %-5s %s | %s" % (s["name"], who, sp["voice"], sp["rate"], sp["pitch"], txt[:26]))
