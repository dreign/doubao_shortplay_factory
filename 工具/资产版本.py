# -*- coding: utf-8 -*-
"""资产版本化：给人物/场景/道具的当前图打快照，记下每一版的指纹与时间。
用法：
  python 工具\资产版本.py                     对 project1 全部类别打快照（只记变化的）
  python 工具\资产版本.py project1 人物       只对某一类
快照落在 资产/历史/<类别>/<名>_v<N>.png，索引在 资产/versions.json。
"""
import hashlib, json, os, shutil, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = sys.argv[1] if len(sys.argv) > 1 else "project1"
ONLY = sys.argv[2] if len(sys.argv) > 2 else None
pdir = os.path.join(ROOT, "projects", P)


def sha1(fp):
    h = hashlib.sha1()
    with open(fp, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def main():
    idxfp = os.path.join(pdir, "资产", "versions.json")
    idx = json.load(open(idxfp, encoding="utf-8")) if os.path.exists(idxfp) else {}
    changed = 0
    for cat in sorted(os.listdir(os.path.join(pdir, "资产"))):
        if cat in ("历史", "versions.json") or (ONLY and cat != ONLY):
            continue
        d = os.path.join(pdir, "资产", cat)
        if not os.path.isdir(d):
            continue
        hist = os.path.join(pdir, "资产", "历史", cat)
        for f in sorted(os.listdir(d)):
            if not f.lower().endswith((".png", ".jpg", ".jpeg")):
                continue
            name = os.path.splitext(f)[0]
            fp = os.path.join(d, f)
            h = sha1(fp)
            rec = idx.setdefault(cat, {}).setdefault(name, {"current": "", "versions": []})
            if rec["versions"] and rec["versions"][-1]["sha1"] == h:
                continue                      # 同内容，不重复记
            v = "v%d" % (len(rec["versions"]) + 1)
            os.makedirs(hist, exist_ok=True)
            dst = os.path.join(hist, "%s_%s%s" % (name, v, os.path.splitext(f)[1]))
            shutil.copy2(fp, dst)
            rec["versions"].append({"v": v, "file": os.path.relpath(dst, pdir).replace("\\", "/"),
                                    "sha1": h, "at": time.strftime("%Y-%m-%d %H:%M:%S")})
            rec["current"] = v
            changed += 1
    json.dump(idx, open(idxfp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    total = sum(len(rec["versions"]) for c in idx.values() for rec in c.values())
    print("快照新增 %d 版；索引共 %d 条资产" % (changed, total))


if __name__ == "__main__":
    main()
