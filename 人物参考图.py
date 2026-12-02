"""人物定型参考稿生成：模板 + 人物描述 → Qwen Image 2.1（9:16 灰底四视图）。

用法：python 人物参考图.py 苏念念 [seed]
      python 人物参考图.py all
产物：projects/project1/资产/人物/定型稿/<名>_定型稿_<ts>.png
"""
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(HERE, "projects", "project1")
ASSET = os.path.join(PROJ, "资产", "人物")
OUT = os.path.join(ASSET, "定型稿")

with open(os.path.join(HERE, "人物参考图模板.txt"), encoding="utf-8") as f:
    TPL = f.read().strip()

# 人物描述（依据剧本台词 + 现有定妆底图补写）
CHARS = {
    "苏念念": "苏念念，28岁，女性，身高中等偏瘦，冷白皮。鹅蛋脸，下颌线清瘦，眉毛平直略淡，杏眼单眼皮，眼神克制清冷，鼻梁细直，唇形薄而自然，不笑时嘴角平。黑色齐耳短发，发丝顺直微内扣。上身穿米白色圆领羊绒薄毛衣（面料柔软无花纹），下身穿深灰色直筒长裤，脚穿白色帆布球鞋。全身无首饰，素颜无浓妆，职业为会计，整体干净、克制、有距离感。",
    "顾北辰": "顾北辰，32岁，男性，身高约186cm，肩宽腿长，体态挺拔。长方脸，眉骨高，浓眉压眼，单眼皮狭长，眼神冷硬，鼻梁高挺，薄唇紧抿，下颌线条利。黑色短发全部向后梳成背头，发丝有光泽。身穿深炭灰色三件套西装（西服外套+同色马甲+西裤，精纺羊毛面料，肩线挺括、裤线笔直），内搭纯白衬衫，深灰色领带，脚穿黑色系带牛津皮鞋。左手腕戴黑色皮带机械腕表。整体是顾氏集团 CEO 气场，冷峻、禁欲、压迫感强。",
    "顾夫人": "顾夫人，60岁，女性，身材保养得宜偏瘦，站姿端着。窄长脸，眼皮略垂，眼尾有细纹，眼神精明凌厉，鼻梁高，唇涂深豆沙色口红。黑发盘成低发髻，鬓角整齐无碎发。身穿墨绿色长外套（丝绒质感有柔光），内搭墨绿真丝衬衫，颈间一串白色珍珠项链（珠子均匀），耳戴珍珠耳钉，脚穿墨绿细跟皮鞋，手提高级手袋。整体是南州豪门老夫人，贵气、克制、带城府。",
    "顾老爷子": "顾老爷子，70岁，男性，身高中等偏瘦但腰背尚直。方形阔脸，法令纹深，眉毛花白但浓，眼神沉稳带威压，鼻头圆，嘴唇薄。花白短发向后梳整齐，鬓角斑白。身穿深藏青色中式立领对襟外套（厚棉麻面料），内搭灰白中式衬衣，下穿同色系宽松长裤，脚穿黑色布面便鞋。左手拄深色乌木手杖，右手拇指戴深绿翡翠扳指。整体是顾家老太爷，威严、慢、沉。",
    "苏母": "苏母，55岁，女性，微胖，肩背略圆。圆脸，脸颊有肉，眉毛细弯，眼睛温和偏小，眼角皱纹明显，鼻翼宽，唇色淡。黑色短发中分，发根夹杂白发，脑后简单扎起。身穿暗红色针织开衫（起球的旧毛线质感），内搭碎花圆领棉布衬衫，下穿黑色休闲长裤，脚穿深色布鞋，手挽一只旧布购物袋。整体是节俭操劳的市井母亲，温吞、隐忍。",
    "苏强": "苏强，30岁，男性，偏壮，脖子短。圆方脸，颧骨外扩，眉毛粗乱，眼睛小而外眼角下垂，鼻翼宽厚，嘴唇厚，下巴有短胡茬。寸头黑色短发。身穿松松垮垮的黑色仿皮夹克（表面有磨损光泽），内搭洗旧的灰色圆领T恤，下穿深蓝色牛仔裤，脚踩脏污的运动鞋。右手腕戴粗金链手串，指间夹烟。整体是游手好闲、爱占便宜的市井混子。",
    "王姨": "王姨，50岁，女性，身形利落偏瘦。长脸，额头宽，眉毛修得整齐，眼睛细长带笑意，鼻梁直，唇薄，说话时嘴角上挑。棕黑色短发烫成内扣波波头，鬓角服帖。身穿浅灰色针织连衣裙外罩米白围裙（家务时系着，布料干净），脚穿黑色软底平底鞋。耳戴小颗珍珠耳钉。整体是顾家老管家，妥帖、机敏、会看眼色。",
    "小美": "小美，26岁，女性，娇小圆润。小圆脸，苹果肌饱满，眉毛弯弯，眼睛圆大有神，鼻头小巧，嘴唇偏厚涂淡粉色唇釉。栗棕色齐肩发，发尾微卷，额前有薄刘海。身穿奶白色奶茶店工作T恤（胸前有围裙带），下身浅蓝色直筒牛仔裤，脚穿白色运动鞋，头戴米色棒球帽。手腕戴细银手链。整体是活泼话多的闺蜜型店员，元气、爱笑。",
}


def gen(name, seed=0):
    src = os.path.join(ASSET, name + "_定妆底图.png")
    refs = [src] if os.path.exists(src) else []
    prompt = TPL.replace("{人物描述}", CHARS[name])
    os.makedirs(OUT, exist_ok=True)
    dst = os.path.join(OUT, "%s_定型稿_%s.png" % (name, time.strftime("%Y%m%d_%H%M%S")))
    import frame_engine
    seed = seed or random.SystemRandom().randint(1, 2 ** 31 - 1)
    ok, msg, sec = frame_engine.generate(refs, prompt, dst, seed=seed, tag="定型_" + name,
                                        width=864, height=1536, prefix="定型稿")
    print(json.dumps({"name": name, "ok": ok, "msg": msg, "sec": sec, "out": dst,
                      "seed": seed, "ref": bool(refs)}, ensure_ascii=False))
    return ok


if __name__ == "__main__":
    who = sys.argv[1] if len(sys.argv) > 1 else "all"
    sd = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    todo = list(CHARS) if who == "all" else [who]
    for i, n in enumerate(todo, 1):
        print("=== %d/%d %s" % (i, len(todo), n), flush=True)
        gen(n, sd)
