"""诊断三（只读、不改盘）：模拟把 场景/道具 登记进索引后，98 镜能救回多少。"""
import glob, json, os, re, sys
from collections import Counter

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
sys.path.insert(0, ROOT)
import assets as A
import worker as W

P = "project2"
idx = json.load(open(os.path.join(A.proj_dir(P), "资产", "资产索引.json"), encoding="utf-8"))
print("索引 kinds:", {k: len(v) for k, v in idx.items() if isinstance(v, dict)})
print("人物 keys:", list((idx.get("人物") or {}).keys()))

patched = json.loads(json.dumps(idx))
for kind in ("场景", "道具"):
    for fp in glob.glob(os.path.join(A.proj_dir(P), "资产", kind, "*.png")):
        nm = os.path.splitext(os.path.basename(fp))[0]
        patched.setdefault(kind, {})
        if nm not in patched[kind]:
            patched[kind][nm] = {"default": os.path.basename(fp), "looks": []}

A.load_index = lambda p: patched   # 只在内存里生效

shots = []
for fp in sorted(glob.glob(os.path.join(ROOT, "projects", P, "镜头", "首帧表_E*.json"))):
    if "_bak_" in fp:
        continue
    t = json.load(open(fp, encoding="utf-8"))
    ep = t.get("ep") or os.path.basename(fp)[4:7]
    for s in t.get("shots") or []:
        s["_ep"] = ep
        shots.append(s)

people = set((idx.get("人物") or {}).keys())

def person_in_text(s):
    txt = " ".join([str(s.get(k) or "") for k in ("frame", "handoff", "line", "loc")]
                   + [str(a) for a in (s.get("anchors") or [])])
    return sorted(p for p in people if p and p in txt)

before = after = still_zero = still_nop = 0
fixable_person = []
for s in shots:
    f0, r0 = W.frame_ref_files(P, s.get("refs") or [], s["_ep"], s)
    if not f0:
        before += 1
    # patched
    f1, r1 = [], []
    for sub in ("人物", "场景", "道具"):
        for nm in (s.get("refs") or []):
            fp = A.resolve_file(P, sub, nm, s["_ep"], s)
            if fp and fp not in f1:
                f1.append(fp); r1.append("%s（%s）" % (nm, sub))
    if f1:
        after += 1
    else:
        still_zero += 1
    if not any("（人物）" in x for x in r1):
        still_nop += 1
        cand = [p for p in person_in_text(s) if p not in (s.get("refs") or [])]
        if cand:
            fixable_person.append((s["name"], cand, (s.get("line") or "").strip() != ""))

print(f"\n修索引前 零参考图 {before} 镜")
print(f"修索引后 仍有参考图 {after} 镜；仍零参考 {still_zero} 镜")
print(f"修索引后 仍无人物参考 {still_nop} 镜")
print(f"其中可从文本自动补到人物名的 {len(fixable_person)} 镜")
print("\n--- 仍需人工判断的样本（文本里也抽不到人物）---")
shown = 0
for s in shots:
    r1 = []
    for sub in ("人物", "场景", "道具"):
        for nm in (s.get("refs") or []):
            if A.resolve_file(P, sub, nm, s["_ep"], s):
                r1.append(sub)
    if "人物" in r1:
        continue
    if person_in_text(s):
        continue
    print(f"{s['name']}  refs={s.get('refs')}  frame={(s.get('frame') or '')[:60]}")
    shown += 1
    if shown >= 10:
        break
