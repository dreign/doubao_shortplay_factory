# -*- coding: utf-8 -*-
"""代码盘点：每个 .py 的角色判定 + 本地模块被引用次数。"""
import ast
import os
import re
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
files = [f for f in os.listdir(ROOT) if f.endswith(".py")]
local = {os.path.splitext(f)[0] for f in files}

refs = defaultdict(set)     # 模块 -> 引用它的文件
info = {}
for f in files:
    p = os.path.join(ROOT, f)
    src = open(p, encoding="utf-8", errors="ignore").read()
    n = src.count("\n") + 1
    mods = set()
    try:
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    m = a.name.split(".")[0]
                    if m in local and m != os.path.splitext(f)[0]:
                        mods.add(m)
            elif isinstance(node, ast.ImportFrom) and node.module:
                m = node.module.split(".")[0]
                if m in local and m != os.path.splitext(f)[0]:
                    mods.add(m)
    except SyntaxError:
        pass
    for m in mods:
        refs[m].add(f)
    # 角色判定
    name = os.path.splitext(f)[0]
    if name.startswith(("_tmp", "_v", "_calib", "_x", "_x")):
        role = "废弃"
    elif name.startswith("try_") or name.startswith("diag_"):
        role = "诊断"
    elif name.startswith("_"):
        role = "一次性"
    elif re.match(r"^(rewrite_frame|reframe|make_e|make_sheet|run_|rerun|补|重)", name):
        role = "一次性"
    elif refs.get(name):
        role = "正式"
    else:
        role = "工具/脚本"
    info[f] = {"lines": n, "role": role, "imports": sorted(mods), "used_by": sorted(refs.get(name, []))}

print("总 py: %d\n" % len(files))
print("%-28s %6s %-8s %-6s %s" % ("文件", "行数", "角色", "被引", "引用了谁"))
print("-" * 100)
for f, d in sorted(info.items(), key=lambda x: (-x[1]["lines"])):
    print("%-28s %6d %-8s %-6d %s" % (f, d["lines"], d["role"], len(d["used_by"]),
                                      ",".join(d["imports"])[:40]))
print("\n=== 被 2 个以上文件引用的模块（架构骨架） ===")
for m, us in sorted(refs.items(), key=lambda x: -len(x[1])):
    if len(us) >= 2:
        print("%-22s %d 次: %s" % (m, len(us), ", ".join(sorted(us))[:110]))
