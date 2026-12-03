# -*- coding: utf-8 -*-
"""project3 资产落盘：两张道具图入库 + 索引登记 + 视觉设定重写 + 剧本解析自检。"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import assets as A  # noqa: E402
import script_engine as SE  # noqa: E402

P = "project3"
ROOT = os.path.join(HERE, "projects", P)
PROP_DIR = os.path.join(ROOT, "资产", "道具")
os.makedirs(PROP_DIR, exist_ok=True)

# ---------- 1. 图片入库 ----------
copied = []
for src, name in ((r"C:\Users\Administrator\Downloads\单卷.png", "单卷.png"),
                  (r"C:\Users\Administrator\Downloads\大包装.png", "大包装.png")):
    dst = os.path.join(PROP_DIR, name)
    if os.path.exists(dst):
        bd = os.path.join(ROOT, "资产", "历史")
        os.makedirs(bd, exist_ok=True)
        import time
        shutil.copyfile(dst, os.path.join(bd, "%s_%s" % (time.strftime("%Y%m%d_%H%M%S"), name)))
    shutil.copyfile(src, dst)
    copied.append([name, os.path.getsize(dst)])

# ---------- 2. 索引 ----------
idx = A.load_index(P)
idx.setdefault("人物", {})
for junk in ("镜头", "画面", "主角"):
    idx["人物"].pop(junk, None)
idx["人物"]["掌柜"] = {"default": "", "looks": []}
idx["人物"]["大娘"] = {"default": "", "looks": []}
idx.setdefault("场景", {})
idx["场景"]["古代杂货铺门口"] = {"default": "", "looks": []}
idx.setdefault("道具", {})
idx["道具"]["单卷"] = {"default": "单卷.png", "looks": []}
idx["道具"]["大包装"] = {"default": "大包装.png", "looks": []}
A.save_index(P, idx)

# ---------- 3. 视觉设定 ----------
VS = """# 《纸友真真》视觉设定

> 用途：分镜「出场设定」按条目标题引用；标题格式固定为 `## 人物 · 名称` / `## 造型 · 名称` / `## 地点 · 名称` / `## 道具 · 名称`，引用时名称须与标题完全一致。
> 基准：宋代 · 市井 · 9:16 竖屏

---

## 人物 · 掌柜

三十岁上下男子，中等偏高、清瘦挺拔；窄长脸、眉骨清晰、单眼皮、鼻梁挺直、下颌线利落；头发全束成髻，用木簪固定，额前无碎发；手指修长、指节分明、指腹有薄茧。宋制交领短褐，靛青半臂，腰间灰布带，袖口收紧便于理货。

**气质锚点**：市井里练出来的沉稳，先看人再看货，笑起来眼角先动。

---

## 人物 · 大娘

五十岁上下妇人，身材矮壮；圆脸，皮肤被日头晒得微红，眼角与嘴角细纹明显，眉毛稀疏；头发挽成圆髻，包一块洗得发白的蓝布帕；手背粗糙、指节粗大、指甲修得短平。宋制灰褐交领短襦、深色围裙，袖口挽到小臂。

**气质锚点**：做买卖先挑刺，眼睛只盯着手里的货，真香之后嘴上还要再撑一句。

---

## 地点 · 古代杂货铺门口

宋代市井街面，青石板路，木质铺面与挑檐，门前两级石阶；柜台为深色木料，摆陶罐、竹筐、成捆草纸与秤；上午散射天光，光线柔和，无强烈阴影；画面内不出现任何现代物件与文字。

---

## 道具 · 单卷

白色粗卷纸一卷，直径约 12 cm、高约 20 cm，圆柱体；纸面有细密纤维纹理与轻微压痕，颜色偏暖米白，不是纯白；外层纸边自然贴合，无印刷、无商标。使用痕迹：表面有手指捏出的浅折痕。

---

## 道具 · 大包装

十八卷整提包装，长方形提装，约 40×28×20 cm；蓝白配色，青蓝底配白色字样，正面印「18卷·家庭实惠装」，顶部有手提孔；外覆半透明膜，边角有轻微压皱，可见内部整齐码放的白色卷纸。
"""
vsp = os.path.join(ROOT, "项目设定", "视觉设定.md")
with open(vsp, "w", encoding="utf-8", newline="\n") as f:
    f.write(VS)

# ---------- 4. 剧本解析自检 ----------
md = open(os.path.join(ROOT, "剧本", "EP001", "剧本.md"), encoding="utf-8").read()
ps = SE.parse_script(md, "EP001")
print(json.dumps({
    "copied": copied,
    "index": {k: list(v.keys()) for k, v in A.load_index(P).items() if isinstance(v, dict)},
    "parse": {
        "title": ps["title"],
        "scenes": [(s["id"], s["int_ext"], s["place"], s["time"], len(s["shots"])) for s in ps["scenes"]],
        "shots": len(ps["shots"]),
        "dialogue": [(x["speaker"], x["body"][:14]) for x in ps["lines"] if x["kind"] == "dialogue"],
        "est": ps["est"],
        "issues": ps.get("issues"),
    },
}, ensure_ascii=False, indent=1))
