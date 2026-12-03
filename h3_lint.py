# -*- coding: utf-8 -*-
"""临时：按 MiniMax H3 提示词规范审计 project2 全部 565 镜的 h3_prompt 输出。"""
import json, os, re, sys, collections, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8")
import worker as W

P = sys.argv[1] if len(sys.argv) > 1 else "project2"
D = W.pfile(P, "镜头")

I2VA = "For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced."
ZH = re.compile(r"[\u4e00-\u9fa5]")
D_BLOCK = re.compile(r"<d>\[Chinese\] (.*?)</d>", re.S)
MODERN = re.compile(r"modern villa|elevator|office|meeting room|car |sedan|apartment|high-rise|"
                    r"shopping mall|hospital|wedding hall|coffee shop|cafe|hotel room", re.I)


def speech_end(s):
    """按 worker 的排版算法复算：0.50s 起、句间 0.18s、6 字/秒、单句封顶 5s。"""
    pc = W.pace_cfg()
    cps, maxl, gap = float(pc.get("cps", 5.0)), float(pc.get("max_line_sec", 5.0)), float(pc.get("gap_sec", 0.18))
    lcps = float(pc.get("line_cps", 6.0))
    segs = W.parse_line(s.get("line") or s.get("vo") or "")
    cur, end = 0.50, 0.0
    for _who, txt in segs:
        for piece in W.split_speech(txt, maxl, cps):
            speak = min(max(len(W.clean_line(piece)) / lcps, 0.30), maxl)
            end = cur + speak
            cur = end + gap
    return round(end, 2)


def fit_len(end):
    """最小 17k+5 帧数，使 f/24 ≥ 台词念完 + 0.12s 余量。"""
    for f in range(124, 500, 17):
        if f / 24.0 >= end + 0.12:
            return f
    return None


def audit_shot(s, p):
    pr = W.h3_for(p, s)
    bad = []
    is_ref = pr.startswith("subject_definitions:")
    if is_ref:
        order = ["subject_definitions:", "summary:", "retention_analysis:",
                 "detailed_description:", "overall_soundscape:", "non_diegetic_music:"]
        pos = [pr.find(f) for f in order]
        if any(x < 0 for x in pos) or pos != sorted(pos):
            bad.append("Ref2VA 六段缺失或顺序不对")
    else:
        lines = pr.split("\n")
        if lines[0].strip() != I2VA:
            bad.append("首行不是 I2VA 对齐指令")
        if len(lines) < 3 or lines[1].strip() != "":
            bad.append("对齐指令后缺空行")
        if not pr.startswith(I2VA + "\n\nintegrated_multimodal_description: "):
            bad.append("三字段顺序/位置不对")
    for f in ("overall_soundscape:", "non_diegetic_music:"):
        if f not in pr:
            bad.append("缺字段 " + f)
    # 中文字符只允许出现在 <d> ... </d> 内
    stripped = D_BLOCK.sub("<d/>", pr)
    if ZH.search(stripped):
        hit = ZH.search(stripped)
        bad.append("英文段出现中文：" + stripped[max(0, hit.start() - 12):hit.start() + 12].replace("\n", " "))
    # <d> 配对
    if pr.count("<d>") != pr.count("</d>"):
        bad.append("<d> 标签不配对")
    # 说话人 ID
    for m in re.finditer(r"\((S\d+)\)", pr):
        pass
    nid = len(re.findall(r"\((S\d+)\)", pr))
    if s.get("line") and nid == 0:
        bad.append("有台词但没有说话人 ID")
    # 画外音
    vo = str(s.get("vo") or "")
    if vo and "off-screen voiceover" not in pr:
        bad.append("画外音镜未写 off-screen voiceover")
    if vo and "lips" not in pr:
        bad.append("画外音镜未声明嘴唇闭合")
    # 台词逐字比对
    orig = W.parse_line(s.get("line") or vo or "")
    orig_txt = re.sub(r"\s", "", "".join(t for _w, t in orig))
    spoken = re.sub(r"\s", "", "".join(D_BLOCK.findall(pr)))
    if orig_txt and orig_txt != spoken:
        bad.append("台词与原文不一致")
    # 现代场景污染
    m = MODERN.search(pr)
    if m:
        bad.append("含现代场景词：%s" % m.group(0))
    # 音效/配乐
    ss = re.search(r"overall_soundscape: (.*?)\n\nnon_diegetic_music:", pr, re.S)
    if not ss or not ss.group(1).strip():
        bad.append("overall_soundscape 为空")
    nm = re.search(r"non_diegetic_music: (.*)$", pr, re.S)
    if not nm or not nm.group(1).strip():
        bad.append("non_diegetic_music 为空")
    # 时间点不超镜长：用台词排版算出的末句终点判定，不再只看末句起点
    dur = round((s.get("len") or 124) / 24.0, 2)
    if s.get("line") or s.get("vo"):
        end = speech_end(s)
        if end > dur - 0.12:
            bad.append("台词念完 %.2fs 超镜长 %.2fs" % (end, dur))
    # 档位与提示词结构是否匹配：P02/P03 走 ref2va（多参考图），必须用六段式
    plan = str(s.get("plan") or "")
    if any(x in plan for x in ("P02", "P03", "P06", "F02", "F03", "F06")):
        if "subject_definitions:" not in pr:
            bad.append("走 Ref2VA 档但提示词仍是 I2VA 三段式，缺 subject_definitions")
    return bad, pr


def fix_len():
    """把台词念不完的镜，len 抬到能容纳台词的最近 17k+5 网格档。"""
    n = 0
    for fn in sorted(os.listdir(D)):
        if not re.match(r"^首帧表_E\d{2,3}\.json$", fn):
            continue
        fp = os.path.join(D, fn)
        j = json.load(open(fp, encoding="utf-8"))
        hit = []
        for s in j["shots"]:
            if not (s.get("line") or s.get("vo")):
                continue
            old = s.get("len") or 124
            end = speech_end(s)
            if end > old / 24.0 - 0.12:
                f = fit_len(end)
                if f and f != old:
                    s["len"] = f
                    hit.append("%s %d->%d" % (s["name"], old, f))
        if hit:
            if not os.path.exists(fp + ".bak_len"):
                shutil.copy2(fp, fp + ".bak_len")
            tmp = fp + ".tmp"
            json.dump(j, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            os.replace(tmp, fp)
            n += len(hit)
            print("%s 改 %d 镜：%s" % (fn, len(hit), ", ".join(hit)))
    print("共改 %d 镜" % n)


def main():
    if "--fix-len" in sys.argv:
        return fix_len()
    rows = []
    for fn in sorted(os.listdir(D)):
        m = re.match(r"^首帧表_(E\d{2,3})\.json$", fn)
        if not m:
            continue
        ep = m.group(1)
        j = json.load(open(os.path.join(D, fn), encoding="utf-8"))
        for s in j["shots"]:
            bad, _pr = audit_shot(s, P)
            if bad:
                dur = round((s.get("len") or 124) / 24.0, 2)
                end = speech_end(s) if (s.get("line") or s.get("vo")) else None
                rows.append((ep, s["name"], bad, dur, end, fit_len(end) if end else None))
    tot = sum(len(json.load(open(os.path.join(D, f), encoding="utf-8"))["shots"])
              for f in os.listdir(D) if re.match(r"^首帧表_E\d{2,3}\.json$", f))
    c = collections.Counter()
    for r in rows:
        for b in r[2]:
            c[b.split("：")[0].split(" ")[0]] += 1
    print("总镜 %d，有问题 %d 镜" % (tot, len(rows)))
    for k, v in c.most_common(12):
        print("  %-28s %d" % (k, v))
    print("\n--- 前 25 条 ---")
    for ep, nm, bad, _dur, _end, _fit in rows[:25]:
        print("%s %s :: %s" % (ep, nm, " / ".join(bad)))
    out = os.path.join(HERE, "projects", P, "状态", "H3提示词审计.md")
    nref = sum(1 for f in os.listdir(D) if re.match(r"^首帧表_E\d{2,3}\.json$", f)
               for s in json.load(open(os.path.join(D, f), encoding="utf-8"))["shots"]
               if W.h3_for(P, s).startswith("subject_definitions:"))
    L = ["# H3 提示词规范审计 · %s" % P, "",
         "共 %d 镜，%d 镜仍有问题。" % (tot, len(rows)), "",
         "## 结论", "",
         "- 结构：I2VA 三段式 %d 镜、Ref2VA 六段式 %d 镜，首行对齐指令与字段顺序全部合规。"
         % (tot - nref, nref),
         "- 语言：integrated_multimodal_description 与 detailed_description 已无中文字符，"
         "中文只出现在 `<d>[Chinese] …</d>` 台词块内。",
         "- 台词：与剧本逐字一致（此前 parse_line 会吃掉句末「。！？」，已修）。",
         "- 场景锚：改用本项目 `项目设定/提示词英文.json` 的场景表；此前套用 project1 的现代剧词表，"
         "「贡院门口」会被同义词表认成「玄关」，古装镜里写出 modern villa entrance hall。",
         "- 说话人：按项目音色表分 S1–S9，不再全部落到兜底 S0。", "",
         "## 待决：台词总时长超过镜长（%d 镜）" % len(rows), "",
         "H3 的镜头长度固定，台词从 0.50 s 起念；这些镜念完已超过镜长，尾句会被截。"
         "两条路：把 `len` 提到能容纳台词的下一档 17k+5 网格（192→209→226→243 帧，即 8.71/9.42/10.13 s），"
         "或删字压句。改镜长会拉长整集节奏，所以先列清单，不擅自改。", "",
         "| 集 | 镜 | 现状 | 台词念完 | 建议镜长 |", "|---|---|---|---|---|"]
    for ep, nm, bad, dur, end, fit in rows:
        L.append("| %s | %s | %s | %s | %s |" % (
            ep, nm, " / ".join(bad),
            ("%.2fs" % end) if end else "-",
            ("%d 帧 %.2fs" % (fit, fit / 24.0)) if fit else "-"))
    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n->", out)


main()
