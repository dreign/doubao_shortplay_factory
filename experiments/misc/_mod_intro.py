# -*- coding: utf-8 -*-
"""抽取每个正式模块的定位：文件头注释 + 顶层 public 函数/类名。"""
import ast
import io
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
MODS = ["assets.py", "refcheck.py", "worker.py", "serve.py", "frame_engine.py",
        "asset_gen.py", "dub_engine.py", "script_engine.py", "novel_import.py",
        "story_lint.py", "scheme_lint.py", "h3_lint.py", "compliance.py",
        "continuity.py", "director.py", "shot_gate.py", "sysinfo.py", "new_project.py"]

for m in MODS:
    p = os.path.join(ROOT, m)
    if not os.path.exists(p):
        continue
    src = io.open(p, encoding="utf-8", errors="ignore").read()
    lines = src.splitlines()
    # 文件头：第一段连续注释
    head = []
    for ln in lines[:12]:
        s = ln.strip()
        if s.startswith('"""') or s.startswith("#") or s.startswith("'''"):
            head.append(s.strip('"\'# '))
        elif head:
            break
    try:
        tree = ast.parse(src)
        funcs = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))
                 and not n.name.startswith("_")]
    except SyntaxError:
        funcs = []
    print("### %s (%d 行)" % (m, len(lines)))
    print("  头注:", " ".join([h for h in head if h])[:160])
    print("  公开:", ", ".join(funcs[:18]))
    print()
