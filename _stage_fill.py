# -*- coding: utf-8 -*-
"""补齐阶段表 cast：把「靠宽 eps 兜着、但规则上不生效」的格子补成显式指定。"""
import assets as A

P = "project2"
st = A.load_stages(P)
add = {
    "沈照夜": {"P3": "暗卫窄袖"},      # E26 是暗卫；原 eps E01-E26 太宽，不参与覆盖
    "赵文远": {"P2": "驿丞皂衣"},
    "摄政王": {"P5": "甲胄"},
}
for who, m in add.items():
    st["cast"].setdefault(who, {}).update(m)
    print("补", who, st["cast"][who])
st["_note"] = ("阶段=连续集段，一段一套造型。改这里不用逐集翻 eps；"
               "同一阶段内换装（摄政王 E21 蟒袍/E24 朝服）或单集例外（E28 龙袍、E19 下狱、E22 逃命）"
               "仍走 look.eps 或镜头 looks，那两级比阶段更精确。")
A.save_stages(P, st)
