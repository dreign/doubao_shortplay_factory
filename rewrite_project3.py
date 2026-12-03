# -*- coding: utf-8 -*-
"""project3 首帧表修整：镜长按台词重算、frame 按定格画面重写、plan/refs 校正。

三个硬伤：
  1) 10 镜全写 73 帧（3.0 s），台词却要 2.8–7.2 s，按现表出片配音必被截断
  2) frame 是广告文案口播稿，缺机位/焦距/光位；S08 写"镜头横移…再回正"、S10 写"静止两秒"
     —— 首帧是一张图，运镜和时间描述会让模型画成多格或拖影
  3) S03/S06 画面里有人的手，plan 却是 P04 空镜且 refs 没有那个人
"""
import json
import os
import re
import shutil
import time

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
P = "project3"
BASE = os.path.join(ROOT, "projects", P)
FP = os.path.join(BASE, "镜头", "首帧表_E01.json")
BAK = os.path.join(BASE, "镜头", "_旧_frame_%s" % time.strftime("%Y%m%d_%H%M%S"))

SCN = "古代杂货铺门口"
ROLL = "单卷"
PACK = "大包装"

DATA = {
    "EP001_S01": dict(plan="P01/F01", len=175, refs=["大娘", SCN], frame=
        "中景偏近，50mm，平视略低。大娘在画面中央偏左，靛蓝布衣、袖口挽到小臂，双手捏着一沓白色纸巾，纸巾边缘起毛、有两张被搓得发皱，她皱着眉、拇指搓着纸边，正朝画面右前方说话。背景是铺子的木招牌与柜台，柜台后有一个模糊人影在整理货架，只有一个轮廓。上午日光从画面上方来，暖白，落在纸巾的毛边上。画面里她手里只有这一沓纸巾。"),
    "EP001_S02": dict(plan="P02/F02", len=90, refs=["掌柜", "大娘", SCN, ROLL], frame=
        "中近景，50mm，平视，浅景深。掌柜在画面中央偏右，青灰长衫系布围裙，回身从货架上取下一卷白色粗卷纸，纸卷竖着单手托在胸前；大娘在画面左侧边缘，只入画半个肩膀与侧脸，正转头看过来。背景货架木格与陶罐虚化。窗光从右侧来，暖白，纸卷上压着一道高光。"),
    "EP001_S03": dict(plan="P04/F04", len=107, refs=[SCN, ROLL], frame=
        "特写，100mm 微距，平视。一双手捏住纸卷一端抽出一段纸面，两手向两侧轻拉，纸面绷平不破，断面能看出五层叠压的厚度。画面里只有手、纸卷和拉出的纸段，没有面孔。背景木柜虚化。侧逆光从左上方斜切，纸面透出细密纤维。"),
    "EP001_S04": dict(plan="P04/F04", len=73, refs=[SCN, ROLL], frame=
        "大特写，100mm 微距，俯拍。一根手指蘸了水，按在纸面上横向擦过，纸团没有散开，水痕在纸面边缘慢慢洇开一小圈。画面里只有手、纸和水痕，没有面孔。背景是柜台木纹，虚化。窗光从右侧压过来，湿处反着一点亮。"),
    "EP001_S05": dict(plan="P01/F01", len=90, refs=["大娘", SCN, ROLL], frame=
        "近景，85mm，平视，浅景深。大娘在画面中央，靛蓝布衣，双手捧着那卷纸反复揉搓、往两边轻扯，眉头由皱转开，嘴角先绷后松；额前碎发有些乱。背景货架与陶罐虚化。窗光从左侧来，暖白，落在她脸和手上。"),
    "EP001_S06": dict(plan="P04/F04", len=90, refs=[SCN, ROLL], frame=
        "大特写，100mm 微距，俯拍。一双女人的手把纸团攥紧再松开，纸面回弹、褶痕慢慢舒展，指腹按出浅浅的凹。画面里只有手和纸团，没有面孔。背景是柜台木纹，虚化。窗光从右上斜落，纸纤维的毛边被照亮。"),
    "EP001_S07": dict(plan="P02/F02", len=90, refs=["掌柜", "大娘", SCN, PACK], frame=
        "中景，40mm，平视，双人同框。掌柜在画面左侧侧身让开半步，右手向外一引；画面中央是一整提蓝白纸包装，十八卷竖着码齐、手提孔朝上，包装纸边缘平整。大娘在画面右侧仰头看包装。背景货架与门框虚化。窗光从右上方来，包装的蓝白显得干净。"),
    "EP001_S08": dict(plan="P04/F04", len=158, refs=[SCN, PACK, ROLL], frame=
        "近景，85mm，平视略俯。一整提蓝白纸包装占画面中央，手提孔在正上方，包装正面印着墨色字样与卷数标识，纸面无褶；两侧各露出一排码好的散卷。画面里没有人物面孔。背景柜台木纹虚化。窗光从左上方来，包装正面平整受光。"),
    "EP001_S09": dict(plan="P01/F01", len=56, refs=["掌柜", SCN, PACK], frame=
        "中景，50mm，平视。整提大包装立在画面中央的柜台上，占画面下三分之二；掌柜站在包装后侧，只入画胸口以上，双手扶在包装上沿，眼睛看向镜头外。背景货架与半开的门虚化。傍晚暖光从右侧窗来，包装与他的脸各受一半光。"),
    "EP001_S10": dict(plan="P01/F01", len=73, refs=["掌柜", SCN, PACK], frame=
        "近景，85mm，平视正面。大包装正面居中，标签与字样清晰，包装立得笔直；掌柜在后方半步，双手垂在身侧，身形略虚。背景货架与窗影虚化。暖白窗光从左上方斜落，包装正面干净受光，画面里没有任何现代物品。"),
}


def anchors_of(frame):
    sents = [x.strip(" 。，") for x in re.split(r"。", frame or "") if x.strip(" 。，")]
    body = sents[1:] if len(sents) > 1 else sents
    return [(x if len(x) <= 30 else x[:29] + "…") for x in body[:2]]


os.makedirs(BAK, exist_ok=True)
shutil.copyfile(FP, os.path.join(BAK, "首帧表_E01.json"))
d = json.load(open(FP, encoding="utf-8"))
for s in d["shots"]:
    new = DATA[s["name"]]
    s["frame"] = new["frame"]
    s["plan"] = new["plan"]
    s["len"] = new["len"]
    s["refs"] = list(new["refs"])
    s["anchors"] = anchors_of(new["frame"])

prev = ""
for s in d["shots"]:
    first = s["anchors"][0] if s["anchors"] else "同一机位"
    s["handoff"] = ("接 %s（同一场景、同一束光，陈设位置延续）；本镜起点：%s。" % (prev, first)
                    if prev else ("开场：%s。" % first))
    prev = s["name"]
json.dump(d, open(FP, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

tot = sum(s["len"] for s in d["shots"])
print("10 镜重写完成，总长 %d 帧 = %.1f s" % (tot, tot / 24))
for s in d["shots"]:
    print("  %s %-4s %4d帧 %5.1fs  %d字" % (s["name"], s["plan"], s["len"], s["len"] / 24,
                                            len(re.sub(r"[^\u4e00-\u9fa5]", "", s["frame"]))))
print("备份 ->", BAK)