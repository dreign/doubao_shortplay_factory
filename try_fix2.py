"""验证假设：诱发多格的是「接戏/本镜/空间锚」这类分镜语。去掉它们再试。"""
import json, os, sys, time

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
sys.path.insert(0, ROOT)
import worker as W

P, EP, NAME = "project2", "E17", "EP017_S03"
d = json.load(open(W.pfile(P, "镜头", f"首帧表_{EP}.json"), encoding="utf-8"))
s = next(x for x in d["shots"] if x["name"] == NAME)
files, roles = W.frame_ref_files(P, s.get("refs") or [], EP, s)

prompt = (
    "【时代】架空明制王朝（大晟），纯汉制。参考图说明：<image1>是县衙门口（场景）。"
    "画面内容：一只手在画面中央，两半青白玉合拢，玉面刻着「承天启运」四字，"
    "一道裂纹横穿字面、笔画刚刚续上。近景特写，浅景深，背景虚化成门口的石阶与门框。"
    "低饱和青灰冷调，烛火暖橙主光，电影级写实，轻颗粒胶片质感。"
    "只输出一幅完整画面：整幅一张照片，不分格、不做多视角拼版、不并排小图、不加边框。"
)
print(prompt + "\n")

dst = W.pfile(P, "镜头", "首帧", "候选", f"首帧_{NAME}_fix2_{time.strftime('%H%M%S')}.png")
from frame_engine import generate
t0 = time.time()
ok, msg, sec = generate(files, prompt, dst, tag=f"fix2_{EP}_{NAME}")
print("OK=", ok, "SEC=", round(time.time() - t0, 1), "->", dst)
