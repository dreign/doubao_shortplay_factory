# -*- coding: utf-8 -*-
"""收尾：更新 project.json，生成分集总表与全剧合并本。"""
import os, sys, json, io

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACTORY = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, FACTORY)
os.chdir(FACTORY)
import script_engine as SE

P = "project2"
EPS = ["EP%03d" % i for i in range(1, 31)]

# 1) project.json
pj = os.path.join(HERE, "project.json")
p = json.load(open(pj, encoding="utf-8"))
p["format"]["target_sec"] = 120
p["format"]["shot_sec"] = 8
p["stage"] = "剧本已改写为分镜剧本（30 集，16-18 镜/集，约 2 分钟），待定妆与首帧"
p["updated"] = "2026-12-02"
p["notes"] = ("v2 剧本：修复 6 条 P0（玉玺持有链、半字刻法、会元矛盾、地理转场、太后台词、开场钩子），"
              "按 2 分钟重分 30 集。原稿逐字保留在 剧本/EPxxx/原稿.md。")
json.dump(p, open(pj, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

# 2) 统计
rows = []
for ep in EPS:
    t, _ = SE.read_text(P, ep, "剧本")
    parsed = SE.parse_script(t, ep)
    shots = len(parsed["shots"])
    sc = len(parsed["scenes"])
    dlg = parsed["dialogue_chars"]
    est = round(shots * 8 / 60.0, 1)          # 按每镜 8 秒
    rows.append({"ep": ep, "title": parsed["title"], "scene": sc, "shot": shots,
                 "dlg": dlg, "sec": shots * 8, "min": est,
                 "places": "；".join(s["place"] for s in parsed["scenes"])})

lines = ["# 《假钦差》分集总表（v2 分镜剧本）", "",
         "口径：9:16 / 24fps / 每镜 8 秒 / 单集 2 分钟左右。台词字数按去标点汉字计。", "",
         "| 集 | 标题 | 场 | 镜 | 台词字 | 成片 | 场景 |",
         "|---|---|---|---|---|---|---|"]
tot_d, tot_s = 0, 0
for r in rows:
    lines.append("| %s | %s | %d | %d | %d | %d分%02d秒 | %s |" % (
        r["ep"], r["title"], r["scene"], r["shot"], r["dlg"], r["sec"] // 60, r["sec"] % 60,
        r["places"]))
    tot_d += r["dlg"]; tot_s += r["sec"]
lines += ["", "**合计**：%d 集 / %d 镜 / 台词 %d 字 / 成片约 %d 分 %d 秒。" % (
    len(rows), sum(r["shot"] for r in rows), tot_d, tot_s // 60, tot_s % 60)]
open(os.path.join(HERE, "状态", "分集总表.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")

# 3) 合并本
buf = ["# 《假钦差》全剧剧本（30 集）", "",
       "> 自《假钦差》小说稿改写。修复玉玺持有链、半字刻法、会元矛盾、地理转场、太后台词、开场钩子六处硬伤。",
       "> 每集 16-18 镜，每镜按 8 秒设计，单集约 2 分钟。", ""]
for r in rows:
    buf.append("- [%s %s](#%s)" % (r["ep"], r["title"], r["ep"].lower()))
buf.append("")
for ep in EPS:
    t, _ = SE.read_text(P, ep, "剧本")
    buf.append(t.strip())
    buf.append("")
    buf.append("---")
    buf.append("")
open(os.path.join(HERE, "状态", "全剧剧本_30集.md"), "w", encoding="utf-8").write("\n".join(buf))

print("eps=%d shots=%d dlg=%d min=%.1f" % (len(rows), sum(r["shot"] for r in rows), tot_d, tot_s / 60.0))
for r in rows:
    print("%s %-8s 场%d 镜%2d 台词%3d 成片%d分%02d秒" % (
        r["ep"], r["title"], r["scene"], r["shot"], r["dlg"], r["sec"] // 60, r["sec"] % 60))
