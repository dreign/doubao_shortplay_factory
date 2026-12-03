# -*- coding: utf-8 -*-
"""根目录瘦身：把一次性 / 诊断 / 废弃脚本移进 experiments/，可复用工具移进 tools/。
只移动，不删除；正式模块一律不动（serve/worker 等用 __file__ 当项目根，位置敏感）。"""
import os
import re
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))

KEEP = {  # 必须留在根：被 serve/worker 引用，或启动脚本按根路径调用
    "serve.py", "worker.py", "assets.py", "refcheck.py", "frame_engine.py",
    "asset_gen.py", "dub_engine.py", "script_engine.py", "novel_import.py",
    "story_lint.py", "scheme_lint.py", "h3_lint.py", "compliance.py",
    "continuity.py", "director.py", "shot_gate.py", "sysinfo.py", "new_project.py",
    "批量出缺帧.py", "人物参考图.py",           # 跑E03.ps1 / 跑定型稿.ps1 按根路径调
    "_archive_baseline.py", "_code_audit.py",  # 本次整理用的工具，留着备查
}

TOOLS = {  # 可复用的一次性修复/检查工具
    "fix_refs.py", "fix_anchors.py", "fix_plan_cast.py", "fix_near_contract.py",
    "apply_crop_contract.py", "register_assets.py", "redo_look.py", "plan_reframe.py",
    "detect_bad_frames.py", "list_noperson.py", "qc_look.py", "qc_sheets.py",
    "assets_extract.py", "rewrite_project3.py", "bench_len.py", "bench_len2.py",
}

STAGE = {"_stage_migrate.py", "_stage_fix.py", "_stage_fill.py", "_stage_split.py",
         "_stage_mixed.py", "_stage_cmp.py", "_stage_cmp2.py", "_stage_a.py"}
E31 = {"_e31_accept.py", "_e31_fix.py", "make_e31.py", "_run_e31.py", "_run_e31b.py",
       "_rerun_s11.py", "_rerun_s13.py", "_rerun_3.py"}
P3 = {"_p3_assets.py", "_p3_board.py", "_p3_import.py", "_p3_meta.py",
      "_p3_novel_clean.py", "_p3_preview.py", "_p3_refcheck.py"}


def bucket(fn):
    if fn in KEEP:
        return None
    if fn in TOOLS:
        return "tools"
    if fn in STAGE:
        return "experiments/stage"
    if fn in E31:
        return "experiments/e31"
    if fn in P3:
        return "experiments/p3"
    return "experiments/misc"


def main():
    moved = {}
    for fn in sorted(os.listdir(ROOT)):
        if not fn.endswith(".py"):
            continue
        dst_dir = bucket(fn)
        if not dst_dir:
            continue
        os.makedirs(os.path.join(ROOT, dst_dir), exist_ok=True)
        src, dst = os.path.join(ROOT, fn), os.path.join(ROOT, dst_dir, fn)
        if os.path.exists(dst):
            print("跳过（目标已存在）:", fn)
            continue
        shutil.move(src, dst)
        moved.setdefault(dst_dir, []).append(fn)
    # 运行日志归档
    logdir = os.path.join(ROOT, "_logs")
    os.makedirs(logdir, exist_ok=True)
    n_log = 0
    for fn in os.listdir(ROOT):
        if (fn.startswith("_") or fn.startswith("frames_")) and \
           re.search(r"\.(log|out|err|txt)$", fn) and os.path.isfile(os.path.join(ROOT, fn)):
            dst = os.path.join(logdir, fn)
            if not os.path.exists(dst):
                shutil.move(os.path.join(ROOT, fn), dst)
                n_log += 1
    for d, fs in moved.items():
        print("-> %s  %d 个" % (d, len(fs)))
    print("-> _logs  %d 个日志" % n_log)
    print("根目录剩余 py:", len([f for f in os.listdir(ROOT) if f.endswith(".py")]))


if __name__ == "__main__":
    main()
