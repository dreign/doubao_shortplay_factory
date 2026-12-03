# -*- coding: utf-8 -*-
"""收尾：旧文档进归档，体系外说明进参考区，本轮临时脚本进 experiments。"""
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
ARC = os.path.join(ROOT, "_archive", "20261204_基线", "旧文档")
REF = os.path.join(ROOT, "docs", "参考")
EXP = os.path.join(ROOT, "experiments", "misc")

PLAN = {
    "设计及开发文档.md": ARC,
    "系统说明.md": ARC,
    "分镜资产校验_落地说明.md": REF,
    "阶段化造型_说明.md": REF,
}
TMP = ["_v10.py", "_v11.py", "_v12.py", "_v13.py", "_v14.py", "_v15.py", "_v16.py",
       "_docs_move.py", "_mod_intro.py", "_tidy.py"]

for d in (ARC, REF, EXP):
    os.makedirs(d, exist_ok=True)

for name, dst in PLAN.items():
    src = os.path.join(ROOT, name)
    if os.path.exists(src):
        shutil.move(src, os.path.join(dst, name))
        print("->", os.path.relpath(dst, ROOT), name)

for name in TMP:
    src = os.path.join(ROOT, name)
    if os.path.exists(src):
        shutil.move(src, os.path.join(EXP, name))

print("根目录剩余 md:", [f for f in os.listdir(ROOT) if f.endswith(".md")])
print("根目录剩余 py:", sorted(f for f in os.listdir(ROOT) if f.endswith(".py")))
