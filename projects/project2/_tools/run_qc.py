# -*- coding: utf-8 -*-
"""对 project2《假钦差》30 集跑：剧本质检引擎 + 发布合规扫描，并汇总。"""
import os, sys, json, re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # project2
FACTORY = os.path.dirname(os.path.dirname(HERE))                     # 豆包短剧工厂
sys.path.insert(0, FACTORY)
os.chdir(FACTORY)

import script_engine as SE
import compliance as CP

P = "project2"
EPS = ["EP%03d" % i for i in range(1, 31)]

corpus = {}
for ep in EPS:
    t, _ = SE.read_text(P, ep, "剧本")
    corpus[ep] = t or ""

rows = []
for ep in EPS:
    qc = SE.lint_script(P, ep, "剧本", corpus=corpus, all_eps=EPS, save_report=True)
    rows.append({
        "ep": ep, "title": qc["title"], "score": qc["score"], "grade": qc["grade"],
        "scenes": qc["structure"]["scenes"], "est_sec": qc["structure"]["est_sec"],
        "target": qc["structure"]["target_sec"],
        "dialog_lines": qc["structure"]["dialogue_lines"],
        "dialog_chars": qc["structure"]["dialogue_chars"],
        "action_chars": qc["structure"]["action_chars"],
        "open_hook": qc["structure"]["open_hook"]["strength"],
        "end_hook": qc["structure"]["end_hook"]["strength"],
        "payoff_score": qc["payoff"]["score"], "payoff_types": qc["payoff"]["types"],
        "fore_score": qc["foreshadow"]["score"], "world_score": qc["world"]["score"],
        "dlg_score": qc["dialogue"]["score"], "pace": round(qc["score"], 1),
        "e": qc["counts"]["error"], "w": qc["counts"]["warn"], "i": qc["counts"]["info"],
        "issues": qc["issues"],
    })

cp_res = CP.scan(P)
cp_rows = []
for ep, pack in cp_res["eps"].items():
    for cat, hits in (pack.get("hits") or {}).items():
        for h in hits:
            cp_rows.append({"ep": ep, "cat": cat, "word": h.get("word"), "line": h.get("line")})

out = {"project": P, "episodes": rows,
       "compliance": {"detail": cp_rows, "totals": cp_res.get("totals") or {}}}
json.dump(out, open(os.path.join(HERE, "状态", "质检汇总.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

print("EP  score grade scenes est/target  dlg_chars act_chars  open/end  E W I")
for r in rows:
    print("%s %5.1f  %s   %d   %5.1f/%3.0f  %5d %5d   %-6s/%-6s  %d %d %d" % (
        r["ep"], r["score"], r["grade"], r["scenes"], r["est_sec"], r["target"],
        r["dialog_chars"], r["action_chars"], r["open_hook"], r["end_hook"],
        r["e"], r["w"], r["i"]))

print("\n== 合规命中 ==", len(cp_rows))
from collections import Counter
for k, v in Counter([x["cat"] + "/" + str(x["word"]) for x in cp_rows]).most_common(20):
    print(" ", k, v)
