# -*- coding: utf-8 -*-
"""资产图生成：人物定型稿 / 造型 / 场景 / 道具。

- 人物、造型走《人物参考图模板.txt》的四视图模板（上 2/3 面部特写 + 下 1/3 无头三视图）
- 造型图拿该角色已出的人物图当参考图锁脸；人物图还没出就纯文生（会提示先出人物图）
- 场景出空镜、道具出单件，另用模板
- 尺寸统一 864×1536（9:16）；每次生成都进版本：老图搬进 资产/历史/<类>/，versions.json 记一条
- 描述直接取《项目设定/视觉设定.md》的条目正文，改设定就等于改提示词，不另存一份文案

CLI:
  python asset_gen.py project2 人物 陈知白
  python asset_gen.py project2 造型 陈知白·钦差蟒袍
  python asset_gen.py project2 all            # 只补缺图
  python asset_gen.py project2 all --force    # 全部重出
"""
import hashlib
import json
import os
import random
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

W, H = 864, 1536
KINDS = ("人物", "造型", "场景", "道具")
TPL_FILE = os.path.join(HERE, "人物参考图模板.txt")

# 模板文件丢了也不至于生成不了
TPL_PERSON = ("9:16，电影级写实，纯灰平铺灰色背景，无透视畸变，人体比例标准，单张画布布局：上边2/3画面超大面部正面特写，"
              "下边区域横向等距排布无头三视图（正面全身、侧面全身，背面全身），视图间距均等，全身姿态自然直立，"
              "全身光影、肤色、五官神态、发型服饰配饰在四个视图完全统一，1:1复刻五官脸型、发色发型、身高体态、"
              "服装配色布料褶皱、腕间腕表配饰，高精度角色定型参考稿，线条干净规整，明暗柔和统一，无多余杂物，"
              "面部五官不走形，人体结构严谨。人物描述：{人物描述}")
TPL_SCENE = ("9:16，电影级写实，空镜，画面中不出现人物，{描述}。竖构图平视，景深自然，材质纹理清晰，"
             "光线方向与描述一致，无文字、无水印、无现代物件。")
TPL_PROP = ("9:16，电影级写实，纯灰平铺背景，单件道具居中，{描述}。按材质自然摆放：纸张、布匹、囊袋自然摊开铺平，"
            "器物、器具直立摆放；正面与侧面结构清楚，材质纹理可见，柔和均匀布光，无人物、无手、无文字、无水印、无现代物件。")


def proj_dir(p):
    return os.path.join(HERE, "projects", p)


def pfile(p, *rel):
    return os.path.join(proj_dir(p), *rel)


def cfg(p):
    fp = pfile(p, "项目设定", "世界锁定.json")
    try:
        return json.load(open(fp, encoding="utf-8"))
    except Exception:
        return {}


def era_anchor(p):
    c = cfg(p)
    return (c.get("anchor_zh") or "").strip()


# ---------- 视觉设定 ----------
def vs_body(p):
    """视觉设定 -> {(类, 名字): 正文}；正文已去掉标题、分隔线与加粗标记。"""
    fp = pfile(p, "项目设定", "视觉设定.md")
    out = {}
    if not os.path.exists(fp):
        return out
    cur, buf = None, []
    km = {"人物": "人物", "造型": "造型", "地点": "场景", "道具": "道具"}
    for ln in open(fp, encoding="utf-8"):
        m = re.match(r"^##\s+(人物|造型|地点|道具)\s*·\s*(.+?)\s*$", ln)
        if m:
            if cur:
                out[cur] = "\n".join(buf).strip()
            cur, buf = (km[m.group(1)], m.group(2)), []
            continue
        if ln.strip() in ("", "---"):
            if buf and buf[-1] != "":
                buf.append("")
            continue
        buf.append(ln.rstrip())
    if cur:
        out[cur] = "\n".join(buf).strip()
    return out


def _plain(txt):
    # 加粗转普通文本时只吃同一行的空白，否则 \s* 会把后面的换行一起吞掉、
    # 把「关联道具：…」黏到上一段末尾（后面按行首匹配的解析就全失效了）
    t = re.sub(r"\*\*(.+?)\*\*[ \t]*[：:]?", r"\1：", txt or "")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{2,}", "\n", t).strip()
    return t


def person_desc(body):
    """人物条目：整段当描述（外形、发式、气质锚点都要，出图靠它定脸和站姿）。
    「基准造型：X」是给程序挑基准装的指令，不重复塞进画面描述。"""
    keep = [ln for ln in (body or "").split("\n") if not re.match(r"^基准造型\s*[：:]", ln.strip())]
    return _plain("\n".join(keep))


def look_desc(body):
    """造型条目：去掉「生效 / 主用」两行（那是排期信息，不是画法），保留正文与连戏锁。
    同条目里的「EP0xx 变体」是另一套行头（如沈照夜·宫装里的凤冠霞帔），不画进本套。"""
    keep, skip_variant = [], False
    for ln in (body or "").split("\n"):
        s = ln.strip()
        if re.match(r"^(生效|主用)\s*[：:]", s):
            continue
        if re.match(r"^EP\d+\s*变体", s):
            skip_variant = True
            continue
        if skip_variant:
            continue
        keep.append(ln)
    return _plain("\n".join(keep))


# ---------- 提示词 ----------
PROMPT_FILE = "提示词.json"


def prompt_path(p):
    return pfile(p, "资产", PROMPT_FILE)


def _pkey(kind, name):
    return "%s|%s" % (kind, name)


def prompt_all(p):
    """资产提示词的手工改写稿：{"人物|陈知白": "整段提示词", ...}。有值就直接顶掉自动拼装。"""
    try:
        d = json.load(open(prompt_path(p), encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def prompt_get(p, kind, name):
    v = prompt_all(p).get(_pkey(kind, name))
    return v if isinstance(v, str) else ""


def prompt_set(p, kind, name, text):
    """空文本＝删掉改写稿，回到自动拼装。"""
    fp = prompt_path(p)
    d = prompt_all(p)
    key = _pkey(kind, name)
    t = (text or "").strip()
    if t:
        d[key] = t
    else:
        d.pop(key, None)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    tmp = fp + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, fp)
    return t


def looks_of(vs, who):
    """该角色名下全部造型名。who 带括号注解时（李大人（李崇））也认短名。"""
    short = who.split("（")[0].split("(")[0]
    return [n for (k, n) in vs if k == "造型" and n.partition("·")[0] in (who, short)]


def first_look(p, who):
    """人物定型图该穿哪一套。
    优先用人物条目里写的「基准造型：X」（日常身份装，不一定是最早出场的那套），
    没写才退回「生效集最早的那套」。"""
    vs = vs_body(p)
    body = vs.get(("人物", who), "") or ""
    m = re.search(r"^基准造型\s*[：:]\s*(.+)$", body, re.M)
    if m:
        nm = m.group(1).strip()
        if ("造型", nm) in vs:
            return nm
    best, best_ep = "", 9999
    for name in looks_of(vs, who):
        e = eff_eps(p, name)
        m2 = re.search(r"E(\d+)", e or "")
        if m2 and int(m2.group(1)) < best_ep:
            best, best_ep = name, int(m2.group(1))
    return best


def _sec(txt, key):
    """从造型正文里抽「头面／衣／佩」三行（视觉设定三段式写法）。"""
    m = re.search(r"^%s\s*[：:]\s*(.+)$" % key, txt or "", re.M)
    return m.group(1).strip() if m else ""


def _linked(txt, vs):
    """造型里写的「关联道具：A、B」-> [(道具名, 道具正文)]；服装／器物以道具条目为准，两处不许各写一套。"""
    m = re.search(r"^关联道具\s*[：:]\s*(.+)$", txt or "", re.M)
    if not m:
        return []
    out = []
    for nm in [x.strip() for x in re.split(r"[、,，/]", m.group(1)) if x.strip()]:
        body = (vs or {}).get(("道具", nm), "")
        if not body:
            continue
        # 「与本剧造型是同一件…」是给人看的对账说明，不进画面提示词
        body = "\n".join(ln for ln in body.split("\n") if not ln.strip().startswith("与本剧"))
        out.append((nm, _plain(body)))
    return out


def build_prompt(p, kind, name, body=None, use_override=True):
    """use_override=False 时返回「按视觉设定自动拼」的那版，用来给详情页做「恢复自动」。"""
    if body is None and use_override:
        ov = prompt_get(p, kind, name)
        if ov:
            return ov
    vs = vs_body(p) if body is None else None
    if kind in ("人物", "造型"):
        tpl = TPL_PERSON
        try:
            tpl = open(TPL_FILE, encoding="utf-8").read().strip() or TPL_PERSON
        except Exception:
            pass
        if era_anchor(p) and "当代" not in era_anchor(p):
            # 模板里的「腕间腕表」是给现代剧写的；古装剧留着它会真给角色画一块表
            tpl = tpl.replace("腕间腕表配饰", "腕间配饰")
        if kind == "人物":
            d = person_desc(body if body is not None else vs.get(("人物", name), ""))
            lk = first_look(p, name)
            if lk:
                d = "%s\n基准造型：%s" % (d, look_desc(vs.get(("造型", lk), "")))
        else:
            who, _, look = name.partition("·")
            d = person_desc((vs or {}).get(("人物", who), ""))
            d2 = look_desc(body if body is not None else (vs or {}).get(("造型", name), ""))
            head, cloth, acc = _sec(d2, "头面"), _sec(d2, "衣"), _sec(d2, "佩")
            refs_note = ""
            if kind == "造型" and refs_for(p, kind, name):
                # 参考图会把基准造型的交领、布巾、书箱整块抄进来，必须显式限定它只锁脸
                refs_note = ("参考图只用来锁定同一张脸与身高体型；服装、衣领形制、冠帽、发饰、配饰、随身器物"
                             "全部按本套重画，参考图里的巾、冠、交领袍、书箱、鞋一律不得带入本图；"
                             "肩背不得出现本套未写的斜挎绳带、书箱、包袱。")
            if head or acc:
                # 头面与配饰单独立句，避免模型沿用人物基准图（第一个造型）的头饰
                parts = ["本套造型「%s」——同一人，头发、冠帽、发饰、身上配饰都必须换成本套所写，"
                         "不得沿用他套的头饰与配饰；本套头面优先于上面人物条目里的日常发式描述。" % look]
                if refs_note:
                    parts.append(refs_note)
                if head:
                    parts.append("头面（发式＋冠帽＋发饰）：%s" % head)
                if cloth:
                    parts.append("衣（服装＋鞋）：%s" % cloth)
                if acc:
                    parts.append("佩（腰挂＋首饰＋随身器物）：%s" % acc)
                for pnm, ptxt in _linked(d2, vs):
                    parts.append("本套要穿／要用的道具「%s」（形制以项目道具条目为准，与道具图同一件）：%s" % (pnm, ptxt))
                rest = [ln for ln in d2.split("\n") if ln.strip() and not re.match(r"^(头面|衣|佩|关联道具)\s*[：:]", ln.strip())]
                if rest:
                    parts.append("形制锁：%s" % "；".join(r.replace("连戏锁：", "") for r in rest))
                d = "%s\n%s" % (d, "\n".join(parts))
            else:
                d = ("%s\n本套造型：%s" % (d, d2)).strip()
        tail = ("。头顶发式完整入画，不要裁掉发髻；面部特写与三视图必须是同一套头饰、同一批配饰，"
                "不得缝合成两套；全身配饰一律为剧中器物；"
                "本套写明冠、帽、巾的，头顶必须画出该冠帽的实体（有帽体、帽檐或冠沿、明确外形），"
                "冠帽戴在束起的发髻之上、鬓角露出，不可只画发髻、不可用发簪珠串代替冠")
        if era_anchor(p) and ("当代" not in era_anchor(p)):
            tail += ("；脚上必须是包脚布鞋或靴，包住全脚、不可露趾、不可画成拖鞋或凉鞋；"
                     "随身器物只用木、竹、藤、布、皮、铜，不可出现现代箱包、金属拉杆、拉链、塑料件")
        d = d.rstrip("。.；;，, \n") + tail + "。"
        era = era_anchor(p)
        if era:
            d = "%s；%s" % (era, d)
        return tpl.replace("{人物描述}", d).strip()
    d = _plain(body if body is not None else (vs or {}).get(("场景" if kind == "场景" else "道具", name), ""))
    d = d.rstrip("。.；;，, ")
    era = era_anchor(p)
    if era and ("当代" not in era):
        d = "%s；%s" % (era, d)
    return (TPL_SCENE if kind == "场景" else TPL_PROP).replace("{描述}", d).strip()


# ---------- 路径与版本 ----------
def target(p, kind, name):
    """资产 -> (图片绝对路径, versions 里的类, versions 里的键, 相对项目根的文件名)"""
    if kind == "造型":
        who, _, look = name.partition("·")
        rel = "资产/人物/%s_%s.png" % (who, look)
    else:
        rel = "资产/%s/%s.png" % (kind, name)
    return pfile(p, rel.replace("/", os.sep)), kind, name, rel


def _sha1(fp):
    h = hashlib.sha1()
    with open(fp, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def bump(p, kind, key, rel):
    """把这次生成的图记进 versions.json，并把图复制一份到 资产/历史。"""
    vfp = pfile(p, "资产", "versions.json")
    try:
        d = json.load(open(vfp, encoding="utf-8"))
    except Exception:
        d = {}
    cur = d.setdefault(kind, {}).setdefault(key, {"current": "", "versions": []})
    n = len(cur.get("versions") or []) + 1
    v = "v%d" % n
    stem = os.path.splitext(os.path.basename(rel))[0]
    hist_rel = "资产/历史/%s/%s_%s.png" % (kind if kind != "造型" else "造型", stem, v)
    hist_fp = pfile(p, hist_rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(hist_fp), exist_ok=True)
    shutil.copyfile(pfile(p, rel.replace("/", os.sep)), hist_fp)
    cur["versions"] = (cur.get("versions") or []) + [
        {"v": v, "file": hist_rel, "sha1": _sha1(hist_fp), "at": time.strftime("%Y-%m-%d %H:%M:%S")}]
    cur["current"] = v
    tmp = vfp + ".tmp"
    os.makedirs(os.path.dirname(vfp), exist_ok=True)
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, vfp)
    return v


def existing(p, kind, name):
    return os.path.exists(target(p, kind, name)[0])


# ---------- 生成 ----------
def face_ref(p, who):
    """从人物定型图裁出上半（面部特写区）当「只锁脸」的参考图。
    整张人物图作参考时，模型会把基准造型的交领袍、布巾、书箱整块抄进新造型，
    裁掉下半的三视图就断掉了这条路。"""
    src = target(p, "人物", who)[0]
    if not os.path.exists(src):
        return ""
    d = os.path.join(pfile(p, "资产"), "_面部参考")
    os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, "%s_f7.png" % who)
    try:
        if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
            return dst
        from PIL import Image, ImageDraw
        im = Image.open(src).convert("RGB")
        w, h = im.size
        # 只留「脸」：上切到发际线以上一点、下切到下巴，左右切掉肩。
        # 带帽子或领口的参考图会被整块抄进造型图，造成一张图里上下一套半衣服。
        box = (int(w * 0.17), int(h * 0.02), int(w * 0.83), int(h * 0.32))
        crop = im.crop(box)
        cw, ch = crop.size
        bg = im.getpixel((6, 6))  # 原图的灰底
        d = ImageDraw.Draw(crop)
        # 下巴以下那一小截必然是衣领，抹回灰底，断掉「抄衣服」的最后一条路
        d.rectangle([0, int(ch * 0.80), cw, ch], fill=bg)
        crop.save(dst)
        return dst
    except Exception:
        return src


def refs_for(p, kind, name):
    """造型只拿同角色的面部特写锁脸；人物自己可以拿造型图（重出时更稳）；场景/道具不挂参考。"""
    if kind == "造型":
        who = name.partition("·")[0]
        fp = face_ref(p, who)
        return [fp] if fp else []
    return []


def eff_eps(p, name):
    """造型条目「生效：EP001–EP002」-> 资产索引能吃的「E01-E02」。"""
    body = vs_body(p).get(("造型", name), "")
    m = re.search(r"^生效[：:]\s*(.+)$", body, re.M)
    if not m:
        return ""
    nums = re.findall(r"EP0*(\d{1,3})", m.group(1))
    if not nums:
        return ""
    if len(nums) >= 2:
        return "E%02d-E%02d" % (int(nums[0]), int(nums[1]))
    return "E%02d" % int(nums[0])


def gen_one(p, kind, name, seed=0, log=print):
    fp, vkind, vkey, rel = target(p, kind, name)
    if kind == "造型" and "·" not in name:
        return {"ok": False, "name": name, "msg": "造型名要写成「角色·造型」"}
    body = vs_body(p).get((("人物" if kind == "人物" else kind), name), "")
    if not _plain(body) and kind != "造型":
        return {"ok": False, "name": name, "msg": "视觉设定里没有这条的描述"}
    if _plain(body).strip().startswith("（"):
        return {"ok": False, "name": name, "msg": "视觉设定还是占位描述，先写实这条再出图"}
    prompt = build_prompt(p, kind, name)
    refs = refs_for(p, kind, name)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    import frame_engine
    # 种子由「项目|类别|名字」派生：同一资产反复重出时脸和骨架不漂，只随提示词变
    sd = seed or (int(hashlib.sha1(("%s|%s|%s" % (p, kind, name)).encode("utf-8")).hexdigest()[:8], 16) % (2 ** 31 - 1))
    ok, msg, sec = frame_engine.generate(refs, prompt, fp, seed=sd, tag="资产_" + (name.replace("·", "_")),
                                        width=W, height=H, prefix="资产")
    if not ok:
        return {"ok": False, "name": name, "msg": msg, "sec": sec}
    v = bump(p, vkind, vkey, rel)
    if kind == "造型":
        import assets as A
        who, _, look = name.partition("·")
        A.add_look(p, "人物", who, look, file="%s_%s.png" % (who, look),
                   eps=eff_eps(p, name), desc=look_desc(body))
    log("  %s · %s → %s（%s，%.1fs）" % (kind, name, os.path.basename(fp), v, sec))
    return {"ok": True, "name": name, "file": rel, "version": v, "sec": sec, "seed": sd,
            "ref": bool(refs), "bytes": os.path.getsize(fp)}


def todo(p, kinds=None, force=False):
    """按视觉设定顺序列出要出的资产；force=True 连已有的也列。"""
    vs = vs_body(p)
    out = []
    order = {"人物": 0, "造型": 1, "场景": 2, "道具": 3}
    for (kind, name) in vs:
        if kinds and kind not in kinds:
            continue
        if force or not existing(p, kind, name):
            out.append((kind, name))
    out.sort(key=lambda x: order.get(x[0], 9))
    return out


def run_all(p, kinds=None, force=False, log=print):
    vs = vs_body(p)
    items = todo(p, kinds, force)
    total = len(items)
    log("资产图：需出 %d 张（%s）" % (total, "全部重出" if force else "只补缺图"))
    if not total:
        return 0
    okn = 0
    try:
        import worker as Wk
        Wk.prog(p, "ASSETS", stage="assets", total=total, done=0, cur="", plan=[])
    except Exception:
        Wk = None
    for i, (kind, name) in enumerate(items, 1):
        if Wk:
            Wk.prog(p, "ASSETS", stage="assets", total=total, done=okn, cur="%s·%s" % (kind, name),
                    pos="%d/%d" % (i, total))
        try:
            r = gen_one(p, kind, name, log=log)
        except Exception as e:
            r = {"ok": False, "name": name, "msg": "异常：%s" % e}
        if r.get("ok"):
            okn += 1
        else:
            log("  %s · %s 失败：%s" % (kind, name, r.get("msg")))
    if Wk:
        Wk.prog(p, "ASSETS", stage="done", total=total, done=okn)
    log("资产图结束：成功 %d / %d" % (okn, total))
    return okn


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else "project2"
    kind = sys.argv[2] if len(sys.argv) > 2 else "all"
    name = sys.argv[3] if len(sys.argv) > 3 else ""
    force = "--force" in sys.argv
    if kind == "all":
        kinds = None
        if name:
            kinds = [x for x in name.split(",") if x in KINDS] or None
        run_all(p, kinds, force)
        return
    if not name:
        print("用法: python asset_gen.py <项目> <人物|造型|场景|道具|all> [名字|类别,类别] [--force]")
        sys.exit(2)
    print(json.dumps(gen_one(p, kind, name), ensure_ascii=False))


if __name__ == "__main__":
    main()
