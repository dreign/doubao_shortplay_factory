# -*- coding: utf-8 -*-
"""E07 首帧 frame 重写 + plan/refs 校正（写法同 E04–E06，见 9.3 节）。"""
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

SCN = "县衙大牢"

DATA = {
    "EP007_S01": dict(plan="P04/F04", refs=[SCN], frame=
        "大全景，24mm，机位在阶口高处向下俯拍。湿漉漉的石阶从画面下缘一路坠进黑暗，两侧土墙返潮泛黑，墙根积着脏水，再往深处只剩一片浓黑。左上方一格小窗漏下灰白天光，在第三级石阶上摊开一小块冷白，其余全沉在阴影里。"),
    "EP007_S02": dict(plan="P02/F02", refs=["陈知白", "周德海", SCN], frame=
        "中景偏近，50mm，平视，双人同框。陈知白在画面中央偏左，深青官袍，抬起袖口掩住口鼻，下巴微收，眼睛盯着前方；周德海在他右后方半步，弓着腰跟，双手缩在袖里，一只脚尖在湿地上打滑。背景牢门栅栏虚成一片黑竖条。光从左后小窗斜切进来，冷白，两张脸只一侧有硬边。"),
    "EP007_S03": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "中景，35mm，略低机位，跟拍。陈知白在画面中央，背对镜头往牢道深处走，官袍下摆被人抓住往下坠；牢道两侧栅栏后十几只手伸出来，指节粗黑，抓着木栏。背景两侧牢房塌成暗块，尽头一点火把光。顶光偏冷，落在他的肩线和那些手上。"),
    "EP007_S04": dict(plan="P04/F04", refs=[SCN], frame=
        "大特写，100mm，贴地平视。一只指甲缝里全是黑泥的手从画面右缘伸进来，五指死死攥住一片深青袍角，指背青筋鼓起。画面里没有面孔，背景是失焦的湿泥地和半截木栏。光从左上方擦过手背，冷灰，指缝里积着暗影。"),
    "EP007_S05": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "近景，85mm，略高于视线俯拍。陈知白站在画面中央偏右，微微低头，视线落在自己左侧袍角上，右手抬到腰际停住，没有去掰；头发束得紧，额角一层薄汗。背景牢房栅栏全部虚化，只见几道竖向暗纹。冷白光从左上斜下，打在他半边脸上。"),
    "EP007_S06": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "中景，50mm，平视。陈知白在画面中央，侧身向前，右手正一根一根掰开抓在袍角上的手指，左手压着衣襟，那只枯手已经开始往下垂。背景牢道向后退成暗色长廊，两侧栅栏只剩轮廓。冷白天光从右上方落下，照亮他的手背和那截枯瘦指节。"),
    "EP007_S07": dict(plan="P01/F01", refs=["赵文远", SCN], frame=
        "中景偏近，50mm，平视略侧。赵文远在画面中央，青灰囚衣，从草堆上撑起身，双手在胸前抱拳、右手叠在外，头微低，肩上还沾着草屑。背景是斑驳牢墙和一束从高窗落下的光柱，其余压在暗里。主光从那束天窗光来，冷白，打在他半边脸和手背上。"),
    "EP007_S08": dict(plan="P04/F04", refs=[SCN], frame=
        "大特写，100mm，俯拍。一双手摊在膝上，指关节肿大变形，指腹结着一层黄硬茧，指甲修得很短，指缝里嵌着洗不掉的墨痕。画面内没有面孔，背景是失焦的草堆和青灰囚衣布料。冷白顶光从正上方压下，把每一道裂口都照出硬边。"),
    "EP007_S09": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "近景，85mm，平视偏侧，浅景深。周德海在画面中央偏左，深绿官袍，身体前倾凑近，一只手拢在嘴边压着嗓子说话，眼睛往画面右上方瞟；画面右缘一片深青色肩背虚影，不露脸。背景牢门与栅栏糊成暗块。光从左侧火把来，暖橙打在他右脸，左脸沉在黑里。"),
    "EP007_S10": dict(plan="P02/F02", refs=["陈知白", "赵文远", SCN], frame=
        "中景，40mm，平视，过肩双人。陈知白在画面前景左侧，侧身回头，肩线转过来一半，只露侧脸；赵文远在画面右侧稍后，站在草堆边，青灰囚衣，抬眼看过来，嘴唇刚动。背景牢墙与栅栏虚化。天窗冷白光从上方斜落，在两人之间划出一道光带。"),
    "EP007_S11": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "特写，85mm，侧后方平视。只拍陈知白的左肩与颈侧，深青官袍的肩线绷起一道硬褶，脖颈上一根筋轻轻凸起，下颌边缘入画一点点，不露正脸。背景全虚，只有牢墙暗纹。冷白光从右上方擦过肩头，把布料纹路照得很清楚。"),
    "EP007_S12": dict(plan="P04/F04", refs=[SCN], frame=
        "大特写，100mm，俯拍。一只左手垂在身侧，指节红肿发亮，手背上裂开几道细口，指甲边缘翻着白皮。画面内只有这一只手，没有面孔，背景是失焦的深青袍摆和湿泥地。冷白顶光直落，红肿处反着一点湿光。"),
    "EP007_S13": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "近景，85mm，背后偏侧。陈知白背对镜头站在画面中央偏右，只露后脑与半张侧脸，束发布带垂在颈后，肩背一动不动。背景牢道尽头的火把虚成一团橙点。冷白天光从前方来，只勾出他脸的轮廓线，后颈仍在阴影里。"),
    "EP007_S14": dict(plan="P02/F02", refs=["陈知白", "周德海", SCN], frame=
        "中景，50mm，平视，双人同框。陈知白在画面左侧侧身站着不动，下颌绷紧，视线越过画面右缘；周德海在右后方半步，弓着背讪笑，嘴角扯开、眼睛没笑，双手搓在身前。背景牢房栅栏虚成竖条。左侧冷白天光、右侧火把暖光，两张脸一半冷一半暖。"),
    "EP007_S15": dict(plan="P01/F01", refs=["陈知白", SCN], frame=
        "近景，85mm，平视。陈知白在画面中央偏左，缓缓侧过脸，视线斜向右下方，眼神平得没有起伏，嘴唇闭着。画面右缘一小片深绿官袍虚影，不露脸。背景牢墙全虚。冷白侧光从左边来，只照亮他鼻梁到颧骨这一段。"),
    "EP007_S16": dict(plan="P01/F01", refs=["周德海", SCN], frame=
        "大特写，100mm，平视。周德海的额头与鼻梁上半部占满画面，油汗从发际线渗出来聚成几颗亮珠往下淌，眉毛湿成一绺，眼睛在画面上缘、眼白泛红。背景全虚成暗色。暖橙火把光从左下打上来，汗珠上是硬高光，额角皱纹的阴影很深。"),
    "EP007_S17": dict(plan="P01/F01", refs=["陈母", SCN], frame=
        "中景偏近，50mm，略低机位。陈母蹲在画面中央偏右的墙角，披散的花白头发盖住半张脸，双臂抱着膝盖，身子前后微晃，嘴唇在动。背景是斑驳牢墙与一堆发黑的稻草，其余沉在暗里。唯一光源是左上方的天窗冷白光，落在她头顶和白发上，脸埋在阴影里。"),
    "EP007_S18": dict(plan="P04/F04", refs=[SCN], frame=
        "特写，85mm，贴地平视。一双黑布官靴停在湿泥地上，靴尖朝画面深处，靴底边缘沾着泥，袍摆垂下来遮住靴口一半。画面里没有面孔与上半身，背景是失焦的石板缝和一小滩积水。冷白天光从左上斜切，在靴面上落下一道亮边。"),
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

    for ep in ("E07",):
        fp = os.path.join(ROOT, "镜头", "首帧表_%s.json" % ep)
        shutil.copyfile(fp, os.path.join(BAK, "首帧表_%s_%s.json" % (ep, stamp)))
        d = json.load(open(fp, encoding="utf-8"))
        touched = 0
        for s in d["shots"]:
            new = DATA.get(s["name"])
            if not new:
                print("!! 未提供", s["name"])
                continue
            bad = [r for r in new["refs"] if r not in kinds]
            if bad:
                print("!! refs 不在索引", s["name"], bad)
            s["frame"] = new["frame"]
            s["refs"] = list(new["refs"])
            s["plan"] = new["plan"]
            parts = [x.strip(" 。") for x in re.split(r"[，；。]", new["frame"]) if x.strip()]
            s["anchors"] = parts[1:4]
            touched += 1
        prev = ""
        for s in d["shots"]:
            first = (s["anchors"] or [""])[0]
            s["handoff"] = ("接 %s（同一场景、同一束光，陈设位置延续）；本镜起点：%s。" % (prev, first)
                            if prev else ("开场：%s。" % first))
            prev = s["name"]
        json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        lens = [len(re.sub(r"\s", "", s["frame"])) for s in d["shots"]]
        print("%s 重写 %d 镜  frame 字数 %d–%d（均值 %.0f）" % (ep, touched, min(lens), max(lens), sum(lens) / len(lens)))
    print("备份 ->", BAK)


if __name__ == "__main__":
    main()