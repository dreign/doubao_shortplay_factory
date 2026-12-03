# -*- coding: utf-8 -*-
"""把参考类文档收进 docs/参考/，根目录只留体系文档。"""
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(ROOT, "docs", "参考")
RENAME = {
    "本机ComfyUI模型与工作流清单_20261202.md": "本机ComfyUI模型与工作流清单.md",
    "参考_开源短剧流水线调研.md": "开源短剧流水线调研.md",
    "分镜H3符合度核查_20261201.md": "分镜H3符合度核查.md",
    "配音流程打通说明_20261202.md": "配音流程打通说明.md",
}
FILES = ["音效与BGM方案.md", "项目建立参考_小说到分镜.md", "合规规则.md"]

os.makedirs(DEST, exist_ok=True)
moved = []
for src_name in list(RENAME) + FILES:
    src = os.path.join(ROOT, src_name)
    if not os.path.exists(src):
        continue
    dst = os.path.join(DEST, RENAME.get(src_name, src_name))
    shutil.move(src, dst)
    moved.append(os.path.basename(dst))
print("移入 docs/参考/:", "、".join(moved))
print("根目录剩余 md:", [f for f in os.listdir(ROOT) if f.endswith(".md")])
