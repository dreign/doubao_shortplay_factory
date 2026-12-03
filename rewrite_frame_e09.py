# -*- coding: utf-8 -*-
"""E09 首帧 frame 重写 + plan/refs 校正（写法同 E04–E06）。"""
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

DOOR = "县衙门口"
INN = "清河客栈"
BRAND = "兵部铜牌"

DATA = {
    "EP009_S01": dict(plan="P04/F04", refs=[DOOR], frame=
        "大全景，24mm，平视。县衙朱红大门前挤着三四十个百姓，肩挨着肩踮脚往里看，几个孩子被架在肩上，人群后缘排到街对面的铺面。门两侧衙役持棍站定。正午冷白日光从右上方压下，人脸一半亮一半暗，扬起的光尘浮在半空。"),
    "EP009_S02": dict(plan="P01/F01", refs=["赵文远", DOOR], frame=
        "中景，35mm，略低机位，逆光。赵文远在画面中央偏右，刚被两个衙役从门里搀出来，青灰囚衣皱得不成样，眯着眼抬手挡光；身子已经往前扑跪下去，双手撑在青石上，额头抵地。背景是朱红大门和围观百姓的腿，虚化。正午强光从右上方来，在他背上炸开一片白。"),
    "EP009_S03": dict(plan="P02/F02", refs=["陈知白", "赵文远", DOOR], frame=
        "中近景，50mm，平视，双人同框。陈知白在画面左侧，深青蟒袍，弯腰俯身，一只手正伸向赵文远的额角，指尖快要碰到那块磕红的地方；赵文远在画面右侧，跪着抬头，脸仰起来。背景是衙门口台阶与人群，虚化。正午冷白日光从右上方来，落在两人之间。"),
    "EP009_S04": dict(plan="P01/F01", refs=["赵文远", DOOR], frame=
        "近景，85mm，平视略仰。赵文远的脸占画面中央，跪姿抬头，眼睛里全是泪，泪顺着鼻梁往嘴角淌，额头正中一片磕破的红；嘴唇抖着张开。背景是虚化的衙门口人群与门框。强光从右上方压下来，泪痕闪着亮。"),
    "EP009_S05": dict(plan="P01/F01", refs=["赵文远", DOOR], frame=
        "中景，35mm，略低机位。赵文远跪在画面中央，上身一次一次往下伏，额头磕在青石地面上，双手撑在两侧，囚衣后背绷出脊骨的形状；额前地面已有一小片灰印。背景是衙门口台阶与围观者的靴子，虚化。正午白光从右上方来，他的影子压在脚下。"),
    "EP009_S06": dict(plan="P04/F04", refs=[DOOR], frame=
        "中景，35mm，平视，人群。画面里挤着七八张脸，都朝左上方看：一个挑担的汉子张大嘴在喊，右边老妇捂着嘴笑，一个孩子从大人腋下探出头。背景是衙门口的石狮与朱门，虚化。正午日光从右上方照下来，人脸油亮，笑纹很深。"),
    "EP009_S07": dict(plan="P01/F01", refs=["陈知白", DOOR], frame=
        "中景，40mm，平视略低。一顶青帷小轿停在画面右侧，轿帘半掀；陈知白半个身子已经进轿，回身把帘子拢下来，帘角遮到嘴角，只露一双眼睛，眼里有一点散开的笑意。背景是衙门口台阶与人群，虚化。正午光从右上方来，帘布透出暖白。"),
    "EP009_S08": dict(plan="P01/F01", refs=["周德海", INN], frame=
        "中景，35mm，略低机位。周德海跪在画面中央，深绿官袍铺在地上，上身伏下去，额头贴住客栈的木地板，双手交叠按在额前，帽翅垂着。背景是雅间的木格窗与一张方桌，虚化。午后暖白日光从右侧窗棂斜进来，在地板上切出方块，落在他背上。"),
    "EP009_S09": dict(plan="P01/F01", refs=["陈知白", INN], frame=
        "中近景，85mm，平视，前景茶盏。陈知白在画面中央偏右，坐在桌后，右手捏着茶盏的沿，手停在半空不动，茶水在盏里晃出一圈纹；眼睛抬着，看向画面左外，脸入画上半部。背景是雅间木壁与窗影，虚化。午后暖光从右侧窗来，茶汤透出琥珀色。"),
    "EP009_S10": dict(plan="P01/F01", refs=["周德海", INN, BRAND], frame=
        "中景，40mm，平视略低。周德海跪在画面中央偏左，双手把一块铜牌举过头顶，牌面朝上，铜边磨得发亮；他低着头，脸埋在阴影里。背景是雅间的方桌与窗棂，虚化。午后暖白光从右侧斜落，铜牌边缘反出一道硬高光。"),
    "EP009_S11": dict(plan="P04/F04", refs=[INN, BRAND], frame=
        "特写，100mm，俯拍，浅景深。一只手的五指扣住铜牌边缘，把它从另一双举着的手里接过来；铜牌厚重，边角磨圆发亮，牌面覆着一层暗绿的锈。画面里只有手与铜牌，无面孔。背景是虚化的深青袍袖与木地板。暖白光从右上斜切，铜面反光压在指节上。"),
    "EP009_S12": dict(plan="P04/F04", refs=[INN, BRAND], frame=
        "大特写，100mm 微距，俯拍，侧光。铜牌背面占满画面，上面刻着一行小字，笔画浅而硬，凹槽里积着黑锈；铜面有细密划痕，边缘一圈磨得发亮。背景是失焦的掌心与袍袖。暖白硬光从左上斜掠，把刻字的每道凹槽都压出阴影。"),
    "EP009_S13": dict(plan="P01/F01", refs=["周德海", INN], frame=
        "近景，85mm，略高于视线俯拍。周德海伏在画面下方，额头几乎贴地，只露后颈与半张侧脸，脖颈上的皮松着，嘴唇在动；一只手撑在身侧，指节发白。背景是雅间地板与桌腿，虚化。暖白光从右侧来，照着他后颈一层汗。"),
    "EP009_S14": dict(plan="P01/F01", refs=["陈知白", INN, BRAND], frame=
        "近景，85mm，平视偏侧，浅景深。陈知白的下颌与鼻尖入画在画面上缘，视线向下；画面主体是他握着铜牌的手，五指收紧，指节泛白，铜牌被攥得只剩一角露在外面。背景是虚化的窗影。暖白光从右侧来，手背上的青筋被压出硬影。"),
    "EP009_S15": dict(plan="P01/F01", refs=["陈知白", INN, BRAND], frame=
        "中景，50mm，平视。陈知白站在窗边，侧身对镜头，一只手举着铜牌停在半空，手背朝外，肩线僵着；脸在画面右上，眼睛没看牌，落在窗外。背景是雅间的窗棂与半扇木壁，其余虚化。午后暖光从窗外透进来，把他半边身子镀亮，另半边沉暗。"),
    "EP009_S16": dict(plan="P01/F01", refs=["陈知白", INN], frame=
        "中景，35mm，平视，背影。陈知白站在画面中央偏左的窗前，背对镜头，一手扶窗棂，一手垂在身侧，肩背绷得很直；窗外是客栈的院子和一角灰瓦。室内方桌与茶盏在画面右下虚化。午后日光从窗外逆射进来，把他的轮廓勾成一道亮边。"),
    "EP009_S17": dict(plan="P01/F01", refs=["陈知白", INN], frame=
        "近景，85mm，平视，侧后转正。陈知白在画面中央，头从窗边转回来，侧脸转成正脸一半，眼睛直直看向画面右外，下颌绷紧。背景是虚化的窗棂与室内暗处。逆光从背后窗来，脸上一半是窗光的亮，一半是室内的暗。"),
    "EP009_S18": dict(plan="P01/F01", refs=["周德海", INN], frame=
        "中景偏近，50mm，略低机位。周德海膝行到画面前景，双膝跪地，上身向前探，一只手撑在地上，另一只手半举，脸朝画面上方，嘴唇压得极低在说话。背景是雅间的方桌与窗，虚化。暖白光从右侧来，照亮他半张脸和撑地的手背。"),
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
    for ep in ("E09",):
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