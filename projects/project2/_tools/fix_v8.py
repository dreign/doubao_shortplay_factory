# -*- coding: utf-8 -*-
"""v8：最后 9 集的尾差。"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project2\剧本"

INS = [
    ("EP003", 9, ["陈知白：本官再说一遍。", "陈知白：开城门。"]),
    ("EP008", 10, ["周德海：大人明鉴，下官真的不知情……"]),
    ("EP010", 16, ["陈知白：你站了多久？"]),
    ("EP018", 16, ["李大人：别说了。", "李大人：别再说了。"]),
    ("EP021", 14, ["陈知白：说下去。"]),
    ("EP022", 10, ["周德海：我……我什么都没做……"]),
    ("EP023", 6, ["陈知白：您信吗？", "陈知白：我知道您不信。"]),
    ("EP028", 11, ["陈知白：朕说三道旨。", "陈知白：三道，不多。"]),
    ("EP030", 7, ["陈知白：你还是戴着它。", "沈照夜：戴着安心。"]),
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
