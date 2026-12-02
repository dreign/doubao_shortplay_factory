# -*- coding: utf-8 -*-
"""音色试听矩阵：每个角色一组候选（voice + rate + pitch），用真台词出小样，
生成一个本地可点播的 HTML。用户在页面上挑，挑完写进 recipes.json。

用法：python 工具\试听音色.py
"""
import asyncio, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJ = os.path.join(ROOT, "projects", "project1")
OUT = os.path.join(PROJ, "产出", "配音", "试听")

# 角色 -> (试听台词, [(代号, voice, rate, pitch, 说明)])
CAST = {
    "顾北辰": ("问了你会涨价。我不做亏本生意。", [
        ("A", "zh-CN-YunjianNeural", "-14%", "-8Hz", "现用：老成播音，像四十多"),
        ("B", "zh-CN-YunxiNeural", "-16%", "-10Hz", "年轻男声压低，冷但不油"),
        ("C", "zh-CN-YunyangNeural", "-10%", "-6Hz", "新闻腔，稳，偏正"),
        ("D", "zh-TW-YunJheNeural", "-14%", "-10Hz", "台腔柔低，贵气"),
    ]),
    "苏念念": ("彩礼、房子、户口本，你一句都没问。", [
        ("A", "zh-CN-XiaoxiaoNeural", "-10%", "-4Hz", "现用：甜，偏播音"),
        ("B", "zh-CN-XiaoxiaoNeural", "-16%", "-12Hz", "同人更低更哑，去甜"),
        ("C", "zh-CN-XiaoyiNeural", "-12%", "-8Hz", "清亮，年轻"),
        ("D", "zh-TW-HsiaoChenNeural", "-14%", "-8Hz", "成熟一点，有距离"),
    ]),
    "顾夫人": ("北辰，明天把她带回来。我见见。", [
        ("A", "zh-CN-XiaoxiaoNeural", "-18%", "-18Hz", "现用心：和苏念念同一人，易串"),
        ("B", "zh-TW-HsiaoChenNeural", "-26%", "-26Hz", "慢低，贵妇压场"),
        ("C", "zh-CN-XiaoyiNeural", "-22%", "-22Hz", "冷硬，尖一点"),
        ("D", "zh-TW-HsiaoYuNeural", "-20%", "-20Hz", "柔和但沉，不刺"),
    ]),
    "小美": ("念念，你这不叫结婚，你这叫中奖。", [
        ("A", "zh-CN-XiaoyiNeural", "+4%", "+0Hz", "现用：活泼"),
        ("B", "zh-CN-XiaoxiaoNeural", "+8%", "+6Hz", "更亮更快"),
        ("C", "zh-TW-HsiaoYuNeural", "+8%", "+6Hz", "台腔俏，尾音上翘"),
    ]),
    "司机": ("夫人，请上车。", [
        ("A", "zh-CN-YunyangNeural", "-8%", "-4Hz", "现用：职业克制"),
        ("B", "zh-CN-YunxiNeural", "-6%", "-2Hz", "轻一点，不抢戏"),
        ("C", "zh-CN-YunjianNeural", "-6%", "-6Hz", "沉，年长"),
    ]),
    "苏强": ("姐，钱呢？说好的今天给。", [
        ("A", "zh-CN-YunxiaNeural", "+6%", "+0Hz", "少年音，躁"),
        ("B", "zh-CN-YunxiNeural", "+10%", "+4Hz", "现用：亮，偏正"),
        ("C", "zh-TW-YunJheNeural", "+6%", "-4Hz", "低一点，混"),
    ]),
    "苏母": ("念念，你别犯傻。", [
        ("A", "zh-CN-XiaoxiaoNeural", "-6%", "-6Hz", "现用：轻"),
        ("B", "zh-CN-XiaoyiNeural", "-12%", "-10Hz", "中年偏低"),
        ("C", "zh-TW-HsiaoChenNeural", "-12%", "-12Hz", "更疲惫"),
    ]),
    "王姨": ("太太，客人到了。", [
        ("A", "zh-CN-XiaoyiNeural", "-10%", "-8Hz", "现用"),
        ("B", "zh-CN-XiaoxiaoNeural", "-12%", "-10Hz", "温吞"),
        ("C", "zh-TW-HsiaoChenNeural", "-16%", "-14Hz", "年纪更大"),
    ]),
    "旁白": ("三天前，她还是个连彩礼都不敢提的人。", [
        ("A", "zh-CN-YunyangNeural", "-6%", "+0Hz", "现用"),
        ("B", "zh-CN-XiaoxiaoNeural", "-10%", "-4Hz", "女声旁白"),
    ]),
}


async def one(text, voice, rate, pitch, path):
    import edge_tts
    kw = {"rate": rate}
    if pitch and pitch not in ("+0Hz", "0Hz", "0"):
        kw["pitch"] = pitch
    await edge_tts.Communicate(text, voice, **kw).save(path)


async def main():
    os.makedirs(OUT, exist_ok=True)
    jobs = []
    for who, (line, cands) in CAST.items():
        for code, voice, rate, pitch, note in cands:
            name = f"{who}_{code}.mp3"
            jobs.append((who, code, voice, rate, pitch, note, os.path.join(OUT, name)))
    sem = asyncio.Semaphore(4)

    async def run(j):
        who, code, voice, rate, pitch, note, path = j
        async with sem:
            for _ in range(3):
                try:
                    await one(CAST[who][0], voice, rate, pitch, path)
                    print("ok", os.path.basename(path), flush=True)
                    return
                except Exception as e:
                    print("retry", path, e, flush=True)
                    await asyncio.sleep(1)
    await asyncio.gather(*[run(j) for j in jobs])

    rows = []
    for who, (line, cands) in CAST.items():
        cells = []
        for code, voice, rate, pitch, note in cands:
            fn = f"{who}_{code}.mp3"
            cells.append(
                '<div class="c"><div class="t">%s · %s %s</div>'
                '<div class="n">%s</div>'
                '<audio controls preload="none" src="%s"></audio></div>'
                % (code, voice.replace("zh-CN-", "").replace("zh-TW-", "TW-"),
                   (rate + " " + pitch), note, fn))
        rows.append('<section><h2>%s</h2><p class="l">%s</p><div class="g">%s</div></section>'
                    % (who, line, "".join(cells)))
    html = """<!doctype html><meta charset="utf-8"><title>音色试听</title>
<style>
body{background:#0f1115;color:#d6dae2;font:15px/1.7 -apple-system,"Microsoft YaHei";padding:32px;max-width:1180px;margin:0 auto}
h1{font-size:22px;font-weight:600;color:#fff;margin:0 0 6px}
.sub{color:#7d8590;margin:0 0 26px;font-size:13px}
section{border-top:1px solid #262b35;padding:18px 0}
h2{font-size:16px;color:#fff;margin:0 0 2px}
.l{color:#8b93a1;font-size:13px;margin:0 0 12px}
.g{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:10px}
.c{background:#171a21;border:1px solid #262b35;border-radius:10px;padding:12px}
.t{font-size:13px;color:#dfe4ec;margin-bottom:4px}
.n{font-size:12px;color:#7d8590;margin-bottom:8px;min-height:34px}
audio{width:100%;height:32px}
</style>
<h1>《闪婚后，霸总说我是他的命》音色试听</h1>
<p class="sub">每个角色 2–4 个候选，台词取自正式剧本。听完告诉我每个角色用哪个代号（例如 顾北辰=B、苏念念=D），我写进配置重跑。</p>
""" + "\n".join(rows)
    open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(html)
    print("html ->", os.path.join(OUT, "index.html"))
    json.dump({w: {"line": v[0], "cands": [list(c) for c in v[1]]} for w, v in CAST.items()},
              open(os.path.join(OUT, "cast.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


asyncio.run(main())
