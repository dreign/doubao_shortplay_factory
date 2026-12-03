# -*- coding: utf-8 -*-
"""project3 覆盖导入：原文入库 + 覆盖旧稿 + 世界锁定 + 资产骨架。"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import novel_import as N  # noqa: E402

SRC = r"C:\Users\Administrator\Desktop\纸友真真.md"
text = open(SRC, encoding="utf-8").read()

sv = N.save_novel("project3", text, fmt="md", name="纸友真真")
r = N.import_novel("project3", text, fmt="md", episodes=1, write=True, overwrite=True,
                   book_title="纸友真真", mode="period")

print("=== save_novel ===")
print(json.dumps(sv, ensure_ascii=False))
print("=== import ===")
print(json.dumps({k: v for k, v in r.items() if k not in ("reports",)}, ensure_ascii=False)[:1500])
print("cleared:", json.dumps(r["cleared"], ensure_ascii=False), "archive:", r["archive"])
for rep in r["reports"]:
    print(rep["ep"], rep["title"], rep["scenes"], rep["shots"], rep["lines"])
