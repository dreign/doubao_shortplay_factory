# -*- coding: utf-8 -*-
"""v6：尾差补齐，净台词推到 400 以上。"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project2\剧本"

INS = [
    ("EP001", 9, ["陈知白：抓住我，你们领赏。", "陈知白：抓不住，我领命。"]),
    ("EP002", 5, ["陈知白：活着。", "陈知白：我还活着。", "陈知白：这条命，是捡的。"]),
    ("EP003", 12, ["陈知白：走。"]),
    ("EP006", 17, ["陈知白：嗯。"]),
    ("EP008", 11, ["陈知白：周县令，你说呢？"]),
    ("EP010", 14, ["陈知白：为什么是我？", "陈知白：为什么偏偏生在寒门？"]),
    ("EP013", 8, ["陈知白：荒唐。"]),
    ("EP016", 14, ["陈知白：捡的。"]),
    ("EP018", 12, ["陈知白：你在怕。"]),
    ("EP020", 15, ["沈照夜：我知道你恨我。", "陈知白：我不恨你。", "陈知白：我恨我自己，还是信你。"]),
    ("EP021", 10, ["陈知白：听见了？", "摄政王：听见了。", "陈知白：那就让他们喊。"]),
    ("EP022", 7, ["周德海：我……"]),
    ("EP023", 16, ["陈知白：爹，您写字的手，我认得。"]),
    ("EP024", 10, ["陈知白：所以本宫不能输。"]),
    ("EP025", 14, ["陈知白：您也一样。"]),
    ("EP026", 13, ["沈照夜：那你明天，怎么办？"]),
    ("EP028", 13, ["陈知白：这不是恩典。", "陈知白：这是本该如此。"]),
    ("EP029", 7, ["沈照夜：说书人又说错了？", "陈知白：说错了一句。"]),
    ("EP030", 11, ["陈知白：这地方，埋过一个人。", "沈照夜：也埋过一套衣服。"]),
    ("EP027", 7, ["陈知白：这裂口，是谁补的？", "沈照夜：我。"]),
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
