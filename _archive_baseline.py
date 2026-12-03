# -*- coding: utf-8 -*-
"""基线归档：把代码 / 文档 / 配置按原相对路径复制到 _archive/20261204_基线/。
只复制，不移动、不删除任何原文件。媒体（图片、音视频、成片）不复制。"""
import os
import shutil
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(ROOT, "_archive", "20261204_基线")

# 根级：文档、代码、配置、脚本
ROOT_EXT = {".md", ".py", ".json", ".ps1", ".bat", ".txt", ".html", ".gitignore"}
# 项目内：只收文档和结构化数据，不收首帧图 / 音频 / 成片
PROJ_EXT = {".md", ".json"}
SKIP_DIR_PARTS = {"首帧", "产出", "音频", "日志", "_旧_20261203", "_旧_frame_20261203",
                  "__pycache__", "_archive", ".git", "models", "node_modules"}
SKIP_NAME_PARTS = ("_bak_", ".bak_", ".bak.", "versions.json", "jobs.json")


def want(rel, ext_set):
    parts = rel.replace("\\", "/").split("/")
    if any(p in SKIP_DIR_PARTS for p in parts):
        return False
    return os.path.splitext(rel)[1].lower() in ext_set


def main():
    copied, skipped_big = 0, []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIR_PARTS]
        for fn in filenames:
            if any(k in fn for k in SKIP_NAME_PARTS):
                continue
            src = os.path.join(dirpath, fn)
            rel = os.path.relpath(src, ROOT)
            top = rel.split(os.sep)[0]
            if top in ("_archive", "models"):
                continue
            ext = os.path.splitext(fn)[1].lower()
            if top == "projects":
                ok = want(rel, PROJ_EXT)
            else:
                ok = want(rel, ROOT_EXT) or fn == ".gitignore"
            if not ok:
                continue
            size = os.path.getsize(src)
            if size > 4 * 1024 * 1024:
                skipped_big.append((rel, size))
                continue
            dst = os.path.join(DEST, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            copied += 1

    # 版本信息
    os.makedirs(DEST, exist_ok=True)
    info = os.path.join(DEST, "_归档说明.md")
    with open(info, "w", encoding="utf-8") as f:
        f.write("# 2026-12-04 基线归档\n\n")
        f.write("从 `豆包短剧工厂/` 原样复制的代码、文档、配置快照。\n\n")
        f.write("- 复制时间：%s\n" % datetime.now().strftime("%Y-%m-%d %H:%M"))
        f.write("- 文件数：%d\n" % copied)
        f.write("- 不含：首帧图、成片、音频、日志、`_bak_*` 备份、`models/`、Git 目录\n")
        f.write("- 对照的 Git 提交：a0c0030 / tag v2026.12.04-baseline\n")
        if skipped_big:
            f.write("\n## 超过 4MB 未复制\n")
            for rel, size in skipped_big:
                f.write("- %s（%.1f MB）\n" % (rel, size / 1048576))
    print("复制 %d 个文件 -> %s" % (copied, DEST))
    if skipped_big:
        print("跳过超 4MB：", [r for r, _ in skipped_big])


if __name__ == "__main__":
    main()
