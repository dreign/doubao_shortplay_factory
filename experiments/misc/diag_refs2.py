"""诊断二：refs 名字到底能不能解析成资产文件（只读）。"""
import glob, json, os, sys
from collections import Counter

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
sys.path.insert(0, ROOT)
import worker as W
import assets as A

P = "project2"
shots = []
for fp in sorted(glob.glob(os.path.join(ROOT, "projects", P, "镜头", "首帧表_E*.json"))):
    if "_bak_" in fp:
        continue
    t = json.load(open(fp, encoding="utf-8"))
    ep = t.get("ep") or os.path.basename(fp)[4:7]
    for s in t.get("shots") or []:
        s["_ep"] = ep
        shots.append(s)

fail_name = Counter()
ok_name = Counter()
stat = Counter()
zero_files = []
for s in shots:
    refs = s.get("refs") or []
    files, roles = W.frame_ref_files(P, refs, s["_ep"], s)
    for r in refs:
        hit = any(A.resolve_file(P, sub, r, s["_ep"], s) for sub in ("人物", "场景", "道具"))
        (ok_name if hit else fail_name)[r] += 1
    stat["total"] += 1
    if not refs:
        stat["no_refs"] += 1
    elif not files:
        stat["refs_but_no_file"] += 1
        zero_files.append((s["name"], refs, (s.get("line") or "").strip() != ""))
    if len(files) == 0:
        stat["zero_files"] += 1
    if not any("（人物）" in x for x in roles):
        stat["no_person_file"] += 1

print("镜数", stat["total"])
print("refs 为空", stat["no_refs"])
print("有 refs 但一张都解析不到", stat["refs_but_no_file"])
print("最终零参考图", stat["zero_files"], f"({stat['zero_files']/stat['total']:.0%})")
print("最终无人物参考", stat["no_person_file"], f"({stat['no_person_file']/stat['total']:.0%})")

print("\n--- 解析失败的 refs 名 TOP 30 ---")
for k, v in fail_name.most_common(30):
    print(f"{v:4d}  {k}")
print("\n--- 解析成功的 refs 名 TOP 15 ---")
for k, v in ok_name.most_common(15):
    print(f"{v:4d}  {k}")

print("\n--- 零参考图但 refs 非空，抽样 12 ---")
for n, r, sp in zero_files[:12]:
    print(f"{n}  refs={r}  有台词={sp}")
