"""补场景别名 + 给缺人物的镜补 refs。写前备份每集首帧表。"""
import glob, json, os, shutil, sys, time

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
P = "project2"
BASE = os.path.join(ROOT, "projects", P, "资产")
IDX = os.path.join(BASE, "资产索引.json")

# 1) 场景别名：文件名叫「城外乱坟（陈父坟）」，refs 归一化后是「城外乱坟」
idx = json.load(open(IDX, encoding="utf-8"))
sc = idx.setdefault("场景", {})
alias = {"城外乱坟": "城外乱坟（陈父坟）.png", "马车": "马车（车厢）.png"}
add = 0
for k, f in alias.items():
    if k not in sc and os.path.exists(os.path.join(BASE, "场景", f)):
        sc[k] = {"default": f, "looks": []}
        add += 1
if add:
    shutil.copy2(IDX, IDX[:-5] + "_bak_" + time.strftime("%Y%m%d_%H%M%S") + ".json")
    json.dump(idx, open(IDX, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("场景别名新增", add, "| 场景条目", len(sc))

# 2) 逐镜补 refs（人工判定结果）
ADD = {
    "EP002_S04": ["陈知白"],
    "EP004_S07": ["陈知白"],
    "EP007_S16": ["周德海"],
    "EP014_S13": ["周德海"],
    "EP016_S03": ["陈知白"],
    "EP016_S05": ["陈知白", "李大人（李崇）"],
    "EP016_S10": ["李大人（李崇）"],
    "EP016_S12": ["李大人（李崇）"],
    "EP017_S08": ["李大人（李崇）"],
    "EP017_S10": ["李大人（李崇）"],
    "EP017_S15": ["李大人（李崇）"],
    "EP017_S19": ["李大人（李崇）"],
    "EP017_S20": ["陈知白", "李大人（李崇）"],
    "EP018_S01": ["李大人（李崇）"],
    "EP018_S11": ["李大人（李崇）"],
    "EP018_S17": ["李大人（李崇）"],
    "EP018_S19": ["李大人（李崇）"],
    "EP019_S01": ["李大人（李崇）"],
    "EP019_S08": ["李大人（李崇）"],
    "EP020_S02": ["陈知白"],
    "EP020_S18": ["沈照夜"],
    "EP022_S03": ["周德海"],
    "EP022_S18": ["周德海"],
    "EP023_S11": ["陈知白"],
    "EP023_S13": ["陈知白"],
    "EP023_S18": ["陈知白"],
    "EP027_S03": ["陈知白"],
    "EP027_S18": ["陈知白"],
    "EP028_S06": ["陈知白"],
    "EP028_S15": ["陈知白"],
    "EP030_S08": ["陈知白", "沈照夜"],
}

bakdir = os.path.join(ROOT, "projects", P, "镜头", "_旧_" + time.strftime("%Y%m%d"))
os.makedirs(bakdir, exist_ok=True)
changed = {}
for fp in sorted(glob.glob(os.path.join(ROOT, "projects", P, "镜头", "首帧表_E*.json"))):
    if "_bak_" in fp:
        continue
    d = json.load(open(fp, encoding="utf-8"))
    hit = 0
    for s in d.get("shots") or []:
        add = ADD.get(s.get("name"))
        if not add:
            continue
        refs = list(s.get("refs") or [])
        for nm in add:
            if nm not in refs:
                refs.append(nm)
        if refs != (s.get("refs") or []):
            s["refs"] = refs
            hit += 1
    if hit:
        shutil.copy2(fp, os.path.join(bakdir, os.path.basename(fp)))
        json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        changed[os.path.basename(fp)] = hit

print("改动集数", len(changed), "共补", sum(changed.values()), "镜")
for k, v in changed.items():
    print(" ", k, v)
