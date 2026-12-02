# -*- coding: utf-8 -*-
"""一次把「画面自带字幕」检测补跑完整集，供 qc / 烧录门禁复用。
用法：python 工具/baked_check.py project1 E02      （不带集号就只跑 E01、E02 这类已有成片的集）
说明：image-ocr 是云端能力，必须在 agent 会话里跑；控制台作业进程没有会话凭证会失败，
      所以这个脚本的定位就是“作业跑不动时手动补一脚”，结果写 状态/baked_<EP>.json。
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import worker


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else "project1"
    eps = [sys.argv[2]] if len(sys.argv) > 2 else None
    spec_dir = os.path.join(worker.proj_dir(p), "镜头")
    if not eps:
        eps = sorted(f[len("首帧表_"):-5] for f in os.listdir(spec_dir) if f.startswith("首帧表_"))
    for ep in eps:
        shots = worker.shots_of(p, ep)
        if not shots:
            print("%s 没有首帧表，跳过" % ep)
            continue
        first = worker.pfile(p, "产出", "正式", ep, shots[0]["name"] + ".mp4")
        if not os.path.exists(first):
            print("%s 还没有正式档镜头，跳过" % ep)
            continue
        r = worker.baked_text_check(p, ep, shots)
        fp = worker.pfile(p, "状态", "baked_%s.json" % ep)
        if r.get("errors") and not r.get("baked"):
            print("%s 检测失败（OCR 不可用）：%s" % (ep, r.get("err", "")[:120]))
            continue
        json.dump(r, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("%s 检测完成：%d 镜，命中 %s" % (ep, r["shots"], json.dumps(r["baked"], ensure_ascii=False)))


if __name__ == "__main__":
    main()
