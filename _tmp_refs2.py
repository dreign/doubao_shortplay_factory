import json,glob,os
for f in sorted(glob.glob("projects/project2/镜头/首帧表_*.json")):
    d=json.load(open(f,encoding="utf-8"))
    hits=[s.get("name") for s in d.get("shots",[]) if any("钦差服" in str(x) for x in (s.get("refs") or []))]
    if hits: print(os.path.basename(f), len(hits), hits)
