# -*- coding: utf-8 -*-
"""发布合规包：AI 生成内容标识（显式+隐式）＋ 平台红线自检。

依据
----
- 《人工智能生成合成内容标识办法》（国信办通字〔2025〕2 号，2025-09-01 施行）
  第四条：视频应在起始画面添加显著显式标识，可在末尾和中间适当位置添加；
  第五条：文件元数据中应添加隐式标识，字段名须含 "AIGC"。
- 《微短剧发展管理办法》（广电总局令第 16 号）第二十五条、第二十六条。
- 平台口径（2026-12）：炫富拜金、擦边、重生/萌宝/团宠等题材收紧。

用法
----
    python compliance.py scan  project1                  # 全剧剧本红线扫描
    python compliance.py scan  project1 E11 E14          # 指定集
    python compliance.py stamp project1 E01 preview      # 出发布版成片
    python compliance.py stamp project1 E01 final --no 网剧审字(2026)第000000号
"""

import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = "project1"

# ---------------------------------------------------------------- 红线词表
# 只做提示，不阻断。命中不等于违规，但发布前要过一眼。
RULES = [
    ("炫富拜金", 3, [
        r"黑卡", r"随便刷", r"私人飞机", r"游艇", r"身家", r"首富",
        r"[一二三四五六七八九十百千]+个?亿", r"亿\b", r"三十万", r"百万",
        r"千万", r"别墅", r"豪车", r"彩礼", r"支票", r"包场", r"包一天",
        r"全城最贵", r"最贵",
    ]),
    ("擦边亲密", 3, [
        r"吻", r"床(?!边|头|单)", r"睡衣", r"浴", r"裸", r"解扣",
        r"贴上来", r"胸口", r"腿",
    ]),
    ("暴力胁迫", 2, [
        r"巴掌", r"跪下", r"打死", r"血", r"掐", r"摔门", r"砸",
    ]),
    ("题材同质化", 1, [
        r"重生", r"穿越", r"萌宝", r"团宠", r"带球跑", r"先婚后爱",
        r"契约婚姻", r"五年协议", r"协议结婚",
    ]),
]

# 合规要点清单（人工确认项）
CHECKLIST = [
    ("显式标识", "成片起始画面有「AI 生成」角标，位置显著、字号不刻意缩小"),
    ("隐式标识", "mp4 元数据含 AIGC 字段（compliance.py stamp 已自动写入）"),
    ("片头备案号", "上线版片头标注《网络剧片发行许可证》或备案号"),
    ("金额弱化", "「三十万/一百三十亿」等数字尽量转为「一笔钱」「一张卡」的表述"),
    ("合同展示", "协议/合同类特写避免出现可被模仿的完整条款版式"),
    ("未成年人", "无未成年角色参与婚恋、暴力情节"),
]

# 规则真源：合规规则.json（缺失或损坏时回退到上面的 RULES）
RULE_FILE = os.path.join(HERE, "合规规则.json")


def load_rules():
    try:
        with open(RULE_FILE, encoding="utf-8") as f:
            d = json.load(f)
        rules = [(r["cat"], r.get("weight", 1), list(r["patterns"])) for r in d["rules"]]
        return rules or RULES
    except Exception:
        return RULES


def proj_dir(p=PROJ):
    return os.path.join(HERE, "projects", p)


def recipes():
    with open(os.path.join(HERE, "recipes.json"), encoding="utf-8") as f:
        return json.load(f)


def ep_dirs(p=PROJ):
    d = os.path.join(proj_dir(p), "剧本")
    if not os.path.isdir(d):
        return []
    out = []
    for name in sorted(os.listdir(d)):
        if re.match(r"^EP\d{3}$", name):
            out.append(name)
    return out


def ep_text(p, ep):
    d = os.path.join(proj_dir(p), "剧本", ep)
    for fn in ("剧本_v2.md", "剧本.md"):
        f = os.path.join(d, fn)
        if os.path.exists(f):
            with open(f, encoding="utf-8") as fh:
                return fn, fh.read()
    return None, ""


def scan(p=PROJ, eps=None):
    """扫剧本红线，返回 {ep: {cat: [{line, word, text}]}} 与统计。"""
    eps = eps or ep_dirs(p)
    rules = load_rules()
    result, totals = {}, {}
    for ep in eps:
        fn, text = ep_text(p, ep)
        if not text:
            continue
        hits = {}
        for i, line in enumerate(text.split("\n"), 1):
            if not line.strip() or line.startswith("#") or line.startswith(">"):
                continue
            for cat, weight, pats in rules:
                for pat in pats:
                    m = re.search(pat, line)
                    if m:
                        hits.setdefault(cat, []).append({
                            "line": i, "word": m.group(0),
                            "text": line.strip()[:56],
                        })
                        break
        result[ep] = {"doc": fn, "hits": hits}
        for cat in hits:
            totals[cat] = totals.get(cat, 0) + len(hits[cat])
    return {"eps": result, "totals": totals}


def scan_md(res):
    L = ["# 平台红线扫描（剧本层）", ""]
    L.append("依据 2026-12 平台口径与《微短剧发展管理办法》第二十五条。")
    L.append("**命中不等于违规**，只标出发布前需要过一眼的位置。")
    L.append("")
    if res["totals"]:
        L.append("## 汇总")
        L.append("")
        L.append("| 类别 | 命中行数 |")
        L.append("|---|---|")
        for cat, n in sorted(res["totals"].items(), key=lambda x: -x[1]):
            L.append("| %s | %d |" % (cat, n))
        L.append("")
    L.append("## 逐集")
    L.append("")
    for ep, d in res["eps"].items():
        hits = d["hits"]
        n = sum(len(v) for v in hits.values())
        L.append("### %s（%s）· %d 处" % (ep, d["doc"], n))
        L.append("")
        if not n:
            L.append("无命中。")
            L.append("")
            continue
        for cat, items in hits.items():
            L.append("- **%s**：%s" % (cat, "、".join("%s(L%d)" % (i["word"], i["line"]) for i in items[:6])))
        L.append("")
    L.append("## 发布前人工确认")
    L.append("")
    for k, v in CHECKLIST:
        L.append("- [ ] **%s**：%s" % (k, v))
    L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------- 成片标识
def _ff():
    return recipes().get("ffmpeg") or "ffmpeg"


def _fontfile():
    for f in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc",
              "C:/Windows/Fonts/simhei.ttf"):
        if os.path.exists(f):
            return f
    return None


def stamp(p=PROJ, ep="E01", tier="preview", label="AI 生成", no=None,
          head_sec=3.0, tail_sec=3.0):
    """给成片加显式标识角标 + AIGC 元数据，输出 *_发布版.mp4。"""
    folder = "正式" if tier in ("final", "正式") else "预览"
    src = os.path.join(proj_dir(p), "产出", "成片", "%s_%s.mp4" % (ep, folder))
    if not os.path.exists(src):
        raise SystemExit("找不到成片：%s" % src)
    out = os.path.join(proj_dir(p), "产出", "成片", "%s_%s_发布版.mp4" % (ep, folder))

    font = _fontfile()
    esc = lambda s: s.replace("\\", "/").replace(":", "\\:")
    parts = []
    # 起始画面：显著位置（右上），持续 head_sec
    if font:
        parts.append(
            "drawtext=fontfile='%s':text='%s':fontsize=26:fontcolor=white@0.92:"
            "box=1:boxcolor=black@0.38:boxborderw=8:x=w-tw-26:y=40:"
            "enable='lte(t,%.1f)'" % (esc(font), label, head_sec))
    # 末尾再现
    if font:
        parts.append(
            "drawtext=fontfile='%s':text='%s':fontsize=26:fontcolor=white@0.92:"
            "box=1:boxcolor=black@0.38:boxborderw=8:x=w-tw-26:y=40:"
            "enable='gte(t,%.1f)'" % (esc(font), label, max(0.0, _dur(src) - tail_sec)))
    # 片头备案号（可选）
    if no and font:
        parts.append(
            "drawtext=fontfile='%s':text='%s':fontsize=18:fontcolor=white@0.85:"
            "box=1:boxcolor=black@0.32:boxborderw=6:x=(w-tw)/2:y=h-th-70:"
            "enable='lte(t,%.1f)'" % (esc(font), no, head_sec))

    cmd = [_ff(), "-y", "-hide_banner", "-loglevel", "error", "-i", src]
    if parts:
        cmd += ["-vf", ",".join(parts)]
    else:
        cmd += ["-c:v", "copy"]
    cmd += [
        "-c:a", "copy",
        "-metadata", "AIGC=1",
        "-metadata", "AIGC_Label=%s" % label,
        "-metadata", "AIGC_Producer=DoubaoShortDramaFactory",
        "-metadata", "comment=本视频由人工智能生成合成，已按《人工智能生成合成内容标识办法》添加标识",
        "-movflags", "+faststart+use_metadata_tags",
        out,
    ]
    r = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("标识失败：" + (r.stderr or "")[-400:])
    return out


def _dur(path):
    r = subprocess.run([_ff(), "-hide_banner", "-i", path],
                       capture_output=True, encoding="utf-8", errors="ignore")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr or "")
    if not m:
        return 0.0
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def verify(path):
    """检查标识是否真的进了文件。"""
    r = subprocess.run([_ff(), "-hide_banner", "-i", path],
                       capture_output=True, encoding="utf-8", errors="ignore")
    t = r.stderr or ""
    meta = {k: v for k, v in re.findall(r"^\s{4}([A-Za-z_]+)\s*:\s*(.+)$", t, re.M)}
    return {
        "aigc": meta.get("AIGC"),
        "label": meta.get("AIGC_Label"),
        "producer": meta.get("AIGC_Producer"),
        "has_aigc_field": "AIGC" in t,
        "dur": _dur(path),
    }


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    cmd = a[0]
    if cmd == "scan":
        p = a[1] if len(a) > 1 else PROJ
        eps = a[2:] or None
        res = scan(p, eps)
        md = scan_md(res)
        out = os.path.join(proj_dir(p), "状态", "合规扫描_全剧.md")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(md)
        print(md)
        print("\n-> %s" % out)
    elif cmd == "stamp":
        p = a[1] if len(a) > 1 else PROJ
        ep = a[2] if len(a) > 2 else "E01"
        tier = a[3] if len(a) > 3 else "preview"
        no = None
        if "--no" in a:
            no = a[a.index("--no") + 1]
        out = stamp(p, ep, tier, no=no)
        print("-> %s" % out)
        print(json.dumps(verify(out), ensure_ascii=False, indent=1))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
