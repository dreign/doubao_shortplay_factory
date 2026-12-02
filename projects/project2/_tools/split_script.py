# -*- coding: utf-8 -*-
"""把《假钦差》小说体原稿按集拆开，并生成可被 script_engine 解析的结构稿。
原稿逐字保留在 剧本/EPxxx/原稿.md；结构稿写入 剧本/EPxxx/剧本.md。
结构稿只做机械切分（集/场景/心声/动作/钩子），不做文学改写、不做说话人猜测。
"""
import os, re, json, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "剧本", "_原始稿", "假钦差_剧本原稿.md")

OUT_PUNCT = "，。！？；：、""''“”‘’（）《》〈〉—…·,.!?;:\"'()[]{}<>-~ \t\r\n"

IN_WORDS = ("堂", "房", "牢", "殿", "书房", "雅间", "客房", "茶馆", "厢房", "大殿", "宫")
OUT_WORDS = ("门口", "城门", "街道", "乱葬岗", "庭院", "回廊", "宫墙", "马车", "土坑", "城墙", "贡院", "巷", "客栈")


def cp(s):
    return re.sub("[" + re.escape(OUT_PUNCT) + "]", "", str(s or ""))


def inout(place):
    if any(w in place for w in OUT_WORDS):
        return "外"
    if any(w for w in IN_WORDS if w in place):
        return "内"
    return "外"


def time_key(t):
    for k in ("清晨", "晨", "早", "上午", "中午", "午后", "下午", "黄昏", "傍晚", "夜", "深夜", "凌晨"):
        if k in t:
            return t.strip()
    return t.strip() or "日"


def main():
    text = open(SRC, encoding="utf-8").read().replace("\r\n", "\n")
    chunks = re.split(r"\n#\s*《假钦差》第(\d+)集[：:]\s*(.+?)\s*\n", "\n" + text)
    # chunks: [pre, num, title, body, num, title, body, ...]
    eps = []
    for i in range(1, len(chunks) - 2, 3):
        eps.append({"n": int(chunks[i]), "title": chunks[i + 1].strip(), "body": chunks[i + 2]})

    index = []
    for e in eps:
        n = e["n"]
        eid = "EP%03d" % n
        d = os.path.join(ROOT, "剧本", eid)
        os.makedirs(d, exist_ok=True)

        body = e["body"]
        body = re.sub(r"\n---\s*$", "", body.strip()).strip()
        body = re.sub(r"\n#\s*《假钦差》\s*$", "", body).strip()

        open(os.path.join(d, "原稿.md"), "w", encoding="utf-8").write(
            "# %s %s\n\n%s\n" % (eid, e["title"], body))

        lines = [x.rstrip() for x in body.split("\n")]
        scenes, cur = [], None
        hook = ""
        for ln in lines:
            s = ln.strip()
            if not s:
                continue
            if s in ("---",):
                continue
            m = re.match(r"^\*\*【场景】\*\*\s*(.+)$", s)
            if m:
                spec = m.group(1).strip()
                if "/" in spec:
                    place, tm = [x.strip() for x in spec.split("/", 1)]
                elif "·" in spec:
                    place, tm = [x.strip() for x in spec.split("·", 1)]
                else:
                    place, tm = spec, "日"
                cur = {"place": place, "time": time_key(tm), "lines": []}
                scenes.append(cur)
                continue
            if cur is None:  # 场景之前的内容
                cur = {"place": "待定", "time": "日", "lines": []}
                scenes.append(cur)
            m = re.match(r"^\*\*【(本集钩子|钩子)】\*\*\s*(.+)$", s)
            if m:
                hook = m.group(2).strip()
                continue
            cur["lines"].append(s)

        # 写结构稿
        buf = ["# %s %s" % (eid, e["title"]), "",
               "> 由原稿机械整理：场景、心声、动作已分层，台词未标说话人。此为质检底稿，非拍摄定稿。", ""]
        for si, sc in enumerate(scenes, 1):
            sid = "%s-SC%03d" % (eid, si)
            buf.append("## %s %s · %s · %s" % (sid, inout(sc["place"]), sc["place"], sc["time"]))
            buf.append("")
            for s in sc["lines"]:
                if s.startswith("**") and s.endswith("**"):
                    buf.append("（画面文字）" + s.strip("*"))
                elif s.startswith("（") and s.endswith("）"):
                    buf.append("（心声）" + s.strip("（）"))
                elif (s.startswith('"') and s.endswith('"')) or (s.startswith("“") and s.endswith("”")):
                    buf.append("（台词）" + s.strip('"“”'))
                else:
                    buf.append(s)
                buf.append("")
        if hook:
            buf.append("（本集钩子）" + hook)
        open(os.path.join(d, "剧本.md"), "w", encoding="utf-8").write("\n".join(buf).rstrip() + "\n")

        raw_chars = len(cp(body))
        inner = sum(1 for sc in scenes for s in sc["lines"] if s.startswith("（"))
        dialog = sum(1 for sc in scenes for s in sc["lines"]
                     if (s.startswith('"') and s.endswith('"')) or (s.startswith("“") and s.endswith("”")))
        index.append({"ep": eid, "n": n, "title": e["title"], "scenes": len(scenes),
                      "chars": raw_chars, "inner": inner, "dialog": dialog,
                      "places": "；".join(sc["place"] + "/" + sc["time"] for sc in scenes),
                      "hook": hook})

    json.dump({"project": "假钦差", "built": time.strftime("%Y-%m-%d %H:%M"), "episodes": index},
              open(os.path.join(ROOT, "剧本", "_清单.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    tot = sum(x["chars"] for x in index)
    print("episodes=%d chars=%d avg=%d" % (len(index), tot, tot // max(1, len(index))))
    for x in index:
        print("%s %-8s scenes=%d chars=%4d inner=%2d dialog=%2d  %s" %
              (x["ep"], x["title"], x["scenes"], x["chars"], x["inner"], x["dialog"], x["places"]))


if __name__ == "__main__":
    main()
