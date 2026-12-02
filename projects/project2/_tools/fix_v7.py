# -*- coding: utf-8 -*-
"""v7：单集净台词全部推到 400 以上。"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project2\剧本"

INS = [
    ("EP001", 13, ["陈知白：这墙，我翻得过去。", "陈知白：翻过去，我就不叫陈知白了。"]),
    ("EP002", 8, ["陈知白：针脚歪了。", "陈知白：她缝的时候，手在抖。"]),
    ("EP003", 8, ["陈知白：让开。", "（守兵甲连滚带爬让开半步。）"]),
    ("EP008", 16, ["周德海：大人！", "陈知白：本官数到三。", "陈知白：一。"]),
    ("EP010", 12, ["陈知白：一样的梦，我做了三年。"]),
    ("EP013", 10, ["沈照夜：你笑什么？", "陈知白：笑我自己。"]),
    ("EP016", 7, ["陈知白：遗诏不在纸上。", "陈知白：在人心上。"]),
    ("EP018", 5, ["陈知白：你退一步，我进一步。", "李大人：站住！"]),
    ("EP020", 11, ["陈知白：陪我演到什么时候？", "沈照夜：演到你不用演。"]),
    ("EP021", 8, ["陈知白：王叔请起。", "摄政王：臣不敢。"]),
    ("EP022", 5, ["周德海：照夜！"]),
    ("EP023", 4, ["陈知白：这酒，是您爱喝的那种。", "陈知白：我记着。"]),
    ("EP024", 6, ["摄政王：寒门出不了这样的字。"]),
    ("EP025", 7, ["太后：本宫没有毒杀先皇！"]),
    ("EP026", 6, ["沈照夜：你开始替别人想了。"]),
    ("EP027", 8, ["陈知白：这衣服，比我的命贵。"]),
    ("EP028", 5, ["陈知白：都看着。", "陈知白：看清楚，谁上来了。"]),
    ("EP029", 6, ["说书人：后来他就当了皇帝！"]),
    ("EP030", 4, ["沈照夜：你每年都这么说。"]),
]

SHOT_RE = re.compile(r"^\*\*S(\d{2,3})｜")
applied = 0
miss = []

for ep, no, lines in INS:
    path = os.path.join(ROOT, ep, "剧本.md")
    with open(path, encoding="utf-8") as f:
        rows = f.read().splitlines()

    idx = None
    for i, r in enumerate(rows):
        m = SHOT_RE.match(r)
        if m and int(m.group(1)) == no:
            idx = i
            break
    if idx is None:
        miss.append((ep, no))
        continue

    rows[idx + 1:idx + 1] = [""] + lines + [""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows) + "\n")
    applied += 1

print(f"applied {applied} / {len(INS)}")
for m in miss:
    print("MISS", m)
