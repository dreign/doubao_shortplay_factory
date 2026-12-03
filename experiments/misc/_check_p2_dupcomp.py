# -*- coding: utf-8 -*-
"""同集构图撞车检测：把首帧缩成 32x32 灰度、标准化后算两两余弦相似度，
cos >= 0.985 视为"同一个机位/同构图"，用并查集聚成簇。
用于找出"一集里十几镜其实是同一张站姿"的退化段落。产出 状态/校验_构图.json
"""
import json, os
import numpy as np
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "projects", "project2")
SHOTDIR = os.path.join(ROOT, "镜头")
FRAMEDIR = os.path.join(ROOT, "镜头", "首帧")
OUT = os.path.join(ROOT, "状态", "校验_构图.json")
TH = 0.95


def sig(path):
    im = Image.open(path).convert("L").resize((32, 32), Image.LANCZOS)
    a = np.asarray(im, dtype=np.float32).ravel()
    a -= a.mean()
    n = np.linalg.norm(a)
    return a / n if n else a


def main():
    out = {"threshold": TH, "eps": [], "summary": {}}
    tot_clusters, tot_imgs, bad_eps = 0, 0, []
    for i in range(1, 40):
        tp = os.path.join(SHOTDIR, "首帧表_E%02d.json" % i)
        if not os.path.exists(tp):
            continue
        tb = json.load(open(tp, encoding="utf-8"))
        ep = tb.get("ep") or ("EP%03d" % i)
        names, sigs = [], []
        for s in tb.get("shots") or []:
            fp = os.path.join(FRAMEDIR, "首帧_%s.png" % s["name"])
            if os.path.exists(fp):
                names.append(s["name"])
                sigs.append(sig(fp))
        if len(sigs) < 2:
            continue
        M = np.vstack(sigs)
        S = M @ M.T
        par = list(range(len(names)))

        def find(x):
            while par[x] != x:
                par[x] = par[par[x]]
                x = par[x]
            return x

        pairs = []
        for a in range(len(names)):
            for b in range(a + 1, len(names)):
                if S[a, b] >= TH:
                    pairs.append({"a": names[a], "b": names[b], "cos": round(float(S[a, b]), 4)})
                    ra, rb = find(a), find(b)
                    if ra != rb:
                        par[rb] = ra
        groups = {}
        for idx, n in enumerate(names):
            groups.setdefault(find(idx), []).append(n)
        clusters = sorted([{"shots": v, "size": len(v)} for v in groups.values() if len(v) > 1],
                          key=lambda x: -x["size"])
        big = [c for c in clusters if c["size"] >= 3]
        tot_clusters += len(big)
        tot_imgs += sum(c["size"] for c in big)
        if big:
            bad_eps.append((ep, len(names), big))
        out["eps"].append({"ep": ep, "shots": len(names), "pairs": len(pairs),
                           "clusters": clusters, "worst": clusters[0]["size"] if clusters else 1})
    out["summary"] = {"episodes": len(out["eps"]), "clusters_ge3": tot_clusters,
                      "imgs_in_clusters": tot_imgs,
                      "eps": [{"ep": e, "shots": n, "clusters": [{"size": c["size"], "shots": c["shots"]} for c in b]}
                              for e, n, b in bad_eps]}
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("阈值 cos>=%.3f：%d 集里共 %d 个 >=3 镜的同构图簇，涉及 %d 镜" %
          (TH, len(bad_eps), tot_clusters, tot_imgs))
    for e, n, b in bad_eps:
        print("  %s %2d 镜：%s" % (e, n, " / ".join("%d镜" % c["size"] for c in b)))


if __name__ == "__main__":
    main()

