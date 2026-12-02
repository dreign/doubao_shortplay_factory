"""豆包短剧工厂 · 剧本引擎

纯标准库。负责：
1. 解析 Markdown 剧本（集标题 / 场次 / 镜头块 / 台词 / 动作 / 标注）；
2. 剧本质检：结构、时间线、爽点、伏笔、世界观、人物声口、连续性；
3. 规则化润色建议（可逐条应用），不做不可控的整篇重写；
4. 保存备份 / 历史恢复。

设计原则：
- 只认稿子里写出来的东西，不猜测作者意图；拿不准的统一标“疑似/建议”。
- 所有问题都带 1-based 行号，前端可以直接跳到编辑器对应行。
- 单集质检可以独立跑；全剧质检用同一套口径，额外做跨集伏笔与设定冲突。
"""
import difflib
import json
import os
import re
import shutil
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ_ROOT = os.path.join(HERE, "projects")

TIME_WORDS = {
    "清晨": 6, "早晨": 7, "早上": 8, "上午": 9, "中午": 12, "正午": 12,
    "午后": 14, "下午": 15, "傍晚": 18, "黄昏": 18, "晚上": 20, "夜": 21,
    "夜晚": 21, "深夜": 23, "凌晨": 1,
}
TIME_LABEL = {v: k for k, v in TIME_WORDS.items()}

HOOK_WORDS = (
    "协议", "契约", "结婚", "离婚", "五年", "三十万", "CEO", "总裁", "董事长",
    "死", "滚", "分手", "打掉", "怀孕", "身世", "复仇", "婚礼", "彩礼", "黑卡",
    "跪下", "巴掌", "开除", "解约", "车祸", "病", "抢救", "失踪", "绑架", "遗嘱",
    "股权", "私生", "亲生", "假结婚", "真结婚", "秘密", "明天", "车在门口",
)

# (类型, 正则, 权重)
PAYOFF_PATTERNS = [
    ("身份/地位", r"CEO|总裁|董事长|继承人|少爷|千金|首富|顾氏|集团|豪门|股东|董事会", 8),
    ("金钱/资产", r"黑卡|余额|百万|千万|亿|别墅|豪车|彩礼|三十万|房子|车子|存款|支票", 7),
    ("契约/婚姻", r"协议|契约|结婚|离婚|民政局|领证|五年|期满|婚约|婚礼", 6),
    ("打脸/反击", r"打脸|跪下|巴掌|滚|闭嘴|开除|解约|翻脸|谁给的胆子|算什么东西|凭什么", 8),
    ("偏爱/护短", r"我的人|护着|动她|谁敢|命|迟早要叫|别这么叫|她是我的", 7),
    ("反转/揭示", r"其实|原来|竟然|没想到|真正|身世|亲生|私生|假结婚|真结婚|秘密", 6),
    ("危机/悬念", r"车祸|病|住院|绑架|流产|失踪|死|药|检查单|孕检|遗嘱|股权|监控", 5),
    ("亲密/吃醋", r"抱|吻|怀孕|孩子|吃醋|情敌|未婚妻|前女友|相亲", 5),
]

FORESHADOW_BUILTIN = [
    "名片", "协议", "黑卡", "结婚证", "手机", "外套", "咖啡", "拿铁", "照片",
    "录音", "钥匙", "药", "检查单", "孕检", "股权", "遗嘱", "日记", "视频",
    "监控", "车牌", "戒指", "项链", "工牌", "合同", "支票", "请柬", "寿宴",
    "车", "房", "语音", "红包", "病历", "B超单",
]
# 只有这些才值得当“剧情伏笔”追问回收；杯子、外套这类生活道具不追
PLOT_MOTIFS = {"名片", "协议", "黑卡", "结婚证", "照片", "录音", "药", "检查单",
               "孕检", "股权", "遗嘱", "日记", "视频", "监控", "戒指", "项链",
               "工牌", "合同", "支票", "请柬", "病历", "B超单"}

WRITTEN_WORDS = ("然而", "因此", "此外", "颇为", "已然", "并未", "便于")
ON_NOSE_WORDS = ("因为", "所以", "其实我", "你知道", "我早就", "我是为了", "我这样做",
                 "也就是说", "我之所以", "就是为了")
STATIC_WORDS = ("坐着", "站着", "看着", "沉默", "没有动", "没动", "不动", "停住")

BAN_PUNCT = "，。！？、,?!…—　“”\"'‘’：:；;（）()《》<>【】[]·｜|"


def pdir(p):
    return os.path.join(PROJ_ROOT, p)


def ep_dir(p, ep):
    try:
        return os.path.join(pdir(p), "剧本", "EP%03d" % int(str(ep).lstrip("Ee")))
    except Exception:
        return os.path.join(pdir(p), "剧本", str(ep))


def safe_doc(doc):
    doc = str(doc or "剧本").strip()
    if doc.endswith(".md"):
        doc = doc[:-3]
    if "/" in doc or "\\" in doc or ".." in doc or doc in ("", "."):
        raise ValueError("文档名不合法")
    return doc


def doc_path(p, ep, doc):
    doc = safe_doc(doc)
    if doc == "合集":
        return os.path.join(pdir(p), "剧本", "剧本合集.md")
    return os.path.join(ep_dir(p, ep), doc + ".md")


def list_docs(p, ep):
    d = ep_dir(p, ep)
    if not os.path.isdir(d):
        return []
    docs = []
    for f in sorted(os.listdir(d)):
        if f.lower().endswith(".md"):
            nm = f[:-3]
            if nm == "视觉设定":
                continue
            docs.append({"doc": nm, "file": f, "preferred": nm in ("剧本", "剧本_v2")})
    # 优先正稿；有 v2 时把 v2 排前面，方便直接打开电影版
    docs.sort(key=lambda x: (0 if x["doc"] == "剧本_v2" else 1 if x["doc"] == "剧本" else 2, x["doc"]))
    return docs


def read_text(p, ep, doc):
    fp = doc_path(p, ep, doc)
    if not os.path.exists(fp):
        raise FileNotFoundError("没有剧本：" + doc)
    return open(fp, encoding="utf-8").read().replace("\r\n", "\n").replace("\r", "\n"), fp


def backup_dir(p, ep):
    d = os.path.join(ep_dir(p, ep), "历史")
    os.makedirs(d, exist_ok=True)
    return d


def save_text(p, ep, doc, text, note=""):
    """保存正稿；每次保存前把旧稿放进 剧本/EPxxx/历史/。"""
    fp = doc_path(p, ep, doc)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    bak = ""
    if os.path.exists(fp):
        old = open(fp, encoding="utf-8").read()
        if old != text:
            bd = backup_dir(p, ep)
            stem = "%s_%s" % (safe_doc(doc), time.strftime("%Y%m%d_%H%M%S"))
            bak = os.path.join(bd, stem + ".md")
            n = 1
            while os.path.exists(bak):
                bak = os.path.join(bd, "%s_%d.md" % (stem, n))
                n += 1
            shutil.copyfile(fp, bak)
    tmp = fp + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("\r\n", "\n").replace("\r", "\n"))
    os.replace(tmp, fp)
    # 保存备注单独记一条，便于回溯“为什么改”
    if note.strip():
        bd = backup_dir(p, ep)
        with open(os.path.join(bd, "_修改记录.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "doc": safe_doc(doc),
                                "note": note.strip(), "backup": os.path.basename(bak) if bak else ""},
                               ensure_ascii=False) + "\n")
    return {"path": os.path.relpath(fp, pdir(p)).replace("\\", "/"),
            "backup": os.path.relpath(bak, pdir(p)).replace("\\", "/") if bak else "",
            "bytes": os.path.getsize(fp), "at": time.strftime("%Y-%m-%d %H:%M:%S")}


def history(p, ep, doc=None):
    bd = backup_dir(p, ep)
    rows = []
    for f in sorted(os.listdir(bd), reverse=True):
        if not f.lower().endswith(".md"):
            continue
        if doc and not f.startswith(safe_doc(doc) + "_"):
            continue
        fp = os.path.join(bd, f)
        rows.append({"file": f, "bytes": os.path.getsize(fp),
                     "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(fp)))})
    return rows[:40]


def restore(p, ep, doc, file):
    bd = backup_dir(p, ep)
    name = os.path.basename(str(file or ""))
    fp = os.path.join(bd, name)
    if not os.path.exists(fp) or not name.lower().endswith(".md"):
        raise FileNotFoundError("没有这个历史版本")
    text = open(fp, encoding="utf-8").read()
    save_text(p, ep, doc, text, note="从历史版本恢复：" + name)
    return text


# ---------------- 解析 ----------------

SCENE_RE = re.compile(r"^##\s+(EP\d{3}-SC\d{3})\s*(内|外|内景|外景)?\s*[·\.]\s*(.*?)\s*[·\.]\s*(.*)$")
SHOT_RE = re.compile(r"^\*\*\s*(S\d{2,3})\s*[｜|]\s*(.*?)\s*\*\*$")
TITLE_RE = re.compile(r"^#\s+(EP\d{3})\s*(.*)$")
DIALOGUE_RE = re.compile(
    r"^(?:\[(OS|VO|OS/VO|画外音|心声|旁白)\]\s*)?(?:[-*]\s*)?"
    r"([^：:\n\[\]]{1,16})(?:[（(]([^）)]*)[）)])?[：:]\s*(.*)$"
)
NOTE_RE = re.compile(r"^[\[［](\S+?)[\]］]\s*(.*)$")


def cp(s):
    """去掉标点与空白后的字数。"""
    return re.sub("[" + re.escape(BAN_PUNCT) + r"\s]", "", str(s or ""))


def parse_script(text, ep=None):
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    out = {"ep": ep, "title": "", "lines": [], "scenes": [], "shots": [], "issues": []}
    scene = None
    shot = None
    for i, raw in enumerate(lines, 1):
        line = raw.strip()
        rec = {"i": i, "line": i, "raw": raw, "text": line, "kind": "blank", "speaker": "",
               "mode": "", "body": "", "scene": scene["id"] if scene else "", "shot": shot["id"] if shot else ""}
        if not line:
            out["lines"].append(rec)
            continue
        m = TITLE_RE.match(line)
        if m:
            rec["kind"] = "title"
            rec["body"] = m.group(2).strip()
            if not out["title"]:
                out["title"] = m.group(2).strip()
                out["ep"] = m.group(1)
            out["lines"].append(rec)
            continue
        m = SCENE_RE.match(line)
        if m:
            place = m.group(3).strip()
            time_s = m.group(4).strip()
            clock = None
            for k, v in TIME_WORDS.items():
                if k in time_s:
                    clock = v
                    break
            scene = {"id": m.group(1), "int_ext": m.group(2) or "", "place": place,
                     "time": time_s, "clock": clock, "line": i, "shots": [], "lines": [],
                     "characters": []}
            shot = None
            out["scenes"].append(scene)
            rec.update(kind="scene", body=line.lstrip("#").strip(), scene=scene["id"])
            out["lines"].append(rec)
            continue
        m = SHOT_RE.match(line)
        if m:
            sid, desc = m.group(1), m.group(2).strip()
            shot = {"id": sid, "desc": desc, "scene": scene["id"] if scene else "", "line": i,
                    "lines": [], "sec": None}
            if scene:
                scene["shots"].append(shot)
            out["shots"].append(shot)
            rec.update(kind="shot", body=desc, shot=sid)
            out["lines"].append(rec)
            continue
        if line.startswith(">"):
            rec.update(kind="note", body=line.lstrip(">").strip())
            out["lines"].append(rec)
            continue
        m = DIALOGUE_RE.match(line)
        # 先判台词：允许 [OS]/[VO] 这类画外音；[画面文字]/[SFX]/[转场] 不会被这条正则匹配
        if m and len(cp(m.group(4))) >= 1:
            who = m.group(2).strip()
            who = re.sub(r"[（(].*?[）)]$", "", who).strip()   # “苏念念（没接）”只留名字
            mode = m.group(1) or ""
            body = m.group(4).strip()
            # “五年。期满。”这种没有冒号的行会被当动作，不会误判
            rec.update(kind="dialogue", speaker=who, mode=mode, body=body, act=m.group(3) or "")
            if scene:
                scene["lines"].append(rec)
                if who not in scene["characters"]:
                    scene["characters"].append(who)
            if shot:
                shot["lines"].append(rec)
            out["lines"].append(rec)
            continue
        m = NOTE_RE.match(line)
        if m:
            tag, body = m.group(1), m.group(2).strip()
            rec.update(kind="note", body=body, mode=tag)
            if scene:
                scene["lines"].append(rec)
            if shot:
                shot["lines"].append(rec)
            out["lines"].append(rec)
            continue
        rec.update(kind="action", body=line)
        if scene:
            scene["lines"].append(rec)
        if shot:
            shot["lines"].append(rec)
        out["lines"].append(rec)
    # 估算：有首帧表时由外部注入；这里先用文本估算
    for sc in out["scenes"]:
        sc["dialogue_chars"] = sum(len(cp(x["body"])) for x in sc["lines"] if x["kind"] == "dialogue")
        sc["action_chars"] = sum(len(cp(x["body"])) for x in sc["lines"] if x["kind"] == "action")
        sc["est"] = round(max(2.0, sc["dialogue_chars"] / 5.0 + sc["action_chars"] / 8.0), 1)
    out["est"] = round(sum(sc["est"] for sc in out["scenes"]), 1)
    out["dialogue_chars"] = sum(len(cp(x["body"])) for x in out["lines"] if x["kind"] == "dialogue")
    out["action_chars"] = sum(len(cp(x["body"])) for x in out["lines"] if x["kind"] == "action")
    if ep:
        out["ep"] = ep
    return out


def _shot_lens(p, ep):
    """首帧表 → S01: 5.17 秒。剧本里的 S 号与镜头名对齐。"""
    fp = os.path.join(pdir(p), "镜头", "首帧表_%s.json" % ep)
    if not os.path.exists(fp):
        return {}
    try:
        d = json.load(open(fp, encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for s in d.get("shots", []):
        m = re.search(r"S(\d{2,3})", str(s.get("name") or ""))
        if m:
            out["S" + m.group(1)] = round(float(s.get("len", 124)) / 24.0, 2)
    return out


# ---------------- 质检 ----------------

def _find_patterns(lines, patterns):
    hits = []
    for rec in lines:
        if rec["kind"] not in ("dialogue", "action"):
            continue
        body = rec.get("body") or ""
        for label, pat, weight in patterns:
            if re.search(pat, body, re.I):
                hits.append({"type": label, "line": rec["line"], "text": body[:90], "weight": weight})
    # 同一行同一类型只留一条
    seen, out = set(), []
    for h in hits:
        k = (h["line"], h["type"])
        if k not in seen:
            seen.add(k)
            out.append(h)
    return out


def _hook_strength(text, words, strong_chars=80):
    pos = -1
    hit = ""
    for w in words:
        k = text.find(w)
        if k >= 0 and (pos < 0 or k < pos):
            pos, hit = k, w
    if pos < 0:
        return ("none", 0, "")
    return ("strong" if pos <= strong_chars else "weak", pos, hit)


def _timeline(parsed, lens):
    rows = []
    total = 0.0
    prev_clock = None
    for si, sc in enumerate(parsed["scenes"]):
        secs = []
        if sc["shots"]:
            for sh in sc["shots"]:
                sec = lens.get(sh["id"]) or round(max(1.5, sum(
                    (len(cp(x["body"])) / 5.0 if x["kind"] == "dialogue" else len(cp(x["body"])) / 8.0)
                    for x in sh["lines"]) or 2.0), 1)
                sh["sec"] = sec
                secs.append(sec)
                rows.append({"kind": "shot", "scene": sc["id"], "shot": sh["id"], "desc": sh["desc"],
                             "sec": sec, "at": round(total, 1), "clock": sc["clock"], "time": sc["time"],
                             "line": sh["line"]})
                total += sec
        else:
            sec = sc["est"]
            secs.append(sec)
            rows.append({"kind": "scene", "scene": sc["id"], "shot": "", "desc": sc["place"],
                         "sec": sec, "at": round(total, 1), "clock": sc["clock"], "time": sc["time"],
                         "line": sc["line"]})
            total += sec
        sc["sec"] = round(sum(secs), 1)
        sc["at"] = round(total - sc["sec"], 1)
    # 时间倒退
    issues = []
    for si, sc in enumerate(parsed["scenes"]):
        if sc["clock"] is None:
            issues.append({"level": "info", "cat": "时间线", "line": sc["line"],
                           "msg": "场次「%s」没有可识别的时间标识（上午/午后/夜…）" % sc["id"],
                           "fix": "在场景标题末尾补时间标识，例如「· 午后」"})
        elif prev_clock is not None and sc["clock"] < prev_clock:
            issues.append({"level": "warn", "cat": "时间线", "line": sc["line"],
                           "msg": "时间从 %s 倒退到 %s，但中间没有明确的跨日/转场说明" % (
                               TIME_LABEL.get(prev_clock, prev_clock), sc["time"]),
                           "fix": "补「[转场] 次日」或把场次改成顺时序"})
        prev_clock = sc["clock"]
    # 连续同场景
    run = 1
    for i in range(1, len(parsed["scenes"])):
        if parsed["scenes"][i]["place"] == parsed["scenes"][i - 1]["place"]:
            run += 1
            if run >= 4:
                issues.append({"level": "info", "cat": "时间线", "line": parsed["scenes"][i]["line"],
                               "msg": "连续 %d 场都在「%s」，空间没有变化" % (run, parsed["scenes"][i]["place"]),
                               "fix": "中间插一场换空间的动作/信息场，或合并场次"})
                run = 1
        else:
            run = 1
    return rows, round(total, 1), issues


def _foreshadow(parsed, corpus, all_eps, p=""):
    """corpus: {ep: text}；当前集也在这份里。返回物件/信息伏笔，不硬猜因果。"""
    motifs = list(FORESHADOW_BUILTIN)
    # 从资产索引补充道具名
    try:
        idx = json.load(open(os.path.join(pdir(p), "资产", "资产索引.json"), encoding="utf-8"))
    except Exception:
        idx = {}
    for nm in ((idx.get("道具") or {}).keys() if isinstance(idx, dict) else []):
        if 2 <= len(nm) <= 8:
            motifs.append(nm)
    motifs = list(dict.fromkeys(motifs))

    occ = {m: [] for m in motifs}
    for ep, txt in corpus.items():
        for i, raw in enumerate(txt.split("\n"), 1):
            line = raw.strip()
            if not line:
                continue
            for m in motifs:
                if m in line:
                    occ[m].append({"ep": ep, "line": i, "text": line[:90]})
    current = parsed.get("ep") or ""
    order = list(corpus.keys())

    def eidx(ep):
        return order.index(ep) if ep in order else 999

    items, unresolved = [], []
    for m, rows in occ.items():
        if not rows:
            continue
        rows = sorted(rows, key=lambda r: (eidx(r["ep"]), r["line"]))
        cur = [r for r in rows if r["ep"] == current]
        if not cur:
            continue
        first, last = rows[0], rows[-1]
        later = [r for r in rows if eidx(r["ep"]) > eidx(current)]
        earlier = [r for r in rows if eidx(r["ep"]) < eidx(current)]
        if later:
            status = "跨集埋点"
        elif earlier:
            status = "本集回收"
        elif len(cur) >= 2 and last["line"] - first["line"] >= 5:
            status = "本集前后呼应"
        elif len(cur) >= 2:
            status = "同场出现"
        else:
            status = "本集出现"
        items.append({"motif": m, "status": status, "count": len(rows),
                      "first": first, "last": last, "current": cur[:3]})
        if (m in PLOT_MOTIFS and status in ("本集出现", "同场出现")
                and current in order and current != order[-1] and not later):
            unresolved.append(m)
    # 显式标注优先
    explicit = []
    for rec in parsed["lines"]:
        if rec["kind"] in ("note", "action", "dialogue") and re.search("伏笔|埋下|回收|呼应|后续", rec.get("body") or ""):
            explicit.append({"line": rec["line"], "text": rec["body"][:100],
                             "kind": "回收" if "回收" in rec["body"] or "呼应" in rec["body"] else "埋点"})
    return items, unresolved, explicit, motifs


def _world(parsed, corpus, p, text=None):
    lock_fp = os.path.join(pdir(p), "项目设定", "世界锁定.json")
    lock = {}
    try:
        lock = json.load(open(lock_fp, encoding="utf-8"))
    except Exception:
        lock = {}
    all_text = "\n".join(corpus.values())
    cur_text = text if text is not None else all_text
    facts = {}
    issues = []

    def scan_years(t):
        out = []
        for m in re.finditer(r"[一二三四五六七八九十\d]+年(?:期满|后|期)?", t):
            ctx = t[max(0, m.start() - 10):m.end() + 10]
            if re.search(r"协议|契约|期满|离婚|结婚|婚约|合同", ctx):
                out.append(m.group(0))
        return sorted(set(out))

    def scan_monthly(t):
        return sorted(set(re.findall(r"每月\s*([\d一二三四五六七八九十百千万]+)\s*万", t)))

    # 契约年限 / 月钱：当前集展示，全剧用于冲突校验
    cur_years, all_years = scan_years(cur_text), scan_years(all_text)
    if cur_years:
        facts["年限"] = cur_years[:8]
    if len({y.replace("后", "").replace("期满", "").replace("期", "") for y in all_years}) > 1:
        issues.append({"level": "warn", "cat": "世界观", "line": 0,
                       "msg": "全剧出现多个契约年限：" + "、".join(all_years),
                       "fix": "统一协议年限；如果确有多份协议，给每份加限定词"})
    cur_month, all_month = scan_monthly(cur_text), scan_monthly(all_text)
    if cur_month:
        facts["月钱"] = [m + "万" for m in cur_month]
    if len(all_month) > 1:
        issues.append({"level": "warn", "cat": "世界观", "line": 0,
                       "msg": "每月金额出现多个版本：" + "、".join(all_month),
                       "fix": "统一金额，或在台词里说明是不同协议"})
    ages = {}
    for rec in parsed["lines"]:
        if rec["kind"] != "dialogue":
            continue
        for a in re.findall(r"([\d一二三四五六七八九十]{1,3})\s*岁", rec["body"]):
            ages.setdefault(rec["speaker"] or "?", set()).add(a)
    if ages:
        facts["年龄"] = {k: sorted(v) for k, v in ages.items()}
    for who, vals in ages.items():
        if len(vals) > 1:
            issues.append({"level": "warn", "cat": "世界观", "line": 0,
                           "msg": "「%s」的年龄出现 %s" % (who, "、".join(sorted(vals))),
                           "fix": "锁定一个年龄；不同阶段请标「五年前/现在」"})
    comps = sorted(set(re.findall(r"顾氏集团|顾氏|顾家|董事会|股东大会", cur_text)))
    if comps:
        facts["公司"] = comps[:8]
    cities = sorted(set(re.findall(r"南州|北京|上海|广州|深圳|杭州|苏州|成都|重庆", cur_text)))
    if cities:
        facts["城市"] = cities
        all_cities = sorted(set(re.findall(r"南州|北京|上海|广州|深圳|杭州|苏州|成都|重庆", all_text)))
        if len(all_cities) > 1:
            issues.append({"level": "warn", "cat": "世界观", "line": 0,
                           "msg": "全剧出现多个城市：" + "、".join(all_cities),
                           "fix": "确认是否是剧情需要的异地；否则统一为一个主城"})
    # 禁用词
    bans = [x for x in (lock.get("ban_zh") or []) if x]
    skip = [x for x in (lock.get("ban_skip") or []) if x]
    for rec in parsed["lines"]:
        body = rec.get("body") or ""
        for b in bans:
            b2 = body
            for s in skip:
                b2 = b2.replace(s, "")
            if b in b2:
                issues.append({"level": "error", "cat": "世界观", "line": rec["line"],
                               "msg": "出现时代锁定禁用词「%s」" % b,
                               "fix": "改成当代器物/服装；或更新 项目设定/世界锁定.json"})
    # 覆盖度按全剧设定判断；单集不要求把六类都提一遍
    cov = []
    if lock.get("era"):
        cov.append("时代基准")
    if parsed["scenes"]:
        cov.append("地理空间")
    if re.search("集团|公司|董事会|顾家|家族|顾氏|CEO|总裁", all_text):
        cov.append("权力结构")
    if re.search("协议|契约|结婚|离婚|彩礼|每月|万|黑卡", all_text):
        cov.append("契约/金钱规则")
    if re.search("夫人|太太|顾家|寿宴|长辈|礼数|面子", all_text):
        cov.append("社交规则")
    if bans:
        cov.append("禁忌边界")
    score = min(15, 2 * len(cov) + (2 if "时代基准" in cov else 0))
    facts["覆盖"] = cov
    return {"locked": bool(lock), "era": lock.get("era"), "tone": lock.get("tone"),
            "facts": facts, "coverage": cov, "score": score, "issues": issues}


def _dialogue(parsed):
    ds = [x for x in parsed["lines"] if x["kind"] == "dialogue"]
    lens = [len(cp(x["body"])) for x in ds if cp(x["body"])]
    long_lines = [{"line": x["line"], "chars": len(cp(x["body"])), "text": x["body"][:90]}
                  for x in ds if len(cp(x["body"])) > 45]
    on_nose = [{"line": x["line"], "text": x["body"][:90], "word": w}
               for x in ds for w in ON_NOSE_WORDS if w in x["body"]]
    written = [{"line": x["line"], "text": x["body"][:90], "word": w}
               for x in ds for w in WRITTEN_WORDS if w in x["body"]]
    # 同一行多个提示词只留一个
    def uniq(rows):
        seen, out = set(), []
        for r in rows:
            k = r["line"]
            if k not in seen:
                seen.add(k)
                out.append(r)
        return out
    on_nose, written = uniq(on_nose), uniq(written)
    repeats = []
    for a, b in zip(ds, ds[1:]):
        if a["speaker"] == b["speaker"] and len(cp(a["body"])) >= 8 and len(cp(b["body"])) >= 8:
            r = difflib.SequenceMatcher(None, cp(a["body"]), cp(b["body"])).ratio()
            if r >= 0.82:
                repeats.append({"line": b["line"], "prev": a["line"], "ratio": round(r, 2),
                                "text": b["body"][:70]})
    static = [{"line": x["line"], "text": x["body"][:80]} for x in parsed["lines"]
              if x["kind"] == "action" and any(w in x["body"] for w in STATIC_WORDS)]
    who = {}
    for x in ds:
        if not x["speaker"]:
            continue
        w = who.setdefault(x["speaker"], {"lines": 0, "chars": 0, "first": x["line"], "last": x["line"]})
        w["lines"] += 1
        w["chars"] += len(cp(x["body"]))
        w["last"] = x["line"]
    top = sorted(who.items(), key=lambda kv: -kv[1]["chars"])[:3]
    score = max(0, 15 - len(long_lines) * 1.2 - len(on_nose) * 1.5 -
                len(written) * 0.8 - len(repeats) * 2)
    return {"lines": len(ds), "avg_chars": round(sum(lens) / len(lens), 1) if lens else 0,
            "max_chars": max(lens) if lens else 0, "long": long_lines, "on_nose": on_nose,
            "written": written, "repeats": repeats, "static": static,
            "characters": [{"name": k, **v} for k, v in top], "score": round(score, 1)}


def lint_script(p, ep, doc=None, text=None, corpus=None, all_eps=None, save_report=False):
    if text is None:
        text, _ = read_text(p, ep, doc or "剧本")
    parsed = parse_script(text, ep)
    parsed["_p"] = p
    lens = _shot_lens(p, ep)
    timeline, est, t_issues = _timeline(parsed, lens)
    if lens:
        # 首帧表口径优先
        for sh in parsed["shots"]:
            if sh["id"] in lens:
                sh["sec"] = lens[sh["id"]]
        parsed["est"] = round(sum(sh.get("sec") or 0 for sh in parsed["shots"]) or est, 1)
    else:
        parsed["est"] = est
    target = 75.0
    try:
        target = float(json.load(open(os.path.join(pdir(p), "project.json"), encoding="utf-8"))
                       .get("format", {}).get("target_sec", 75))
    except Exception:
        pass
    # 钩子
    body_lines = [x for x in parsed["lines"] if x["kind"] in ("dialogue", "action", "shot")]
    first_txt = " ".join(x["body"] for x in body_lines[:4])
    last_txt = " ".join(x["body"] for x in body_lines[-4:])
    o_strength, o_pos, o_hit = _hook_strength(first_txt, HOOK_WORDS, 80)
    e_strength, e_pos, e_hit = _hook_strength(last_txt, HOOK_WORDS, 100)
    hook = {"open": {"strength": o_strength, "hit": o_hit, "text": first_txt[:90]},
            "end": {"strength": e_strength, "hit": e_hit, "text": last_txt[:90]}}
    # 爽点
    beats = _find_patterns(parsed["lines"], PAYOFF_PATTERNS)
    n_types = len({b["type"] for b in beats})
    density = round(sum(b["weight"] for b in beats) / max(parsed["est"] / 60.0, 0.6), 1)
    total_lines = max(1, len([x for x in parsed["lines"] if x["kind"] in ("dialogue", "action")]))
    gaps = [b["line"] for b in beats]
    max_gap = max([gaps[0] - 1] + [b - a for a, b in zip(gaps, gaps[1:])] + [total_lines - gaps[-1]]) if gaps else total_lines
    first_third = sum(1 for b in beats if b["line"] <= total_lines / 3)
    last_third = sum(1 for b in beats if b["line"] >= total_lines * 2 / 3)
    payoff_score = min(20, min(12, n_types * 2.5) + (4 if density >= 12 else 2 if density >= 8 else 0) +
                       (2 if first_third and last_third else 0))
    payoff = {"beats": beats, "types": n_types, "density": density,
              "max_gap_lines": max_gap, "first_third": first_third, "last_third": last_third,
              "score": round(payoff_score, 1)}
    # 伏笔
    if corpus is None:
        corpus = {ep: text}
    fs_items, unresolved, explicit, motifs = _foreshadow(parsed, corpus, all_eps or [ep], p)
    cross = [x for x in fs_items if x["status"] in ("跨集埋点", "本集回收", "本集前后呼应")]
    fs_score = min(15, 3 + len(cross) * 2 + len(explicit) * 2 -
                   min(8, len(unresolved) * 1.5)) if fs_items or explicit else 0
    fore = {"items": fs_items[:10], "unresolved": unresolved[:8], "explicit": explicit,
            "cross_pairs": len(cross), "score": round(max(0, fs_score), 1)}
    # 世界观
    world = _world(parsed, corpus, p, text)
    # 台词
    dia = _dialogue(parsed)
    # 节奏
    pace_score = 15.0
    if parsed["est"] < target * 0.65 or parsed["est"] > target * 1.45:
        pace_score -= 5
    if dia["avg_chars"] > 30:
        pace_score -= 3
    if len(dia["static"]) >= 4:
        pace_score -= 2
    if len(dia["long"]) >= 3:
        pace_score -= 2
    if len(parsed["scenes"]) <= 1 and parsed["est"] < 45:
        pace_score -= 2
    pace_score = max(0, pace_score)
    # 开场/结尾分
    s_open = 10 if o_strength == "strong" else 6 if o_strength == "weak" else 2
    s_end = 10 if e_strength == "strong" else 6 if e_strength == "weak" else 2
    score = round(s_open + s_end + payoff["score"] + pace_score + fore["score"] +
                  world["score"] + dia["score"], 1)
    score = max(0, min(100, score))
    # 问题
    issues = []
    def add(level, cat, line, msg, fix=""):
        issues.append({"level": level, "cat": cat, "line": line, "msg": msg, "fix": fix})
    if o_strength == "none":
        add("warn", "开场", 0, "开头 4 行没有出现冲突/悬念词，前 3 秒可能抓不住人", "把协议、钱、婚约、威胁或问题提到第一句")
    elif o_strength == "weak":
        add("info", "开场", 0, "钩子词出现在第 %d 字，偏后" % o_pos, "把钩子词压到前 60 字内")
    if e_strength == "none":
        add("warn", "结尾", 0, "结尾没有新问题/新信息，缺下一集钩子", "最后一句改成问句、威胁、身份揭示或新人物进场")
    if n_types == 0:
        add("warn", "爽点", 0, "没有识别到明确的爽点/反转/身份/金钱兑现", "至少加一个可见的得失或身份落差")
    elif n_types <= 2:
        add("info", "爽点", 0, "爽点类型只有 %d 种，密度 %.1f" % (n_types, density), "中段补一次打脸/护短/身份揭示")
    if max_gap > total_lines * 0.6:
        add("info", "爽点", 0, "最长 %d 行没有爽点，节奏可能塌" % max_gap, "在空档处加一个信息差或小反转")
    if fore["unresolved"]:
        add("warn", "伏笔", 0, "有 %d 个物件/信息埋点在本集没有回收：%s" % (
            len(fore["unresolved"]), "、".join(fore["unresolved"][:5])), "确认是跨集伏笔就加 [伏笔] 标记，不是就删掉")
    if not world["locked"]:
        add("warn", "世界观", 0, "项目缺少 项目设定/世界锁定.json", "补齐时代、城市、权力结构、金钱规则")
    issues += world["issues"] + t_issues
    for x in dia["long"]:
        add("warn", "台词", x["line"], "台词 %d 字，超过 H3 单镜 45 字安全线" % x["chars"], "拆成两句，或把后半句改成动作")
    for x in dia["on_nose"]:
        add("info", "台词", x["line"], "解释性台词（%s）：人物在替观众说明动机" % x["word"], "删掉解释，改成动作或反问")
    for x in dia["written"]:
        add("info", "台词", x["line"], "书面词「%s」不像口语" % x["word"], "换成更日常的说法")
    for x in dia["repeats"]:
        add("warn", "台词", x["line"], "与上一句（第 %d 行）重复度 %.0f%%" % (x["prev"], x["ratio"] * 100), "删一句或改成推进信息")
    for x in dia["static"][:6]:
        add("info", "表演", x["line"], "静态动作：%s" % x["text"][:40], "给人物一个具体动作或空间变化")
    if parsed["est"] < target * 0.65:
        add("info", "节奏", 0, "估算 %.0fs，明显短于目标 %.0fs" % (parsed["est"], target), "补一场信息场或把关键反应拉长")
    if parsed["est"] > target * 1.45:
        add("warn", "节奏", 0, "估算 %.0fs，超过目标 %.0fs 的 1.45 倍" % (parsed["est"], target), "合并重复场次或删解释")
    # 角色
    chars = dia["characters"]
    if chars and chars[0]["chars"] / max(1, parsed["dialogue_chars"]) > 0.72:
        add("info", "人物", 0, "「%s」独占 %.0f%% 台词，对手戏可能失衡" % (
            chars[0]["name"], chars[0]["chars"] / max(1, parsed["dialogue_chars"]) * 100), "给对手角色一句能立住的反击")
    # 分级
    grade = "A" if score >= 85 else "B" if score >= 72 else "C" if score >= 60 else "D"
    qc = {"ep": parsed.get("ep") or ep, "doc": doc or "", "title": parsed["title"],
          "score": score, "grade": grade,
          "structure": {"scenes": len(parsed["scenes"]), "shots": len(parsed["shots"]),
                        "est_sec": parsed["est"], "target_sec": target,
                        "dialogue_lines": dia["lines"], "dialogue_chars": parsed["dialogue_chars"],
                        "action_chars": parsed["action_chars"],
                        "open_hook": hook["open"], "end_hook": hook["end"]},
          "timeline": timeline, "payoff": payoff, "foreshadow": fore, "world": world,
          "dialogue": dia, "issues": sorted(issues, key=lambda x: (
              0 if x["level"] == "error" else 1 if x["level"] == "warn" else 2, x["line"])),
          "counts": {"error": sum(1 for x in issues if x["level"] == "error"),
                     "warn": sum(1 for x in issues if x["level"] == "warn"),
                     "info": sum(1 for x in issues if x["level"] == "info")},
          "text": text, "line_count": len(parsed["lines"])}
    if save_report:
        write_report(p, ep, qc)
    return qc


def write_report(p, ep, qc):
    st = os.path.join(pdir(p), "状态")
    os.makedirs(st, exist_ok=True)
    fp = os.path.join(st, "剧本质检_%s.json" % ep)
    slim = {k: v for k, v in qc.items() if k != "text"}
    json.dump(slim, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    md = report_md(qc)
    open(os.path.join(st, "剧本质检_%s.md" % ep), "w", encoding="utf-8").write(md)


def report_md(qc):
    s = qc["structure"]
    lines = ["# %s 剧本质检 · %s" % (qc.get("ep"), qc.get("title") or ""), "",
             "- 评分：**%s / 100**（%s）" % (qc["score"], qc["grade"]),
             "- 结构：%d 场 / %d 镜 / 估算 %.1fs（目标 %.0fs）" % (
                 s["scenes"], s["shots"], s["est_sec"], s["target_sec"]),
             "- 台词：%d 句 / %d 字；爽点 %d 类 %.1f/分钟；伏笔跨集 %d 对；问题 %d 错 %d 警 %d 提示" % (
                 s["dialogue_lines"], s["dialogue_chars"], qc["payoff"]["types"], qc["payoff"]["density"],
                 qc["foreshadow"]["cross_pairs"], qc["counts"]["error"], qc["counts"]["warn"], qc["counts"]["info"]),
             "", "## 钩子", "",
             "- 开场：%s（%s）" % (qc["structure"]["open_hook"]["strength"], qc["structure"]["open_hook"].get("hit") or "无"),
             "- 结尾：%s（%s）" % (qc["structure"]["end_hook"]["strength"], qc["structure"]["end_hook"].get("hit") or "无"),
             "", "## 时间线", "", "| 场/镜 | 时间 | 时长 | 累计 | 行 |", "|---|---|---|---|---|"]
    for r in qc["timeline"][:40]:
        lines.append("| %s | %s | %.1fs | %.1fs | %d |" % (
            r.get("shot") or r.get("scene"), r.get("time") or "—", r.get("sec") or 0, r.get("at") or 0, r.get("line") or 0))
    lines += ["", "## 爽点", ""]
    for b in qc["payoff"]["beats"][:12]:
        lines.append("- 第 %d 行 · %s：%s" % (b["line"], b["type"], b["text"]))
    lines += ["", "## 伏笔", ""]
    for f in qc["foreshadow"]["items"][:12]:
        lines.append("- %s：%s（%s→%s，%d 次）" % (f["motif"], f["status"], f["first"]["ep"], f["last"]["ep"], f["count"]))
    lines += ["", "## 世界观", "",
              "- 时代：%s" % (qc["world"].get("era") or "未锁定"),
              "- 覆盖：%s" % ("、".join(qc["world"].get("coverage") or []) or "无")]
    for k, v in (qc["world"].get("facts") or {}).items():
        lines.append("- %s：%s" % (k, "、".join(map(str, v)) if isinstance(v, (list, tuple)) else v))
    lines += ["", "## 问题", ""]
    for x in qc["issues"]:
        lines.append("- [%s] %s 第 %d 行：%s%s" % (
            x["level"], x["cat"], x["line"], x["msg"], ("；建议：" + x["fix"]) if x["fix"] else ""))
    return "\n".join(lines) + "\n"


def overview(p):
    eps = []
    d = os.path.join(pdir(p), "剧本")
    if not os.path.isdir(d):
        return {"eps": [], "score": 0, "summary": {}}
    names = sorted([x for x in os.listdir(d) if os.path.isdir(os.path.join(d, x)) and x.upper().startswith("EP")])
    corpus = {}
    docs = {}
    for name in names:
        try:
            ep = "E%02d" % int(name[2:])
        except Exception:
            continue
        ds = list_docs(p, ep)
        doc = next((x["doc"] for x in ds if x["doc"] == "剧本_v2"), None) or next(
            (x["doc"] for x in ds if x["doc"] == "剧本"), None) or (ds[0]["doc"] if ds else None)
        if not doc:
            continue
        try:
            txt, _ = read_text(p, ep, doc)
        except Exception:
            continue
        docs[ep] = doc
        corpus[ep] = txt
    rows = []
    for ep, txt in corpus.items():
        qc = lint_script(p, ep, docs[ep], text=txt, corpus=corpus, all_eps=names)
        rows.append({"ep": ep, "doc": docs[ep], "title": qc["title"], "score": qc["score"],
                     "grade": qc["grade"], "scenes": qc["structure"]["scenes"],
                     "shots": qc["structure"]["shots"], "est_sec": qc["structure"]["est_sec"],
                     "beats": qc["payoff"]["types"], "density": qc["payoff"]["density"],
                     "cross": qc["foreshadow"]["cross_pairs"], "unresolved": len(qc["foreshadow"]["unresolved"]),
                     "issues": qc["counts"], "open": qc["structure"]["open_hook"]["strength"],
                     "end": qc["structure"]["end_hook"]["strength"],
                     "world_conflicts": len([x for x in qc["world"]["issues"] if x["level"] in ("warn", "error")])})
    avg = round(sum(r["score"] for r in rows) / len(rows), 1) if rows else 0
    summary = {"avg": avg, "A": sum(1 for r in rows if r["grade"] == "A"),
               "B": sum(1 for r in rows if r["grade"] == "B"),
               "C": sum(1 for r in rows if r["grade"] == "C"),
               "D": sum(1 for r in rows if r["grade"] == "D"),
               "errors": sum(r["issues"]["error"] for r in rows),
               "warns": sum(r["issues"]["warn"] for r in rows)}
    out = {"eps": rows, "score": avg, "summary": summary}
    st = os.path.join(pdir(p), "状态")
    os.makedirs(st, exist_ok=True)
    json.dump(out, open(os.path.join(st, "剧本质检_全剧.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    md = ["# 全剧剧本体验质检", "", "- 平均分：**%.1f**" % avg,
          "- 分级：A %d / B %d / C %d / D %d" % (summary["A"], summary["B"], summary["C"], summary["D"]),
          "", "| 集 | 标题 | 分 | 场 | 估时 | 爽点类型 | 密度 | 跨集伏笔 | 未回收 | 问题 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append("| %s | %s | %.0f %s | %d | %.0fs | %d | %.1f | %d | %d | %d/%d |" % (
            r["ep"], r["title"], r["score"], r["grade"], r["scenes"], r["est_sec"], r["beats"],
            r["density"], r["cross"], r["unresolved"], r["issues"]["warn"], r["issues"]["info"]))
    open(os.path.join(st, "剧本质检_全剧.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    return out


# ---------------- 润色建议 ----------------

def _line_prefix(rec):
    raw = rec["raw"].strip()
    if rec["kind"] != "dialogue":
        return ""
    # 取到第一个冒号为止，保留 [OS]/括号动作
    k = raw.find("：") if "：" in raw else raw.find(":")
    return raw[:k + 1] if k >= 0 else (rec["speaker"] + "：")


def _split_dialogue(rec):
    body = rec["body"]
    prefix = _line_prefix(rec)
    parts = [p for p in re.split(r"(?<=[。！？；])", body) if p.strip()]
    if len(parts) <= 1:
        # 只有一整句且过长：在逗号处找靠近中点的位置切
        cuts = [m.start() for m in re.finditer(r"，", body)]
        if cuts:
            mid = min(cuts, key=lambda x: abs(x - len(body) / 2))
            parts = [body[:mid + 1], body[mid + 1:]]
    chunks, buf = [], ""
    for p in parts:
        if not buf:
            buf = p
        elif len(buf) + len(p) <= 24:
            buf += p
        else:
            chunks.append(buf)
            buf = p
    if buf:
        chunks.append(buf)
    if len(chunks) <= 1:
        return ""
    chunks = chunks[:3]
    return "\n".join(prefix + c.strip() for c in chunks)


def polish_suggestions(text, ep=None, modes=None):
    """返回逐条建议；kind=mechanical 的可以直接应用，kind=hint 的只提示。"""
    parsed = parse_script(text, ep)
    modes = modes or ["long", "punct", "weak", "written", "on_nose"]
    out = []
    for rec in parsed["lines"]:
        raw = rec["raw"]
        if rec["kind"] == "dialogue":
            body = rec["body"]
            # 1) 长台词拆句
            if "long" in modes and len(cp(body)) > 26:
                after = _split_dialogue(rec)
                if after:
                    out.append({"id": "L%d-long" % rec["line"], "kind": "mechanical", "sub": "拆句",
                                "line": rec["line"], "before": raw, "after": after,
                                "reason": "单句 %d 字，超过短句安全线；拆成同说话人的短句" % len(cp(body))})
            # 1b) 句末标点
            if "punct" in modes and body and body[-1] not in "。！？…":
                after = _line_prefix(rec) + body + "。"
                out.append({"id": "L%d-end" % rec["line"], "kind": "mechanical", "sub": "句末",
                            "line": rec["line"], "before": raw, "after": after,
                            "reason": "台词句末缺标点，字幕/朗读容易连读"})
            # 2) 标点规范化
            if "punct" in modes:
                fixed = body.replace("...", "…").replace("!!", "！").replace("??", "？")
                fixed = re.sub(r"[ \t]+([，。！？；：、])", r"\1", fixed)
                fixed = re.sub(r"([（【])\s+", r"\1", fixed)
                fixed = fixed.replace(",", "，").replace("!", "！").replace("?", "？")
                if fixed != body:
                    after = _line_prefix(rec) + fixed
                    out.append({"id": "L%d-punct" % rec["line"], "kind": "mechanical", "sub": "标点",
                                "line": rec["line"], "before": raw, "after": after,
                                "reason": "统一全角标点 / 省略号，去掉多余空格"})
            # 3) 书面词
            if "written" in modes:
                fixed = body
                for a, b in (("然而", "可"), ("因此", "所以"), ("此外", "还有"), ("已然", "已经"),
                             ("并未", "没"), ("颇为", "挺"), ("便于", "方便")):
                    fixed = fixed.replace(a, b)
                if fixed != body:
                    out.append({"id": "L%d-written" % rec["line"], "kind": "mechanical", "sub": "口语",
                                "line": rec["line"], "before": raw, "after": _line_prefix(rec) + fixed,
                                "reason": "书面连接词换成口语"})
            # 4) 解释性台词：只提示
            if "on_nose" in modes:
                hit = next((w for w in ON_NOSE_WORDS if w in body), "")
                if hit:
                    out.append({"id": "L%d-hint" % rec["line"], "kind": "hint", "sub": "潜台词",
                                "line": rec["line"], "before": raw, "after": "",
                                "reason": "出现「%s」：人物在解释动机。改成动作/反问，让观众自己推" % hit})
        elif rec["kind"] == "action":
            body = rec["body"]
            if "weak" in modes:
                fixed = body
                repl = [("看着", "盯着"), ("坐着", "没起身"), ("站着", "没坐下"), ("沉默", "没接话")]
                for a, b in repl:
                    if a in fixed:
                        fixed = fixed.replace(a, b, 1)
                        break
                if fixed != body:
                    out.append({"id": "L%d-weak" % rec["line"], "kind": "mechanical", "sub": "动作",
                                "line": rec["line"], "before": raw, "after": fixed,
                                "reason": "静态动作换成可见动作；如与人物关系不符请忽略"})
    # 结尾钩子提示
    return {"suggestions": out, "mechanical": sum(1 for x in out if x["kind"] == "mechanical"),
            "hints": sum(1 for x in out if x["kind"] == "hint")}


def apply_edits(text, edits):
    """按行替换；edits: [{line, before, after}]。多行 after 会把原行替换成多行。"""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    edits = sorted([e for e in (edits or []) if e.get("line")], key=lambda x: -int(x["line"]))
    applied, failed = 0, []
    used = set()
    for e in edits:
        ln = int(e["line"])
        if ln in used:
            failed.append({"line": ln, "reason": "同一行重复编辑"})
            continue
        used.add(ln)
        if not (1 <= ln <= len(lines)):
            failed.append({"line": ln, "reason": "行号越界"})
            continue
        before = str(e.get("before") or "")
        cur = lines[ln - 1]
        if cur.strip() != before.strip() and cur != before:
            failed.append({"line": ln, "reason": "原文已变化，未应用"})
            continue
        after = str(e.get("after") or "")
        lines[ln - 1:ln] = after.split("\n")
        applied += 1
    return "\n".join(lines), applied, failed
