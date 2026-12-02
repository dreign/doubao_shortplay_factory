# -*- coding: utf-8 -*-
"""从 资产/资产总表.md（以及各集 视觉设定.md）抽「同角色多造型」，写入资产索引。
- 造型条目：`## 造型 · 苏念念—寿宴礼服`
- 描述取「外观特征」，剧集线索取正文里的 EP0xx（可人工再改 eps）
- 图片缺失时写进索引但不生效：解析时会退回该角色默认定妆图，并在报告里列缺图
用法：python assets_extract.py project1 [--write]
"""
import json, glob, os, re, sys
import assets as A

HERE = os.path.dirname(os.path.abspath(__file__))


def sections(md):
    out = []
    cur = None
    for line in open(md, encoding="utf-8").read().splitlines():
        m = re.match(r"##\s*造型\s*·\s*([^—\-]+)[—\-]+(.+)$", line.strip())
        if m:
            cur = {"who": m.group(1).strip(), "name": m.group(2).strip(), "desc": "", "eps": []}
            out.append(cur)
        elif cur and line.strip().startswith("- 外观特征"):
            cur["desc"] = line.split("：", 1)[-1].strip()
        elif cur and line.strip().startswith("- 连戏锁"):
            # 只有连戏锁里明确写了剧集才算该造型的生效区间；正文里的"EP005 加围裙"只是细节线索
            cur["eps"] = sorted(set(re.findall(r"EP\d{3}", line)))
    return out


def episode_looks(p):
    """各集 视觉设定.md 的 `## 造型 · 角色—造型` 就是该集的用装表：直接落成 eps 区间。"""
    out = {}
    for d in sorted(glob.glob(os.path.join(A.proj_dir(p), "剧本", "EP*", "视觉设定.md"))):
        ep = os.path.basename(os.path.dirname(d)).replace("EP0", "E").replace("EP", "E")
        for line in open(d, encoding="utf-8").read().splitlines():
            m = re.match(r"##\s*造型\s*·\s*([^—\-]+)[—\-]+(.+)$", line.strip())
            if m:
                out.setdefault((m.group(1).strip(), m.group(2).strip()), set()).add(ep)
    return out


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else "project1"
    md = os.path.join(A.proj_dir(p), "资产", "资产总表.md")
    secs = sections(md)
    idx = A.scan(p, write=False)
    epmap = episode_looks(p)
    report = []
    for s in secs:
        who, name, desc = s["who"], s["name"], s["desc"]
        if not desc:
            continue
        entry = idx.setdefault("人物", {}).setdefault(who, {"default": "", "looks": []})
        looks = entry.setdefault("looks", [])
        eps = sorted(set(s["eps"]) | epmap.get((who, name), set()))
        first = not any(l.get("name") not in ("base", "默认") for l in looks)
        if first and not eps:
            eps = ["*"]
        file = "%s_%s.png" % (who, name)
        exists = os.path.exists(os.path.join(A.proj_dir(p), "资产", "人物", file))
        hit = next((l for l in looks if l.get("name") == name), None)
        if hit:
            hit.update({"desc": desc, "eps": eps or hit.get("eps") or []})
        else:
            looks.append({"id": name, "name": name, "file": file, "eps": eps, "desc": desc,
                          "missing": not exists})
        report.append((who, name, eps, exists, file))
    if "--write" in sys.argv:
        A.save_index(p, idx)
    for r in report:
        print("%s / %s · eps=%s · 图%s · %s" % (r[0], r[1], ",".join(r[2]) or "待定",
                                              "有" if r[3] else "缺", r[4]))
    print("造型 %d 条；缺图 %d 条" % (len(report), sum(1 for r in report if not r[3])))


if __name__ == "__main__":
    main()
