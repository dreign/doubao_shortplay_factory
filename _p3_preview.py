# -*- coding: utf-8 -*-
"""project3 导入预览：只算不写盘，看集/场/镜/资产是否可用。"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import novel_import as N  # noqa: E402

SRC = r"C:\Users\Administrator\Desktop\纸友真真.md"
text = open(SRC, encoding="utf-8").read()

r = N.import_novel("project3", text, fmt="md", episodes=1, write=False)
print("=== 汇总 ===")
print(json.dumps({k: v for k, v in r.items() if k != "reports"}, ensure_ascii=False)[:1200])
print("=== 资产识别 ===")
for k, v in r["assets"].items():
    if k in ("chars", "places", "props"):
        print(k, [x["name"] for x in v])
print("=== 分集 ===")
for rep in r["reports"]:
    print(rep["ep"], "|", rep["title"], "| scenes", rep["scenes"], "| shots", rep["shots"],
          "| lines", rep["lines"], "| chars", rep["chars"], "| est", rep["est_sec"])
    print("--- md ---")
    print(rep["md"][:4000])
