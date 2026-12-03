# -*- coding: utf-8 -*-
"""E10 首帧 frame 重写 + plan/refs 校正。梦境段用暖亮过曝，现实段用冷蓝月光。"""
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

DREAM = "梦境·贡院"
ROOM = "县衙东厢客房"
SLIP = "夹带纸条"
SHOE = "旧布鞋"
JAR = "酒坛"
JADE = "半块玉"
BOARD = "红榜"

DATA = {
    "EP010_S01": dict(plan="P04/F04", refs=[DREAM, BOARD], frame=
        "大全景，24mm，平视略仰。贡院门前的照壁贴着大红榜，榜前挤满人头、都仰着脸；有人把帽子抛起来，纸屑与光尘在半空浮着。背景是贡院的灰瓦门楼与木栅，被正午的光晒得发白。阳光从画面上方直压下来，过曝的暖白，人脸亮得只剩轮廓。"),
    "EP010_S02": dict(plan="P04/F04", refs=[DREAM, BOARD], frame=
        "特写，100mm，平视略仰。红榜占满画面，上面一行行墨字还没干透，最上面一行写得最大：会元，陈知白。纸面有刚刷上去的浆糊痕，边角被风掀起一点。画面里没有面孔。正午阳光从右上方压下来，墨迹反着湿亮的光。"),
    "EP010_S03": dict(plan="P01/F01", refs=["陈父", DREAM, JAR], frame=
        "中景，50mm，平视，浅景深。陈父在画面中央偏右，灰褐短褂、袖口磨得发毛，踮着脚往人群里看，脸笑得皱成一团；右手提着一只旧酒坛，坛口塞着红布。背景是攒动的人肩与红榜一角，虚化。暖白强光从上方来，照着他额头的汗和酒坛的釉光。"),
    "EP010_S04": dict(plan="P02/F02", refs=["陈知白", "陈父", DREAM], frame=
        "中近景，50mm，平视，双人同框。陈知白在画面左侧，青衿考生服，侧身挤过人群，一只手朝画面右侧伸出去，脸上带笑；陈父在画面右侧，提着酒坛迎上来，另一只手也抬起来。背景是模糊的人头与红榜。正午暖光从上方压下来，两人之间亮得发白。"),
    "EP010_S05": dict(plan="P01/F01", refs=["陈知白", DREAM], frame=
        "特写，85mm，平视，浅景深。一只伸出去的手停在半空，五指张开，指尖离画面右缘只差一点，僵着不动。画面里只有这只手与半截青衿袖口，没有面孔。背景的人群已经虚成一片灰影。暖光在这一刻开始发冷，手背上的汗毛立着。"),
    "EP010_S06": dict(plan="P04/F04", refs=[DREAM], frame=
        "全景，28mm，略低机位，手持感。一队玄甲禁军从画面左前方冲进来，黑马、长枪、甲片相撞；人群向两侧炸开，有人跌倒、有人抱头。背景是贡院门楼与散落的红榜纸，虚化。光忽然变冷变硬，从画面右上方斜切，甲片反出一道白。"),
    "EP010_S07": dict(plan="P04/F04", refs=[DREAM, SLIP], frame=
        "大特写，100mm，平视。一只戴着铁护腕的手从画面右缘伸进来，两根手指从一片青衿衣襟里抽出一张折起的纸条，指节上压着甲片印。画面里没有面孔。背景是失焦的青衿布纹。冷硬侧光从左上方来，铁护腕上有一道冷高光。"),
    "EP010_S08": dict(plan="P04/F04", refs=[DREAM, SLIP], frame=
        "大特写，100mm 微距，俯拍。一张折痕很深的纸条在光下展开，纸面占满画面：字迹歪扭，墨色发乌，有几处洇开。画面里只有纸与墨，边缘有一只手的虚影。冷白强光从纸背透过来，纸纤维与墨迹的毛边都清楚。"),
    "EP010_S09": dict(plan="P01/F01", refs=["陈知白", DREAM, SHOE], frame=
        "中景，40mm，平视，浅景深。陈知白在画面中央偏左，青衿考生服，回过身来，一只手还半举着，眼睛在空场上找；身后人群已经散尽，只剩翻倒的条凳和几张纸。前景地面上，一只旧布鞋歪在泥里。冷白光从右侧压过来，空场上没有人影。"),
    "EP010_S10": dict(plan="P04/F04", refs=[DREAM, SHOE], frame=
        "大特写，85mm，略低机位俯拍。一只旧布鞋陷在泥里，鞋面被马蹄踩下去一半，鞋帮裂开一道口，泥水从裂缝里渗出来。画面里没有面孔与腿。背景是失焦的湿泥与散落纸片。冷白硬光从上方压下，泥面上的水光刺眼。"),
    "EP010_S11": dict(plan="P01/F01", refs=["陈知白", ROOM], frame=
        "近景，85mm，略高于视线俯拍。陈知白在画面中央偏右，猛地睁眼，胸口起伏，中衣被冷汗浸透贴在锁骨上，额前头发湿成一缕；眼睛瞪着上方，还没聚焦。背景是床帐的暗影，虚化。唯一光源是窗外残月，冷蓝，从他左侧照进来，脸上半边发青。"),
    "EP010_S12": dict(plan="P04/F04", refs=[ROOM], frame=
        "中景，50mm，平视。木格窗占画面中央，窗纸破了一角，一弯残月挂在窗外树梢；窗台落着灰，一只铜烛台空着。屋内其余部分沉在暗里，只有窗纸透进一块冷蓝。画面里没有人。"),
    "EP010_S13": dict(plan="P01/F01", refs=["陈知白", ROOM], frame=
        "中景，40mm，平视，侧后。陈知白坐在床沿，背对镜头侧着半身，双手撑在膝上，肩背一抽一抽地抖，中衣后背湿了一片深色。床帐垂在画面右侧，褶皱很深。背景是暗下的房间，只见桌椅轮廓。冷蓝月光从左侧窗来，只照亮他的肩线和后颈。"),
    "EP010_S14": dict(plan="P01/F01", refs=["陈知白", ROOM, JADE], frame=
        "近景，85mm，平视偏侧，浅景深。陈知白在画面中央，右手按在自己胸口，指缝间露出半块白玉的边缘，玉贴着皮肉、被体温焐得温润；他低着头，眼睛落在手上。中衣领口敞着。背景是虚化的床帐。冷蓝月光从左侧来，玉上一点柔光。"),
    "EP010_S15": dict(plan="P04/F04", refs=[ROOM], frame=
        "中景，35mm，平视，对着门。一扇旧木门占画面中央，门缝下透进一线廊下的月光，门闩横着；门槛外的青砖地上，有一小片被踩动的浮尘。画面里没有人。门外极淡的冷白光，门内全是暗。"),
    "EP010_S16": dict(plan="P02/F02", refs=["陈知白", "沈照夜", ROOM], frame=
        "中景，40mm，平视，双人同框。陈知白在画面左侧，披着一件外袍，一手扶着门框，门只开了半扇；沈照夜在画面右侧的廊下，素色衣裙，站在月光里，两手空着垂在身前，抬眼看他。背景是廊柱与院中树影，虚化。冷蓝月光从右上方来，她半个身子在月里、半个在柱影里。"),
    "EP010_S17": dict(plan="P01/F01", refs=["陈知白", ROOM], frame=
        "近景，85mm，平视，浅景深。陈知白的脸在画面中央偏左，月光打在右半边，左半边沉在门内的黑里；嘴唇动了一下又抿住，眼睛垂着，脸色白得没有血色。背景是虚化的门框与廊影。冷蓝月光只照亮他半张脸。"),
    "EP010_S18": dict(plan="P01/F01", refs=["陈知白", ROOM], frame=
        "中景偏近，50mm，平视偏侧。陈知白靠在画面左侧的门框上，肩背贴着木框，头微微仰起，眼睛看着画面右外的夜空，嘴唇平着动；外袍松垮地挂在身上。背景是廊下的一截木栏与暗处的院子，虚化。冷蓝月光从右侧来，把他的侧脸勾出一道亮边。"),
    "EP010_S19": dict(plan="P01/F01", refs=["沈照夜", ROOM], frame=
        "近景，85mm，平视。沈照夜在画面中央偏右，素色衣裙，站在廊柱旁，两只手交叠在身前，眼睛看着画面左侧，嘴唇闭着，很久没有动；月光落在她的发顶和肩头。背景是虚化的廊柱与树影。冷蓝月光从右上方来，脸上有一层薄薄的青白。"),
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
    for ep in ("E10",):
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