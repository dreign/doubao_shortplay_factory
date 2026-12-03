# -*- coding: utf-8 -*-
"""E08 首帧 frame 重写 + plan/refs 校正（写法同 E04–E06）。"""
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

SCN = "县衙证物房"
PAPER = "夹带纸条"

DATA = {
    "EP008_S01": dict(plan="P04/F04", refs=[SCN], frame=
        "大全景，24mm，平视略仰。杂物从地面堆到房梁：破箱、卷宗、锈兵器、蒙尘的匾额层层叠叠堵满画面。一道斜光柱从右上方破窗穿进来，照出满屋飞舞的尘粒。左墙角一只半人高木箱，盖着厚灰，箱角缠着麻绳，深处全沉在暗里。"),
    "EP008_S02": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "中景，35mm，略低机位。周德海在画面中央，深绿官袍，蹲在一堆杂物前，双手从箱底捧出一只乌木盒压在胸口，一只手在盒盖上蹭了两下；他扭头朝画面左上方咳，肩膀一耸。背景堆到梁的杂物与一道斜光柱，尘粒乱飞。冷白破窗光从右上方来，照着他半边脸和盒盖的灰。"),
    "EP008_S03": dict(plan="P04/F04", refs=[SCN, PAPER], frame=
        "大特写，100mm 微距，俯拍。乌木盒盖半开，盒内衬着褪色的红绒，一张皱巴巴的纸条躺在正中，四四方方，折痕深得发白，纸角起毛。画面只有盒子与纸条，背景是失焦的灰木桌面。冷白窗光从左上方斜落，纸面纤维与折痕阴影清晰。"),
    "EP008_S04": dict(plan="P01/F01", refs=["陈知白", SCN, PAPER], frame=
        "近景，85mm，平视，侧逆光。陈知白在画面中央偏右，侧身立于窗前，左手拈着纸条一角举到眼前，纸被窗光照得半透，右手指尖虚虚点着纸边；侧脸入画三分之一，眼睛落在纸上。背景证物房杂物全虚。窗外冷白日光从右后方来，纸边透出一圈亮。"),
    "EP008_S05": dict(plan="P04/F04", refs=[SCN, PAPER], frame=
        "大特写，100mm 微距，俯拍，纸面迎着光。纸条占满画面：墨字歪扭，笔画收尾处墨色发乌，有三四处洇开成小团，纸面一道旧折痕横过字行。画面里没有手指，只有纸与墨。冷白背光让纸纤维透亮，墨迹边缘起毛。"),
    "EP008_S06": dict(plan="P04/F04", refs=[SCN, PAPER], frame=
        "大特写，100mm 微距，低角度侧光。纸条翻过来对着窗光，逆光下纸背透出正面的笔画：每一笔起笔处都有一个深黑顿点，像针尖扎出来的。拇指与食指捏着纸角，指甲修得干净。背景全虚。冷白硬光从纸背透过来，顿点黑得发亮。"),
    "EP008_S07": dict(plan="P01/F01", refs=["陈知白", SCN, PAPER], frame=
        "中景偏近，50mm，平视。陈知白在画面中央，深青官袍，头微微抬起，右手把纸条举到与眼齐高，纸边垂着；下颌线绷紧，眼睛越过纸条看向画面右前方。背景是半开的乌木箱和堆叠卷宗，虚化。冷白窗光从右侧来，照亮纸条和半张脸。"),
    "EP008_S08": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "特写，85mm，平视略仰。周德海的脖颈与下半张脸占画面：喉结上下滚了一下，脖子上松皮堆起两道褶，浆硬的官服领口卡在下巴下，嘴唇抿着。背景全虚成灰绿。冷白光从左边来，把喉结的阴影压得很重。"),
    "EP008_S09": dict(plan="P01/F01", refs=["陈知白", SCN, PAPER], frame=
        "中近景，50mm，平视。陈知白在画面左侧，侧身向前，右手把纸条按在画面右侧一片深绿官袍的胸口上，手背青筋绷起；他只露侧脸，视线抬向画外。那片官袍胸口位置是虚的，不露脸。背景证物房杂物虚化。冷白光从右上方来，照亮他的手背与纸边。"),
    "EP008_S10": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "特写，85mm，平视。周德海的脸占满画面中央，从颧骨到下巴：脸皮先涨红，转眼褪成青绿，最后白得像纸，油汗从鬓角渗出来。眼睛睁着，瞳孔不动。背景全虚。冷白光从左侧压过来，脸上血色退得只剩唇边一点。"),
    "EP008_S11": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "近景，85mm，平视偏侧，浅景深。陈知白在画面中央偏左，身子向前压近半步，下巴微收，眼睛直直盯向画面右外，嘴唇几乎不动。深青官袍的领口在画面下缘。背景虚成一片暗木色。冷白光从左侧来，只照亮他一只眼和鼻梁。"),
    "EP008_S12": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "大特写，100mm，低机位俯拍。一颗汗珠从下巴坠下，正落在黑布官靴的鞋面上，砸开一小片深色湿痕；画面下缘是靴面与袍摆边，上缘是一截下巴的虚影。背景是失焦的青砖地。冷白光从右上方来，汗珠在半空拉出一道亮线。"),
    "EP008_S13": dict(plan="P02/F02", refs=["陈知白", "周德海", SCN], frame=
        "中景，40mm，平视，双人同框。陈知白在画面左侧，侧身站着，右臂抬起、食指指向画面右后方的墙角木箱；周德海在画面右侧，半张脸入画，脸色白得发青，眼睛跟着那根手指转过去。背景是堆到梁的杂物与那只盖灰木箱。冷白光柱从右上方斜穿，尘粒浮在光里。"),
    "EP008_S14": dict(plan="P04/F04", refs=[SCN, PAPER], frame=
        "大特写，85mm，俯拍。木箱内衬红绒，十一张纸条整整齐齐码成两摞，每张折法一模一样，折痕朝同一方向，纸角压得平平的。箱沿与一把铜锁在画面边缘虚化。冷白光从上方压下，纸摞层次分明，绒布起了毛。"),
    "EP008_S15": dict(plan="P04/F04", refs=[SCN, PAPER], frame=
        "大特写，100mm，俯拍。一双手的指尖在一摞纸条上一张张捻过去，拇指压着纸角，纸页翻起的边微微翘着；袖口是深青官袍的暗纹。画面里没有面孔，背景是失焦的乌木箱与红绒。冷白顶光，纸页边缘透亮。"),
    "EP008_S16": dict(plan="P02/F02", refs=["陈知白", "周德海", SCN], frame=
        "中景，40mm，平视，过肩双人。陈知白在画面前景右侧，背对镜头转过半身，肩线正对画面左侧；周德海在画面左后方，深绿官袍，站着不敢动，双手贴在身侧，脸朝陈知白。背景杂物堆虚化。冷白光柱从右上方落下，把两人之间的尘粒照得发亮。"),
    "EP008_S17": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "中景，35mm，略低机位。周德海跪在画面中央偏右，双膝着地，上身向前倾，双手撑在膝前地面，头低着，官帽歪了、帽翅一高一低。背景是堆叠的卷宗箱与一道斜光柱，虚化。冷白光从右上方来，在他后背和帽顶压出亮边。"),
    "EP008_S18": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "近景，85mm，平视偏侧，浅景深。陈知白俯下身，脸在画面中央偏左，向右侧过去，嘴唇贴近画面右缘，眼睛半垂，声音压得极低；画面右缘只有一片深绿官袍的肩头虚影，不露脸。背景全虚成暗木色。冷白光从左侧擦过他的颧骨。"),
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
    for ep in ("E08",):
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
            parts = [x.strip(" 。") for x in re.split(r"[，；。]", new["frame"]) if x.strip()]
            s["anchors"] = parts[1:4]
        prev = ""
        for s in d["shots"]:
            first = (s["anchors"] or [""])[0]
            s["handoff"] = ("接 %s（同一场景、同一束光，陈设位置延续）；本镜起点：%s。" % (prev, first)
                            if prev else ("开场：%s。" % first))
            prev = s["name"]
        json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        lens = [len(re.sub(r"\s", "", s["frame"])) for s in d["shots"]]
        print("%s 重写 %d 镜  frame 字数 %d–%d（均值 %.0f）" % (ep, len(d["shots"]), min(lens), max(lens), sum(lens) / len(lens)))
    print("备份 ->", BAK)


if __name__ == "__main__":
    main()