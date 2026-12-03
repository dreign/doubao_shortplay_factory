# -*- coding: utf-8 -*-
"""E11 首帧 frame 重写 + plan/refs 校正。周德海书房：三盏灯，暖黄，亮得不正常。"""
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

P = "project2"
ROOT = os.path.join(HERE, "projects", P)
BAK = os.path.join(ROOT, "镜头", "_旧_frame_20261203")

SCN = "县衙书房"
JADE = "半块玉"

DATA = {
    "EP011_S01": dict(plan="P04/F04", refs=[SCN], frame=
        "大全景，24mm，平视。书房占满画面：三盏铜灯高低错落点着，光把整间屋子照得发白；墙上挂一幅山水立轴，轴头擦得发亮，条案上摆着几卷书和一只香炉。背景是雕花隔扇与厚地毯，暗处收得很干净。暖黄灯光从三处来，桌面反着油亮的光。"),
    "EP011_S02": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "中景，40mm，略低机位。周德海跪在画面中央，深绿官袍，膝下垫着一块薄棉垫，上身挺着，双手放在膝上；他抬眼看画面上方，嘴角收着。背景是书房的条案与立轴，虚化。暖黄灯光从左侧压过来，官袍的绿被照得发亮。"),
    "EP011_S03": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "中景偏近，50mm，平视，浅景深。陈知白坐在画面中央偏右的太师椅上，深青官袍，背靠椅背，右手搭在扶手上、食指微屈；下巴略抬，眼睛看向画面左下方。画面左缘有一片深绿官袍的肩背虚影，跪着，不露脸。背景是书房立轴与灯台。暖黄灯光从右侧来，脸上一半亮一半沉。"),
    "EP011_S04": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "近景，85mm，略高于视线俯拍。周德海伏在画面下方，上身压低，额头快要碰到地面，只露后颈与半张侧脸；一只手撑在身侧，指节抵着地毯的纹路。背景是虚化的条案腿与地毯花纹。暖黄灯光从右侧来，后颈上一层汗。"),
    "EP011_S05": dict(plan="P04/F04", refs=[SCN], frame=
        "大特写，100mm 微距，侧光。一只手的食指在太师椅扶手上轻轻叩下，指节弯曲，袖口是深青官袍的暗纹，扶手木面被磨得发亮。画面里只有手与扶手，没有面孔。背景是失焦的椅背雕花与暖光晕。暖黄灯光从左上方来，木纹上有一道细高光。"),
    "EP011_S06": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "近景，85mm，平视。陈知白的脸占画面中央，没什么表情：眉头平着，嘴唇闭成一条线，眼睛半垂看着画面左下方。背景是虚化的书房暖光与立轴一角。暖黄灯光从右侧压过来，颧骨上一道硬边，另半边脸沉进暗里。"),
    "EP011_S07": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "特写，85mm，平视略仰。陈知白的眼睛与上半张脸占画面：眼皮抬起，目光直直钉向画面左下，眉毛没动，眼白在暖光里显得很冷。背景全虚成一片暖褐。灯光从右上方来，瞳孔里有一小点灯焰的亮。"),
    "EP011_S08": dict(plan="P04/F04", refs=[SCN], frame=
        "特写，85mm，平视，浅景深。一只手停在太师椅扶手上方半寸处，五指微微张开，僵着不落。画面里只有手与扶手，没有面孔。背景是虚化的暖黄灯晕与椅背。灯光从左后方来，手背的筋被压出阴影。"),
    "EP011_S09": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "近景，85mm，略高于视线俯拍。周德海整个人伏在地毯上，额头贴着手背，只露后脑与一截脖颈，官帽歪在一边；声音像是从地毯里挤出来的。背景是虚化的地毯纹与条案脚。暖黄灯光从上方压下来，后颈的皮肤被照得发亮。"),
    "EP011_S10": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "近景，85mm，平视略俯。周德海抬起的脸占画面中央，眉头皱紧，头正在左右摇，嘴半张；鬓角有汗，帽翅一晃。背景是虚化的书房暖光。灯光从左侧来，脸上的汗珠反着光。"),
    "EP011_S11": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "中景偏近，50mm，平视，浅景深。陈知白在画面中央偏左，坐姿，右手从扶手上收回来，缓缓探进自己衣襟，指尖刚探进去一半；眼睛没看手，直直看着画面右下方。背景是虚化的书房与灯台。暖黄灯光从右侧来，官袍前襟的褶被照出层次。"),
    "EP011_S12": dict(plan="P01/F01", refs=["陈知白", SCN, JADE], frame=
        "大特写，100mm，俯拍。一只手按在胸口衣襟外，掌心下隔着布料凸起一个半月形的轮廓，指尖正碰到那个凸起，指节微微收紧。画面里只有手与胸口衣料，没有面孔。背景是失焦的深青官袍纹路。暖黄灯光从右上斜落，凸起的边缘有一道暗影。"),
    "EP011_S13": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "近景，85mm，平视偏侧。陈知白在画面中央偏右，坐姿，右手正从衣襟前收回、滑进宽袖，动作很慢；脸上仍是那副没表情的样子，眼睛抬起来。背景是虚化的暖黄书房。灯光从左侧来，袖口的暗纹一闪。"),
    "EP011_S14": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "近景，85mm，平视。周德海跪着抬头，脸在画面中央，嘴唇动了一下又停住，眼睛往画面左侧瞟，喉结滚了一下。背景是虚化的书房立轴。暖黄灯光从右侧来，半边脸亮、半边暗。"),
    "EP011_S15": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "中景偏近，50mm，平视略俯。周德海跪在画面下方，双手把一张折好的信纸举到额前，纸边压得平整；他低着头，眼睛向上看着画面上方。背景是虚化的地毯与条案。暖黄灯光从上压下来，信纸的折痕在光里很清楚。"),
    "EP011_S16": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "近景，85mm，平视略俯。陈知白在画面中央，两手把信纸展开到胸前，纸面朝着自己，眼睛快速扫过纸面；眉头微微动了一下。背景是虚化的暖黄书房。灯光从右上方来，纸面反光，字迹看不清。"),
    "EP011_S17": dict(plan="P02/F02", refs=["陈知白", "周德海", SCN], frame=
        "中景，40mm，平视，双人同框。陈知白在画面右侧坐姿，把折好的信纸往袖中一送，抬眼看画面左侧；周德海在画面左前方跪着，仰起头，眼睛里全是求生的光，脖颈伸得很长。背景是书房的条案与三盏灯，虚化。暖黄灯光从两人之间穿过。"),
    "EP011_S18": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "中景，35mm，平视，背影。陈知白站在画面中央偏左的门口，背对镜头，一只手扶着门框，头微微偏着；身后书房三盏灯还亮着，地毯上跪着的周德海只剩一小团深绿虚影。背景是雕花隔扇与门外的黑。暖黄灯光从背后照来，把他的轮廓描出一道边。"),
}


def main():
    os.makedirs(BAK, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    import assets as A
    idx = A.load_index(P)
    kinds = {}
    for k in ("人物", "场景", "道具"):
        for nm in (idx.get(k) or {}):
            kinds[nm] = k
    for ep in ("E11",):
        fp = os.path.join(ROOT, "镜头", "首帧表_%s.json" % ep)
        shutil.copyfile(fp, os.path.join(BAK, "首帧表_%s_%s.json" % (ep, stamp)))
        d = json.load(open(fp, encoding="utf-8"))
        for s in d["shots"]:
            new = DATA.get(s["name"])
            if not new:
                print("!! 未提供", s["name"]); continue
            bad = [r for r in new["refs"] if r not in kinds]
            if bad:
                print("!! refs 不在索引", s["name"], bad)
            s["frame"] = new["frame"]; s["refs"] = list(new["refs"]); s["plan"] = new["plan"]
            sents = [x.strip(" 。，") for x in re.split(r"。", new["frame"]) if x.strip(" 。，")]
            s["anchors"] = [(x if len(x) <= 30 else x[:29] + "…") for x in sents[1:3]]
        prev = ""
        for s in d["shots"]:
            first = s["anchors"][0] if s["anchors"] else "同一机位"
            s["handoff"] = ("接 %s（同一场景、同一束光，陈设位置延续）；本镜起点：%s。" % (prev, first)
                            if prev else ("开场：%s。" % first))
            prev = s["name"]
        json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        lens = [len(re.sub(r"\s", "", s["frame"])) for s in d["shots"]]
        print("%s 重写 %d 镜  frame 字数 %d–%d（均值 %.0f）" % (ep, len(d["shots"]), min(lens), max(lens), sum(lens) / len(lens)))
    print("备份 ->", BAK)


if __name__ == "__main__":
    main()