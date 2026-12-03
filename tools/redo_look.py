# -*- coding: utf-8 -*-
"""按造型质检清单重做：把 E03–E15 中“苏念念旧造型”的首帧与预览归档，再逐集走 direct_preview 补渲。
- 只归档不删：备份到 产出\备份\造型重做_<时间戳>\<集>\
- 每集跑完 direct_preview（补帧→出片→配音→拼片→质检→烧字幕）
用法：python redo_look.py [--dry] [E03,E04,...]
"""
import json, os, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(HERE, "projects", "project1")
PY = sys.executable
WORKER = os.path.join(HERE, "worker.py")
STAMP = time.strftime("%Y%m%d_%H%M%S")
BAK = os.path.join(PROJ, "产出", "备份", "造型重做_" + STAMP)
qc = json.load(open(os.path.join(PROJ, "状态", "造型质检.json"), encoding="utf-8"))
shots = [r for r in qc["suspects"] if r["ep"] not in ("E01", "E02")]
if len(sys.argv) > 2 and "E" in sys.argv[2]:
    keep = set(sys.argv[2].split(","))
    shots = [r for r in shots if r["ep"] in keep]
dry = "--dry" in sys.argv
eps = sorted({r["ep"] for r in shots})
print("待重做 %d 镜 / %d 集：%s" % (len(shots), len(eps), "、".join(eps)))
moved = []
for r in shots:
    ep, name = r["ep"], r["shot"]
    fr = os.path.join(PROJ, "镜头", "首帧", "首帧_%s.png" % name)
    pv = os.path.join(PROJ, "产出", "预览", ep, name + ".mp4")
    d = os.path.join(BAK, ep)
    for src in (fr, pv):
        if os.path.exists(src):
            moved.append((ep, os.path.basename(src)))
            if not dry:
                os.makedirs(d, exist_ok=True)
                shutil.move(src, os.path.join(d, os.path.basename(src)))
print("已归档 %d 个文件 ->" % len(moved), BAK)
if dry:
    sys.exit(0)
os.makedirs(BAK, exist_ok=True)
open(os.path.join(BAK, "清单.json"), "w", encoding="utf-8").write(
    json.dumps({"at": STAMP, "shots": [r["shot"] for r in shots], "moved": moved}, ensure_ascii=False, indent=1))
os.makedirs(os.path.join(HERE, "日志"), exist_ok=True)
log = open(os.path.join(HERE, "日志", "redo_look.out"), "a", encoding="utf-8")
for ep in eps:
    log.write("\n=== %s %s ===\n" % (time.strftime("%H:%M:%S"), ep)); log.flush()
    p = subprocess.run([PY, WORKER, "project1", "direct_preview", ep],
                       cwd=HERE, capture_output=True, text=True, encoding="utf-8", errors="replace")
    log.write(p.stdout[-4000:] + "\n" + p.stderr[-2000:] + "\n"); log.flush()
    print(ep, "rc", p.returncode)
log.close()
print("全部结束", time.strftime("%Y-%m-%d %H:%M:%S"))
