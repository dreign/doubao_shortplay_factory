# -*- coding: utf-8 -*-
"""小说 → 短剧工程：原文入库、分集切分、剧本初稿、资产提取、世界锁定推断。

设计取向（与项目 1/2 的既有工程对齐，不另立一套）：
- 剧本严格落在 `# EP001 标题` / `## EP001-SC001 内 · 地点 · 时段` / `**S01｜描述**` /
  `角色（情绪）：台词` 四种行上，保证 script_engine.parse_script 与分镜、首帧表能直接吃。
- 小说是既成文本，不是剧本：叙述句压成动作行，引号里的句子转台词；识别不到说话人就标
  “众人”，识别不到地点就写“未定场景”并在报告里点名，绝不假装认得。
- 只做结构搬运，不改写文风；文笔加工交给工作台已有的「润色」。
- 所有写盘前先备份，已有剧本默认不覆盖。

用法：
  python novel_import.py <p> --novel 小说.txt [--eps 30] [--sec 150] [--write]
  python novel_import.py <p> --assets --write
供 serve.py 的 /api/novel_save、/api/novel_to_script、/api/assets_extract 调用。
"""
import json
import math
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SHOT_SEC = 8.0            # 与 project.json 的 shot_sec 一致
SPEECH_CPS = 4.6          # 成片口播密度，字/秒（项目 2 实测 15,396 字 / 30 集 ≈ 4.3–4.6）
EP_SEC_DEFAULT = 120.0    # 默认每集 2 分钟
DEFAULT_EPS = 30
DEFAULT_EP_CHARS = 5600   # 单集净字数（项目 2 实测 30 集 15,652 字，约 520 字/集的口播量级的 10 倍余量）

PRONOUNS = {"他", "她", "它", "我", "你", "您", "咱", "我们", "他们", "她们", "你们", "自己",
            "众人", "所有人", "大家", "有人", "两人", "二人", "对方", "彼此", "这个人", "那个人"}
GENERIC = {"一声", "一阵", "一句", "一边", "一面", "此時", "此时", "当下", "随后", "于是",
           "忽然", "突然", "然后", "接着", "终于", "原来", "果然", "竟然", "只是", "不过"}

SPEAK = r"(?:低声|冷声|沉声|轻声|高声|大声|颤声|哑声|笑着|冷笑着|咬牙|缓缓|淡淡地|开口道|开口|回答|反问|追问|吩咐|嘀咕|喃喃)?"
VERB = r"(?:说|道|问|答|喊|叫|嚷|笑|叹|骂|吼|念|答话|回话|开口|回答|反问|追问|吩咐|嘀咕|喃喃)"

PLACE_SUFFIX = ("殿", "宫", "院", "阁", "楼", "堂", "厅", "牢", "狱", "街", "巷", "市", "栈",
                "馆", "城", "门", "桥", "河", "湖", "山", "林", "田", "营", "府", "衙", "宅",
                "庄", "亭", "廊", "房", "屋", "室", "铺", "坊", "塔", "渡", "关", "寨")
TIME_WORDS = {"清晨": "清晨", "晨": "清晨", "早晨": "清晨", "拂晓": "清晨", "黎明": "清晨", "上午": "上午",
              "正午": "正午", "中午": "正午", "晌午": "正午", "午后": "午后", "下午": "午后",
              "黄昏": "黄昏", "傍晚": "黄昏", "入夜": "夜", "夜里": "夜", "深夜": "深夜",
              "半夜": "深夜", "晚上": "夜", "晚": "夜", "夜": "夜", "白日": "日", "白天": "日", "日": "日"}

OUTDOOR = ("门口", "门外", "城外", "街", "巷", "山", "林", "田", "路", "桥", "校场",
           "野", "码头", "渡", "关", "寨", "湖", "坡", "坟", "市")
INDOOR = ("殿", "宫", "堂", "厅", "房", "屋", "室", "牢", "狱", "阁", "楼", "客栈",
          "书房", "衙", "府", "宅", "铺", "坊", "亭", "廊")


def _ie(place):
    p = place or ""
    if any(w in p for w in INDOOR) and not p.endswith(("门口", "门外", "门口外")):
        return "内"
    return "外" if any(w in p for w in OUTDOOR) else "内"

PERIOD_WORDS = ("皇帝", "陛下", "朕", "臣", "王爷", "太后", "皇后", "太子", "将军", "衙门", "县令",
                "知府", "科举", "会元", "状元", "秀才", "丫鬟", "小姐", "马车", "银两", "朝堂",
                "宫里", "太监", "圣旨", "钦差", "客栈", "江湖", "门派", "师父", "师兄")
MODERN_WORDS = ("公司", "集团", "总裁", "董事", "项目", "手机", "微信", "合同", "律师", "医院",
                "地铁", "公寓", "电梯", "办公室", "上班", "加班", "婚礼", "离婚", "酒吧", "明星")

PROPS = ("玉佩", "令牌", "圣旨", "书信", "信笺", "银两", "银子", "账本", "地契", "钥匙", "卷宗",
         "画像", "簪子", "发簪", "手帕", "荷包", "灯笼", "轿子", "匕首", "长刀", "长剑", "弓箭",
         "药包", "药碗", "酒壶", "茶盏", "印章", "官印", "烛台", "油灯", "砚台", "折扇", "披风",
         "面巾", "发带", "锁链", "枷锁", "火把", "马鞭", "缰绳")

DIALOG = re.compile(r"[“\"「『]([^”\"」』]{1,300})[”\"」』]")
SENT = re.compile(r"[^。！？!?；;…]+[。！？!?；;…]?")

SELF_WORDS = {"本官", "本宫", "下官", "臣妾", "奴婢", "小人", "在下", "老夫", "老娘", "姑娘",
              "公子", "诸位", "二位", "两位", "百姓", "众人", "有人", "所有人", "大家", "小姐",
              "夫人", "大人", "师傅", "师父", "师兄", "师姐", "掌柜", "小二", "兵士", "差官"}
VFILTER = set("不都可能怎什么是在了和与的就也还很太更最只但而么呢吧啊着过要会被把对给因为本为这那")

JUNK_LINE = re.compile(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$")
TAG_RE = re.compile(r"(\*\*)?【[^】]{1,10}】(\*\*)?")

SLUG = r"(清晨|早晨|日上午|上午|中午|正午|午后|下午|黄昏|傍晚|深夜|白日|白天|晨|夜|晚|日)"
# 原稿常见的「地点/时段」行首标记（后面可能紧跟正文）
SC_MARK = re.compile(r"^([\u4e00-\u9fa5A-Za-z0-9]{2,14})\s*[/／]\s*" + SLUG)


def preclean(text):
    """去掉原稿里的分隔线、**【场景】**/**【字幕】** 标签和加粗记号；
    「地点/时段」行首写法转成 @@SC|地点|时段，作为场次硬边界。"""
    out = []
    for ln in norm(text).split("\n"):
        s = ln.strip()
        if JUNK_LINE.match(s):
            continue
        s = TAG_RE.sub("", s).replace("**", "").strip()
        m = SC_MARK.match(s)
        if m:
            clock = next((TIME_WORDS[k] for k in sorted(TIME_WORDS, key=len, reverse=True)
                          if k in m.group(2)), m.group(2))
            out.append("@@SC|%s|%s" % (m.group(1), clock))
            rest = s[m.end():].strip(" ，,。")
            if rest:
                out.append(rest)
            continue
        out.append(s)
    return "\n".join(out)
SENT = re.compile(r"[^。！？!?；;…]+[。！？!?；;…]?")


def norm(text):
    return str(text or "").replace("\r\n", "\n").replace("\r", "\n")


def cp(s):
    return re.sub(r"[\s，。！？、,?!…—“”\"'‘’：:；;（）()《》【】\[\]·｜|]", "", str(s or ""))


def pdir(p):
    return os.path.join(HERE, "projects", p)


def novel_dir(p):
    return os.path.join(pdir(p), "小说")


# ---------------- 原文入库 ----------------

def save_novel(p, text, fmt="txt", name=""):
    """原文入库：小说/<name>.<fmt> + 小说/索引.json（同一本书重复保存保留历史）。"""
    text = norm(text)
    if not text.strip():
        raise ValueError("小说正文是空的")
    fmt = "md" if str(fmt).lower() in ("md", "markdown") else "txt"
    name = re.sub(r"[\\/:*?\"<>|\s]+", "_", (name or "小说").strip())[:40] or "小说"
    d = novel_dir(p)
    os.makedirs(d, exist_ok=True)
    fp = os.path.join(d, "%s.%s" % (name, fmt))
    bak = ""
    if os.path.exists(fp):
        bd = os.path.join(d, "历史")
        os.makedirs(bd, exist_ok=True)
        bak = os.path.join(bd, "%s_%s.%s" % (name, time.strftime("%Y%m%d_%H%M%S"), fmt))
        shutil.copyfile(fp, bak)
    tmp = fp + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, fp)
    meta = {"file": os.path.basename(fp), "fmt": fmt, "chars": len(cp(text)),
            "bytes": os.path.getsize(fp), "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    idxp = os.path.join(d, "索引.json")
    idx = {}
    if os.path.exists(idxp):
        try:
            idx = json.load(open(idxp, encoding="utf-8"))
        except Exception:
            idx = {}
    idx[os.path.basename(fp)] = meta
    json.dump(idx, open(idxp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return dict(meta, path=os.path.relpath(fp, pdir(p)).replace("\\", "/"),
                backup=os.path.relpath(bak, pdir(p)).replace("\\", "/") if bak else "")


def list_novels(p):
    d = novel_dir(p)
    out = []
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.lower().endswith((".txt", ".md")) and os.path.isfile(os.path.join(d, f)):
                fp = os.path.join(d, f)
                out.append({"file": f, "fmt": f.rsplit(".", 1)[-1].lower(),
                            "bytes": os.path.getsize(fp),
                            "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(fp)))})
    return out


def read_novel(p, file):
    fp = os.path.join(novel_dir(p), os.path.basename(str(file or "")))
    if not os.path.exists(fp):
        raise FileNotFoundError("没有这本小说：" + str(file))
    return norm(open(fp, encoding="utf-8").read())


# ---------------- 结构分析 ----------------

CHAP_MD = re.compile(r"^#{1,4}\s*(.+?)\s*$")
CHAP_TXT = re.compile(r"^\s*(第[零一二三四五六七八九十百千万\d]+[章节回卷篇]|Chapter\s*\d+|\d+[.、]\s*\S+)\s*[:：]?\s*(.*)$", re.I)


def split_chapters(text, fmt="txt"):
    """按 markdown 标题或「第X章」切章；切不出来就把全文当一个块。"""
    lines = norm(text).split("\n")
    chaps, cur = [], {"title": "", "lines": []}
    for ln in lines:
        s = ln.strip()
        m = CHAP_MD.match(s) if fmt == "md" else None
        if m and len(m.group(1)) <= 40:
            if cur["lines"] and cp("\n".join(cur["lines"])):
                chaps.append(cur)
            cur = {"title": m.group(1).strip(), "lines": []}
            continue
        if not fmt == "md":
            m2 = CHAP_TXT.match(s)
            if m2 and len(s) <= 40:
                if cur["lines"] and cp("\n".join(cur["lines"])):
                    chaps.append(cur)
                cur = {"title": (m2.group(1) + (" " + m2.group(2) if m2.group(2) else "")).strip(),
                       "lines": []}
                continue
        cur["lines"].append(ln)
    if cur["lines"] and cp("\n".join(cur["lines"])):
        chaps.append(cur)
    if not chaps:
        chaps = [{"title": "", "lines": lines}]
    for c in chaps:
        c["text"] = "\n".join(c["lines"]).strip()
        c["chars"] = len(cp(c["text"]))
    return [c for c in chaps if c["chars"]]


def ok_name(nm):
    """人名过滤：两到三字，不含虚词，不撞代词、自称与泛称。"""
    nm = (nm or "").strip()
    if not (2 <= len(nm) <= 3):
        return False
    if nm in PRONOUNS or nm in GENERIC or nm in SELF_WORDS:
        return False
    if any(ch in VFILTER for ch in nm):
        return False
    if nm[0] in "看向走进出来到回往朝对问说把被在从这那":
        return False
    if nm[-1] in "地说道问笑看走来去站坐想觉":
        return False
    return True


LINE_SPK = re.compile(r"^([\u4e00-\u9fa5]{2,4})(?:[（(]([^）)]{0,8})[）)])?[：:]\s*(.+)$")


def find_characters(text):
    """取人物：① 行首「名字（情绪）：台词」最可靠；② 「名字+说话动词」；
    ③ 台词紧邻处出现的人名。三路取并集，频率 ≥3 才算角色。"""
    cnt, first = {}, {}
    for i, ln in enumerate(text.split("\n")):
        s = ln.strip()
        m = LINE_SPK.match(s)
        if m and ok_name(m.group(1)) and len(cp(m.group(3))) >= 1:
            nm = m.group(1)
            cnt[nm] = cnt.get(nm, 0) + 2
            first.setdefault(nm, i)
            continue
        for m2 in re.finditer(r"([\u4e00-\u9fa5]{2,3})(?=" + SPEAK + VERB + r")", s):
            nm = m2.group(1)
            if ok_name(nm):
                cnt[nm] = cnt.get(nm, 0) + 1
                first.setdefault(nm, i)
        for m3 in re.finditer(r"([\u4e00-\u9fa5]{2,3})[（(]?[^：:\n]{0,6}[：:]\s*[“\"「『]", s):
            nm = m3.group(1)
            if ok_name(nm):
                cnt[nm] = cnt.get(nm, 0) + 1
                first.setdefault(nm, i)
    out = [{"name": k, "hits": v, "first": first[k]} for k, v in cnt.items() if v >= 3]
    out.sort(key=lambda x: (-x["hits"], x["first"]))
    return out[:16]


def find_places(text):
    """地点：地名后缀命中，前缀不是动词性字、不含虚词；出现 ≥3 次才算稳定场景。"""
    cnt = {}
    pat = re.compile(r"([\u4e00-\u9fa5]{1,3})(" + "|".join(PLACE_SUFFIX) + r")")
    for m in pat.finditer(text):
        pre, suf = m.group(1), m.group(2)
        nm = pre + suf
        if pre[0] in "看向走进出来到回往朝对问说把被在从这那去了的守攻站":
            continue
        if any(ch in VFILTER for ch in nm) or nm in PRONOUNS or nm in SELF_WORDS:
            continue
        if any(w in nm for w in SELF_WORDS):
            continue
        if nm in ("什么", "哪里", "这里", "那里", "门口", "屋里", "心里"):
            continue
        cnt[nm] = cnt.get(nm, 0) + 1
    return [{"name": k, "hits": v} for k, v in sorted(cnt.items(), key=lambda x: -x[1]) if v >= 3][:16]


def find_props(text):
    cnt = {}
    for p in PROPS:
        n = len(re.findall(re.escape(p), text))
        if n >= 2:
            cnt[p] = n
    return [{"name": k, "hits": v} for k, v in sorted(cnt.items(), key=lambda x: -x[1])][:20]


def guess_lock(text, mode="auto"):
    """时代锚推断：古装词 / 现代词计票，票少的一律按用户给的模式兜底。"""
    per = sum(len(re.findall(w, text)) for w in PERIOD_WORDS)
    mod = sum(len(re.findall(w, text)) for w in MODERN_WORDS)
    if mode in ("period", "modern"):
        picked, why = mode, "按你选的时代"
    elif mod > per * 1.5:
        picked, why = "modern", "现代词 %d 次 vs 古装词 %d 次" % (mod, per)
    else:
        picked, why = "period", "古装词 %d 次 vs 现代词 %d 次" % (per, mod)
    if picked == "modern":
        lock = {"mode": "modern", "lock_level": "lite",
                "era": "当代（2020 年代）中国一线城市",
                "era_en": "present-day urban China, 2020s",
                "anchor_zh": "当代（2020 年代）中国一线城市",
                "anchor_en": "present-day urban China, 2020s",
                "anchor_note": "只有 anchor_zh 这一句逐镜拼进首帧提示词；ban_zh 只用于剧本标红。",
                "must_zh": [], "ban_zh": [],
                "tone": "自然光与城市夜景、电影级写实、轻颗粒胶片质感", "wardrobe_zh": {}}
    else:
        lock = {"mode": "period", "lock_level": "lite",
                "era": "架空古代中国", "era_en": "a fictional pre-modern Chinese era",
                "anchor_zh": "架空古代中国，纯中式",
                "anchor_en": "a fictional pre-modern Chinese era, Han Chinese only",
                "anchor_note": "只有 anchor_zh 这一句逐镜拼进首帧提示词；ban_zh 只用于剧本标红。",
                "must_zh": [], "ban_zh": [],
                "tone": "低饱和、自然光与烛火照明、电影级写实、轻颗粒胶片质感",
                "wardrobe_zh": {}}
    return lock, why, {"period_hits": per, "modern_hits": mod}


# ---------------- 小说段落 → 剧本文本 ----------------

def _scene_of(par, known=None):
    """从段落开头认地点与时段；只认已知地名，避免「看向贡院」这类动词短语误判。"""
    head = par[:26]
    place = ""
    if known:
        hit = [(head.find(k), k) for k in known if k in head]
        if hit:
            place = sorted(hit)[0][1]
    else:
        m = re.search(r"([\u4e00-\u9fa5]{1,3})(" + "|".join(PLACE_SUFFIX) + r")", head)
        if m and m.group(1)[0] not in "看向走进出来到回往朝对问说把被在从这那":
            place = m.group(1) + m.group(2)
    clock = ""
    for k in sorted(TIME_WORDS, key=len, reverse=True):
        if k in head:
            clock = TIME_WORDS[k]
            break
    return place, clock


def _emotion(verb):
    v = verb or ""
    for k in ("冷声", "低声", "轻声", "沉声", "颤声", "哑声", "笑着", "咬牙", "高声", "大声"):
        if k in v:
            return k
    return ""


def _speaker_of(par, chars):
    """返回 (说话人, 情绪, 台词)。优先行首「名字（情绪）：台词」，其次引号 + 人名，
    再次引号 + 说话动词，最后交回给调用方当叙述。"""
    s = par.strip()
    m = LINE_SPK.match(s)
    if m and ok_name(m.group(1)) and len(cp(m.group(3))) >= 1:
        q = m.group(3).strip()
        q = DIALOG.sub(lambda x: x.group(1), q) if DIALOG.search(q) else q
        return m.group(1), (m.group(2) or "").strip(), q
    quotes = DIALOG.findall(s)
    if not quotes:
        return "", "", ""
    who = ""
    for nm in sorted(chars, key=len, reverse=True):
        if nm in s:
            who = nm
            break
    m2 = re.search(r"(" + SPEAK + VERB + r")", s)
    return who, _emotion(m2.group(1) if m2 else ""), "".join(q.strip() for q in quotes)


def _cut(text, n=46):
    s = re.sub(r"\s+", "", text)
    return s if len(s) <= n else s[:n] + "…"


def to_episodes(text, fmt="txt", episodes=DEFAULT_EPS, ep_chars=0, title_prefix=""):
    """把整本小说切成若干集；优先按章边界合并，章太少时按字数切。"""
    chaps = [c for c in split_chapters(text, fmt) if c["chars"] >= 60]
    if not chaps:
        chaps = [c for c in split_chapters(text, fmt)] or [{"title": "", "text": text, "chars": len(cp(text))}]
    total = sum(c["chars"] for c in chaps)
    episodes = max(1, min(120, int(episodes or DEFAULT_EPS)))
    if ep_chars and ep_chars > 0:
        episodes = max(1, min(120, int(round(total / float(ep_chars)))))
    # 原稿自带「第N集」就按集号归并，比按字数硬切更尊重作者分集
    marks = []
    for c in chaps:
        m = re.search(r"第\s*(\d{1,3})\s*[集话]", c["title"])
        if m:
            marks.append(int(m.group(1)))
    if len(marks) >= 3 and all(b >= a for a, b in zip(marks, marks[1:])) \
            and abs(len(marks) - episodes) < max(2, int(episodes * 0.2)):
        # 原稿集号与目标集数接近才按集号归并；差太远说明要按时长重切
        groups, cur_no, buf = [], None, []
        for c in chaps:
            m = re.search(r"第\s*(\d{1,3})\s*[集话]", c["title"])
            no = int(m.group(1)) if m else cur_no
            if cur_no is not None and no is not None and no != cur_no:
                groups.append({"no": cur_no, "items": buf})
                buf = []
            cur_no = no
            buf.append(c)
        if buf:
            groups.append({"no": cur_no, "items": buf})
        out = []
        for i, g in enumerate(groups, 1):
            txt = "\n".join(c["text"] for c in g["items"])
            t = (g["items"][0]["title"] if g["items"] else "").strip()
            out.append({"ep": "EP%03d" % i, "ep_short": "E%02d" % i, "title": t,
                        "text": txt, "chars": len(cp(txt)),
                        "chapters": [c["title"] for c in g["items"] if c["title"]]})
        return [x for x in out if x["chars"] > 0]
    target = total / float(episodes)
    # 章边界贪心装箱：单章远大于目标时，按段落再切
    blocks = []
    for c in chaps:
        if c["chars"] <= target * 1.8:
            blocks.append(c)
            continue
        paras = [x for x in c["text"].split("\n") if x.strip()]
        buf, acc = [], 0
        for x in paras:
            buf.append(x)
            acc += len(cp(x))
            if acc >= target:
                blocks.append({"title": c["title"], "text": "\n".join(buf), "chars": acc})
                buf, acc = [], 0
        if buf:
            blocks.append({"title": c["title"], "text": "\n".join(buf), "chars": acc})
    eps, cur, acc = [], [], 0
    for b in blocks:
        if cur and acc + b["chars"] > target * 1.35:
            eps.append(cur)
            cur, acc = [], 0
        cur.append(b)
        acc += b["chars"]
    if cur:
        eps.append(cur)
    # 集数对齐：块太多就合并相邻最少的，太少就把最大的拆开
    while len(eps) > episodes:
        i = min(range(len(eps) - 1), key=lambda k: sum(x["chars"] for x in eps[k]) + sum(x["chars"] for x in eps[k + 1]))
        eps[i] = eps[i] + eps[i + 1]
        eps.pop(i + 1)
    while len(eps) < episodes and any(len(e) > 1 for e in eps):
        i = max(range(len(eps)), key=lambda k: sum(x["chars"] for x in eps[k]))
        grp = eps[i]
        h = len(grp) // 2
        eps[i:i + 1] = [grp[:h], grp[h:]]
    out = []
    for i, grp in enumerate(eps, 1):
        txt = "\n".join(x["text"] for x in grp)
        t = (grp[0]["title"] if grp and grp[0]["title"] else "").strip()
        if not t:
            t = "第%d集" % i
        out.append({"ep": "EP%03d" % i, "ep_short": "E%02d" % i, "title": t,
                    "text": txt, "chars": len(cp(txt)),
                    "chapters": [x["title"] for x in grp if x["title"]]})
    return out


def count_ep_marks(chaps):
    """数原稿里自带多少个「第N集/第N话」标题，并检查是否递增。"""
    nos = []
    for c in chaps or []:
        m = re.search(r"第\s*(\d{1,3})\s*[集话]", c.get("title") or "")
        if m:
            nos.append(int(m.group(1)))
    ok = len(nos) >= 3 and all(b >= a for a, b in zip(nos, nos[1:]))
    return len(nos) if ok else 0


def estimate_episodes(text, fmt="txt", sec_per_ep=EP_SEC_DEFAULT, cps=SPEECH_CPS):
    """按「每集时长」估该切几集：净字数 ÷ 语速(字/秒) ÷ 每集秒数，向上取整。

    只给数，不改文本。原稿自带「第N集」时 to_episodes 会按集号归并，
    此时 est_eps 只作参考，source_eps 才是实际会出的集数。
    """
    clean = preclean(norm(text))
    chaps = split_chapters(clean, "md" if fmt == "md" else "txt")
    # 与 to_episodes 同口径：只数够长、真正会被装进集的章节
    total = sum(c["chars"] for c in chaps if c["chars"] >= 60) or len(cp(clean))
    chars = len(cp(clean))
    cps = float(cps or SPEECH_CPS)
    sec = float(sec_per_ep or EP_SEC_DEFAULT)
    sec = min(900.0, max(20.0, sec))
    est_sec = total / cps
    est_eps = max(1, min(120, int(math.ceil(est_sec / sec))))
    src = count_ep_marks(chaps)
    if src:
        if abs(src - est_eps) <= max(2, int(est_eps * 0.2)):
            note = "原稿自带 %d 集，与每集 %.1f 分钟基本吻合，导入按原稿集号归并（每集约 %.1f 分钟）" % (
                src, sec / 60.0, est_sec / src / 60.0)
        else:
            note = "原稿自带 %d 集，但每集 %.1f 分钟约 %d 集，导入按时长重切（原稿集号仅作参考）" % (
                src, sec / 60.0, est_eps)
    else:
        note = "原稿没有集号，按每集 %.1f 分钟切成 %d 集" % (sec / 60.0, est_eps)
    return {"chars": chars, "cps": cps, "sec_per_ep": round(sec, 1),
            "est_sec": round(est_sec, 1), "est_eps": est_eps,
            "source_eps": src, "total_min": round(est_sec / 60.0, 1), "note": note}


def clean_title(t):
    t = re.sub(r"^《[^》]{1,20}》\s*", "", (t or "").strip())
    t = re.sub(r"^第[0-9零一二三四五六七八九十百千]+[章节回集卷篇]\s*[:：、.．]?\s*", "", t)
    return t.strip()


def script_of_episode(ep, chars, places=None):
    """一集正文 → 标准剧本 markdown。
    场次按「段落开头的地名变化」切，短场并回上一场；镜头把连续叙述聚成一镜，台词单列。"""
    known = [x["name"] for x in (places or [])]
    paras = [x.strip() for x in ep["text"].split("\n") if x.strip()]
    seq = []
    for par in paras:
        if par.startswith("@@SC|"):
            part = par.split("|")
            seq.append({"par": "", "place": part[1], "clock": part[2], "hard": True})
            continue
        place, clock = _scene_of(par, known)
        seq.append({"par": par, "place": place, "clock": clock, "hard": False})
    blocks = []
    for it in seq:
        if (not blocks) or it["hard"] or (it["place"] and it["place"] != blocks[-1]["place"] and blocks[-1]["chars"] >= 120):
            blocks.append({"place": it["place"], "clock": it["clock"], "items": [], "chars": 0})
        b = blocks[-1]
        if not b["place"] and it["place"]:
            b["place"] = it["place"]
        if not b["clock"] and it["clock"]:
            b["clock"] = it["clock"]
        if it["par"]:
            b["items"].append(it["par"])
            b["chars"] += len(cp(it["par"]))
    merged = []
    for b in blocks:
        if not b["items"]:
            continue
        if merged and (b["chars"] < 140 or len(b["items"]) < 2):
            merged[-1]["items"] += b["items"]
            merged[-1]["chars"] += b["chars"]
            continue
        merged.append(b)
    title = clean_title(ep["title"]) or ("第%d集" % int(ep["ep_short"][1:]))
    body = ["# %s %s" % (ep["ep"], title), ""]
    for si, b in enumerate(merged, 1):
        place = b["place"] or "未定场景"
        clock = b["clock"] or "日"
        body.append("## %s-SC%03d %s · %s · %s" % (ep["ep"], si, _ie(place), place, clock))
        body.append("")
        sn, buf = [1], []
        last_who = ""

        def emit(text):
            body.append("**S%02d｜%s**" % (sn[0], _cut(text, 52)))
            body.append("")
            for x in buf:
                body.append(_cut(x, 60))
            if buf:
                body.append("")
            sn[0] += 1
            buf.clear()

        for par in b["items"]:
            m = LINE_SPK.match(par)
            if m and ok_name(m.group(1)) and len(cp(m.group(3))) >= 1:
                # 行首对白体：陈知白（低声）：台词
                if buf:
                    emit("".join(buf))
                q = m.group(3).strip()
                q = DIALOG.sub(lambda x: x.group(1), q) if DIALOG.search(q) else q
                body.append("%s%s：%s" % (m.group(1), ("（%s）" % m.group(2).strip()) if (m.group(2) or "").strip() else "", q))
                body.append("")
                continue
            # 叙述 + 引号混在一起：叙述进动作，引号里的转台词，两边都不丢
            parts = re.split(r"([“\"「『][^”\"」』]{1,300}[”\"」』])", par)
            narr = "".join(x for i, x in enumerate(parts) if i % 2 == 0)
            quotes = [x[1:-1].strip() for i, x in enumerate(parts) if i % 2 == 1 and x[1:-1].strip()]
            tail = narr[-24:]
            who = ""
            for nm in sorted(chars, key=len, reverse=True):
                if nm in tail:
                    who = nm
                    break
            verb = re.search(r"(" + SPEAK + VERB + r")", tail)
            emo = _emotion(verb.group(1) if verb else "")
            if narr.strip(" ，,。、\n"):
                buf.append(narr.strip())
            if quotes:
                if buf:
                    emit("".join(buf))
                # 短促的引导句（“他低声说”）沿用上一位说话人，避免整段落到“众人”
                spk = who or (last_who if len(cp(narr)) <= 10 else "") or "众人"
                if who:
                    last_who = who
                for q in quotes:
                    body.append("%s%s：%s" % (spk, ("（%s）" % emo) if emo else "", q))
                body.append("")
                continue
            if len(cp("".join(buf))) >= 70:
                emit("".join(buf))
        if buf:
            emit("".join(buf))
        if sn[0] == 1:
            body.append("**S01｜%s**" % _cut(b["items"][0] if b["items"] else "空镜", 40))
            body.append("")
    body.append("")
    return "\n".join(body)


# ---------------- 资产提取 ----------------

VS_TPL = {
    "人物": "## 人物 · %s\n\n（年龄、身高体态、脸型五官、发式、手部细节；最后一行写「**气质锚点**：……」）\n\n---\n",
    "地点": "## 地点 · %s\n\n（方位、建筑材质与颜色、陈设、光源与时段）\n\n---\n",
    "道具": "## 道具 · %s\n\n（材质、尺寸、颜色、磨损与使用痕迹）\n\n---\n",
}


def extract_assets(p, text, write=False, kinds=("人物", "地点", "道具")):
    chars = find_characters(text)
    places = find_places(text)
    props = find_props(text)
    vsp = os.path.join(pdir(p), "项目设定", "视觉设定.md")
    have = open(vsp, encoding="utf-8").read() if os.path.exists(vsp) else ""
    added = {"人物": [], "地点": [], "道具": []}
    add_md = []
    for kind, items in (("人物", chars), ("地点", places), ("道具", props)):
        if kind not in kinds:
            continue
        for it in items:
            nm = it["name"]
            if re.search(r"^##\s*%s\s*·\s*%s\s*$" % (kind, re.escape(nm)), have, re.M):
                continue
            added[kind].append(it)
            add_md.append(VS_TPL[kind] % nm)
    idx_snapshot = None
    if write:
        if add_md:
            os.makedirs(os.path.dirname(vsp), exist_ok=True)
            if have and not have.endswith("\n"):
                have += "\n"
            with open(vsp, "w", encoding="utf-8", newline="\n") as f:
                f.write(have + ("\n" if have else "") + "\n".join(add_md))
        try:
            import assets as A
            idx = A.load_index(p)
            for it in added["人物"]:
                idx.setdefault("人物", {}).setdefault(it["name"], {"default": "", "looks": []})
            for it in added["地点"]:
                idx.setdefault("场景", {}).setdefault(it["name"], {"default": "", "looks": []})
            for it in added["道具"]:
                idx.setdefault("道具", {}).setdefault(it["name"], {"default": "", "looks": []})
            A.save_index(p, idx)
            idx_snapshot = {k: len(v) for k, v in (A.load_index(p) or {}).items() if isinstance(v, dict)}
        except Exception as e:
            idx_snapshot = {"error": str(e)[:120]}
    return {"chars": chars, "places": places, "props": props,
            "added": added,
            "written": bool(write),
            "index": idx_snapshot,
            "visual_setting": os.path.exists(vsp)}


# ---------------- 主流程 ----------------

def import_novel(p, text, fmt="txt", episodes=DEFAULT_EPS, ep_chars=0,
                 mode="auto", book_title="", overwrite=False, write=True, sec_per_ep=0):
    """小说 → 每集剧本 + 世界观 + 资产；返回逐集报告，不写盘时只作预览。"""
    text = preclean(norm(text))
    if not text.strip():
        raise ValueError("小说正文是空的")
    if sec_per_ep and not ep_chars:
        # 按「每集多少秒」换算成单集字数，交给 to_episodes 的字数分支
        ep_chars = float(sec_per_ep) * SPEECH_CPS
    lock, why, votes = guess_lock(text, mode)
    eps = to_episodes(text, fmt, episodes, ep_chars, book_title)
    chars_all = find_characters(text)
    places_all = find_places(text)
    names = [c["name"] for c in chars_all]
    reports = []
    for ep in eps:
        md = script_of_episode(ep, names, places_all)
        sc = len(re.findall(r"^##\s", md, re.M))
        sh = len(re.findall(r"^\*\*S\d", md, re.M))
        dl = len(re.findall(r"^[^\s#*\[]+?(?:（[^）]*）)?：", md, re.M))
        est = round(ep["chars"] / 4.6 + sh * 1.2, 1)  # 粗估：叙述 4.6 字/秒 + 每镜 1.2 秒留白
        reports.append({"ep": ep["ep_short"], "title": clean_title(ep["title"]) or ("第%d集" % int(ep["ep_short"][1:])),
                        "chars": ep["chars"],
                        "scenes": sc, "shots": sh, "lines": dl, "est_sec": est,
                        "chapters": ep["chapters"], "md": md})
    assets = extract_assets(p, text, write=False)
    cleared, archive = [], ""
    if write:
        root = pdir(p)
        if overwrite:
            # 覆盖模式：先把旧剧本清空（归档，不是硬删），再写新稿
            sdir = os.path.join(root, "剧本")
            keep = set(int(r["ep"][1:]) for r in reports)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            if os.path.isdir(sdir):
                for dn in sorted(os.listdir(sdir)):
                    sub = os.path.join(sdir, dn)
                    if not (os.path.isdir(sub) and dn.upper().startswith("EP")):
                        continue
                    try:
                        no = int(dn[2:])
                    except Exception:
                        continue
                    if no not in keep:
                        archive = archive or os.path.join(sdir, "_旧稿_" + stamp)
                        os.makedirs(archive, exist_ok=True)
                        shutil.move(sub, os.path.join(archive, dn))
                        cleared.append({"ep": "E%02d" % no, "how": "整集归档（新剧本没这一集）"})
                        continue
                    for fn in sorted(os.listdir(sub)):
                        if not fn.lower().endswith(".md") or not fn.startswith("剧本"):
                            continue
                        archive = archive or os.path.join(sdir, "_旧稿_" + stamp)
                        os.makedirs(os.path.join(archive, dn), exist_ok=True)
                        shutil.move(os.path.join(sub, fn), os.path.join(archive, dn, fn))
                        cleared.append({"ep": "E%02d" % no, "how": "旧稿移走 " + fn})
        for r in reports:
            d = os.path.join(root, "剧本", "EP%03d" % int(r["ep"][1:]))
            os.makedirs(d, exist_ok=True)
            fp = os.path.join(d, "剧本.md")
            if os.path.exists(fp) and not overwrite:
                r["skipped"] = "已有剧本，未覆盖"
                continue
            with open(fp, "w", encoding="utf-8", newline="\n") as f:
                f.write(r["md"])
            r["written"] = True
        # 世界锁定
        lp = os.path.join(root, "项目设定", "世界锁定.json")
        os.makedirs(os.path.dirname(lp), exist_ok=True)
        if os.path.exists(lp):
            bd = os.path.join(root, "项目设定", "历史")
            os.makedirs(bd, exist_ok=True)
            shutil.copyfile(lp, os.path.join(bd, "世界锁定_%s.json" % time.strftime("%Y%m%d_%H%M%S")))
        json.dump(lock, open(lp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        # 资产
        assets = extract_assets(p, text, write=True)
        # 项目元信息
        mp = os.path.join(root, "project.json")
        if os.path.exists(mp):
            try:
                meta = json.load(open(mp, encoding="utf-8"))
            except Exception:
                meta = {}
            meta.setdefault("format", {})
            meta["format"]["episodes"] = len(reports)
            meta["stage"] = "小说导入：%d 集剧本初稿已生成，待分镜与定妆" % len(reports)
            meta["source"] = "%s（%s，%d 字）" % (book_title or "小说原文", fmt, len(cp(text)))
            json.dump(meta, open(mp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return {"ok": True, "episodes": len(reports), "reports": reports,
            "lock": lock, "lock_why": why, "lock_votes": votes,
            "assets": assets, "total_chars": len(cp(text)),
            "cleared": cleared, "archive": archive,
            "fmt": fmt, "mode": lock["mode"]}


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    p = a[0] if a else "project2"
    write = "--write" in sys.argv
    if "--assets" in sys.argv:
        text = read_novel(p, a[1]) if len(a) > 1 else ""
        r = extract_assets(p, text, write=write)
        print(json.dumps({k: v for k, v in r.items() if k != "md"}, ensure_ascii=False, indent=1))
        return
    if "--novel" in sys.argv:
        i = sys.argv.index("--novel")
        fp = sys.argv[i + 1]
        fmt = "md" if fp.lower().endswith(".md") else "txt"
        text = norm(open(fp, encoding="utf-8").read())
        eps = DEFAULT_EPS
        if "--eps" in sys.argv:
            eps = int(sys.argv[sys.argv.index("--eps") + 1])
        r = import_novel(p, text, fmt, episodes=eps, write=write)
        for x in r["reports"]:
            print("%s %-14s %5d 字 · %d 场 · %d 镜 · %d 句 · 约 %.0fs" % (
                x["ep"], x["title"][:12], x["chars"], x["scenes"], x["shots"], x["lines"], x["est_sec"]))
        print("时代：%s（%s）" % (r["lock"]["anchor_zh"], r["lock_why"]))
        print(json.dumps(r["assets"]["added"], ensure_ascii=False))
        return
    print(__doc__)


if __name__ == "__main__":
    main()
