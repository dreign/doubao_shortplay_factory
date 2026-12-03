import json
d=json.load(open("projects/project2/资产/资产索引.json",encoding="utf-8"))
for who in ["李大人","陈知白"]:
    e=(d["人物"].get(who) or {})
    print(who,"default=",e.get("default"))
    for l in e.get("looks") or []:
        print("   ",l.get("id"),"|",l.get("file"),"| eps=",l.get("eps"),"| desc长度",len(l.get("desc") or ""))
print("道具条目:", list(d["道具"].keys()))
