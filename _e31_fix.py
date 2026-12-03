# -*- coding: utf-8 -*-
"""E31 预告片返工：重写 6 镜首帧提示词、S09 换甲胄、全部 motion 补口型/收尾。
用法：python _e31_fix.py patch        只改表
      python _e31_fix.py frames S02 S09 改表后删图并重出指定镜
"""
import json, os, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
P = "project2"
EP = "E31"
TBL = os.path.join(ROOT, "projects", P, "镜头", "首帧表_E31.json")
FR = os.path.join(ROOT, "projects", P, "镜头", "首帧")

FRAME = {
"EP031_S02": "中景，50mm，平视略俯，浅景深。陈知白的上半身从尸堆里撑起来，人在画面中央偏左；"
    "他赤着双脚、脚上不穿鞋，身边没有行囊、没有竹杖、没有书箱；身下与身侧压着两具裹着破席的尸体，"
    "右侧泥里露出一只青灰色的手；青衫前襟撕开一道长口子，左半张脸糊着血泥、嘴角咬破，瞳孔放大、嘴唇发抖；"
    "右手在泥里攥着一截磨断的麻绳；他右侧的泥上搭着一件玄色蟒袍的袖子，金线蟒纹朝上、沾着土。"
    "背景是翻起的黄土坡与歪斜的木桩，虚化。黄昏侧逆光从右上斜切进来，脸一半在暗里。",

"EP031_S09": "中景，50mm，平视略仰，浅景深。摄政王在画面中央偏右，一身玄铁札甲单膝砸在青石板上，"
    "甲片横向编缀、一行行数得清，皮绳泛着旧光；胸前一面圆铜护心镜磨得发亮，紫罗披风从肩头垂下来、拖过一片石缝；"
    "他一手撑膝、头低下去，只看见铁盔的盔顶与半张脸，盔顶小铜缨座不插缨；腰束宽革带，左腰悬一枚调兵金牌。"
    "背景是街口两侧列队的甲士虚影与半截旗杆。日光从左侧斜切，甲片边缘烧着一层金边。",

"EP031_S06": "全景，35mm，平视，深景深。街道两侧的百姓跪成两排、中间让出一条土路；"
    "画面前景偏左、在画面内三分之一处，一个白发老妇双膝着地、双手把一把线香举过头顶、香头亮着细红的点，"
    "她仰着脸、嘴巴张开在喊；她身后第一排有两个汉子也仰头张嘴，其中一个抬起手臂指向街心；"
    "背景沿街铺面的旗幡与挑檐压暗虚化，招牌上不出现可读文字。正午日光从街尽头直照过来，人群的背脊镶着一层白光。",

"EP031_S08": "近景，100mm 长焦，平视，浅景深。画框只收陈知白胸口以上，下缘切在衣襟的盘扣处。"
    "他下巴微抬、脖颈拉直，喉结正中的凹处被一柄剑的剑尖压住、皮肤陷下去一个小坑、坑边渗出一颗鲜红的血珠、将落未落；"
    "剑身从画面右上方斜插进来、反着一线冷光；他眼睛平视前方、嘴角带一点笑、肩膀反而往前倾。"
    "画面右缘只露出一截绯色官袖与握剑的腕子，不出现第二张脸。背景是二堂的屏风与烛影，虚化。"
    "烛光从左下方向上打，脸一半沉在暗里。",

"EP031_S10": "中近景，85mm，平视，浅景深。沈照夜在画面中央偏左、侧身站着，右手垂在身侧握一柄短刀、刀尖朝下、"
    "刀尖挂着一滴将落未落的血，深色窄袖上溅着几点暗红；她没看刀，眼睛平视画外，睫毛垂着、胸口起伏一次。"
    "画框下缘三分之一是倒在青砖上的人：一片深青官袍铺开、一只朝上的手松着、指边一小摊暗红血泊，只到肩部、不露出脸。"
    "背景是书房的书架与灯影，虚化。灯在右后方，只给她一道侧轮廓光。",

"EP031_S11": "中景，50mm，平视，浅景深。陈知白跪在画面中央偏左的新土前，背对镜头略侧，脊背挺直、双手按在膝上；"
    "他身上那件袍子从肩到胸口已经是明黄、胸前与两肩绣着清晰的金线五爪龙纹、龙鳞有立体绣线的高光，"
    "腰以下还是深青的蟒纹，两种颜色在腰线处硬接、接缝看得清。背景是翻起的黄土与一块歪斜的木牌，虚化。"
    "夕阳从正前方低角度压过来，人和土坡的轮廓都烧着橙红。",
}

# 有台词且露脸：补口型；动作在首帧已完成、只能靠后期的镜，motion 改成静态微动
MOTION = {
"EP031_S01": ("固定机位，画面静止，纸角被风轻轻掀动一下",
              "Static camera, the paper corner lifts slightly in the wind."),
"EP031_S02": ("极缓上摇，从泥地升到脸；人物开口说话、口型与台词同步，句末收一次呼吸",
              "Slow tilt up from the mud to his face; he speaks, lips moving with the line."),
"EP031_S03": ("固定机位，缓慢推近；人物开口说话、口型与台词同步",
              "Slow push-in; he speaks, lips moving with the line."),
"EP031_S04": ("固定机位，稳定构图；人物伏地开口说话、口型与台词同步",
              "Static camera; he speaks face down, lips moving with the line."),
"EP031_S08": ("固定机位，人物向前半步时轻微推近；人物开口说话、口型与台词同步，句末一次顿住",
              "Slight push-in as he leans half a step forward; he speaks, lips moving with the line."),
"EP031_S09": ("固定机位，缓推；人物低头开口说话、口型与台词同步",
              "Slow push-in; he speaks with head lowered, lips moving with the line."),
"EP031_S10": ("固定机位，极缓推近；人物开口说话、口型与台词同步，末 0.5 秒静止",
              "Slow push-in; she speaks, lips moving with the line, then holds still for the last half second."),
"EP031_S11": ("固定机位，极缓推近；人物开口说话、口型与台词同步，末 0.5 秒静止",
              "Slow push-in; he speaks, lips moving with the line, then holds still for the last half second."),
}


def patch():
    d = json.load(open(TBL, encoding="utf-8"))
    changed = []
    for s in d["shots"]:
        n = s["name"]
        if n in FRAME:
            s["frame"] = FRAME[n]
            changed.append(n + ":frame")
        if n == "EP031_S09":
            s["looks"] = {"摄政王": "甲胄"}
            changed.append("EP031_S09:looks")
        if n in MOTION:
            s["motion"], s["motion_en"] = MOTION[n]
            changed.append(n + ":motion")
    d["note"] = (d.get("note") or "") + "；2026-12-03 返工：S01 榜面改手动合成、S02/S06/S08/S09/S10/S11 重写首帧，S09 换甲胄，全部 motion 补口型与收尾"
    json.dump(d, open(TBL, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("已改：", len(changed), "项")
    for c in changed:
        print("  ", c)


def regen(names):
    import worker as W
    for n in names:
        fp = os.path.join(FR, "首帧_%s.png" % n)
        if os.path.exists(fp):
            os.remove(fp)
            print("删除旧图", os.path.basename(fp))
    W.fill_frames(P, EP, only=names)


if __name__ == "__main__":
    act = sys.argv[1] if len(sys.argv) > 1 else "patch"
    if act == "patch":
        patch()
    elif act == "frames":
        regen(sys.argv[2:])
