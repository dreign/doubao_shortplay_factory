"""把 资产/场景、资产/道具 下已有的图登记进 资产索引.json（只加不改，写前备份）。"""
import glob, json, os, shutil, sys, time

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
P = "project2"
BASE = os.path.join(ROOT, "projects", P, "资产")
IDX = os.path.join(BASE, "资产索引.json")

idx = json.load(open(IDX, encoding="utf-8"))
bak = IDX[:-5] + "_bak_" + time.strftime("%Y%m%d_%H%M%S") + ".json"
shutil.copy2(IDX, bak)
print("backup ->", os.path.basename(bak))

added = []
for kind in ("场景", "道具"):
    idx.setdefault(kind, {})
    for fp in sorted(glob.glob(os.path.join(BASE, kind, "*.png"))):
        nm = os.path.splitext(os.path.basename(fp))[0]
        if nm in idx[kind]:
            continue
        idx[kind][nm] = {"default": os.path.basename(fp), "looks": []}
        added.append(f"{kind}/{nm}")

with open(IDX, "w", encoding="utf-8") as f:
    json.dump(idx, f, ensure_ascii=False, indent=1)

print(f"新增 {len(added)} 条")
for a in added:
    print("  +", a)
print("索引现状:", {k: len(v) for k, v in idx.items() if isinstance(v, dict)})
