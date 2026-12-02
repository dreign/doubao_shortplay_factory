# -*- coding: utf-8 -*-
"""新建一个短剧项目骨架。

用法（CLI）:
  python new_project.py project3 "新剧名" [--modern] [--episodes 30] [--anchor "架空明制王朝"]
也供 serve.py 的 POST /api/project_new 调用（create_project）。

产物:
  projects/<id>/project.json          项目元信息
  projects/<id>/项目设定/世界锁定.json  时代锚 + 三档强度（默认 lite）
  projects/<id>/项目设定/视觉设定.md    条目骨架（人物/造型/地点/道具各一条示例）
  projects/<id>/镜头/首帧表_E01.json   空分镜表
  以及 剧本/资产/产出/日志/状态 等空目录
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ_ROOT = os.path.join(HERE, "projects")
DIRS = ["剧本", "项目设定", "资产/人物", "资产/场景", "资产/道具", "资产/历史",
        "镜头/首帧", "产出/预览", "产出/正式", "产出/配音", "产出/成片", "产出/质检",
        "日志", "状态"]
ID_RE = re.compile(r"^[a-z][a-z0-9_\-]{1,29}$")

LOCK_PERIOD = {
    "mode": "period",
    "lock_level": "lite",
    "era": "架空古代中国",
    "era_en": "a fictional pre-modern Chinese era",
    "anchor_zh": "架空古代中国，纯中式",
    "anchor_en": "a fictional pre-modern Chinese era, Han Chinese only",
    "anchor_note": "只有 anchor_zh 这一句逐镜拼进首帧提示词；lock_level= lite(19字) / standard(36字) / full(178字，含禁用清单)；"
                   "ban_zh 只用于剧本标红，不进画面提示词。",
    "must_zh": [],
    "ban_zh": [],
    "tone": "低饱和、自然光与烛火照明、电影级写实、轻颗粒胶片质感",
    "wardrobe_zh": {},
}
LOCK_MODERN = {
    "mode": "modern",
    "lock_level": "lite",
    "era": "当代（2020 年代）中国一线城市",
    "era_en": "present-day urban China, 2020s",
    "anchor_zh": "当代（2020 年代）中国一线城市",
    "anchor_en": "present-day urban China, 2020s",
    "anchor_note": "只有 anchor_zh 这一句逐镜拼进首帧提示词；ban_zh 只用于剧本标红，不进画面提示词。",
    "must_zh": [],
    "ban_zh": [],
    "tone": "自然光与城市夜景、电影级写实、轻颗粒胶片质感",
    "wardrobe_zh": {},
}

VS_TPL = """# 《%s》视觉设定

> 用途：分镜「出场设定」按条目标题引用；标题格式固定为 `## 人物 · 名称` / `## 造型 · 名称` / `## 地点 · 名称` / `## 道具 · 名称`，引用时名称须与标题完全一致。
> 基准：%s

---

## 人物 · 主角

（年龄、身高体态、脸型五官、发式、手部细节；最后一行写「**气质锚点**：……」）

---

## 造型 · 主角·默认造型

生效：EP001–%s

（服装款式与面料、鞋、配饰；最后一行写「**连戏锁**：……」）

---

## 地点 · 主场景

（方位、建筑材质与颜色、陈设、光源与时段）

---
"""

README_TPL = """# %s

1. `剧本/EP001/剧本.md` —— 用 short-drama-write 写
2. `项目设定/视觉设定.md` —— 人物 / 造型 / 地点 / 道具，条目名会被分镜和资产库引用
3. `项目设定/世界锁定.json` —— 时代锚（逐镜拼进提示词的那一句），面板上可切三档强度
4. 资产库点「一键生成缺图」出人物定型图与场景空镜
5. `镜头/首帧表_E01.json` —— 每镜 name/len/motion/line
6. 打开 http://127.0.0.1:8901 点「整集预览」→ 满意后「整集正式」→「配音成片」
"""


def next_id(prefix="project"):
    n = 1
    while os.path.exists(os.path.join(PROJ_ROOT, "%s%d" % (prefix, n))):
        n += 1
    return "%s%d" % (prefix, n)


def create_project(pid, title, alias=None, genre="待定", episodes=0, mode="period",
                   anchor_zh="", anchor_en="", fps=24, aspect="9:16", target_sec=75):
    """建一个项目骨架；返回 project.json 的 dict。已存在则抛 ValueError。"""
    pid = (pid or "").strip()
    if not ID_RE.match(pid or ""):
        raise ValueError("目录名只能是小写字母开头、由 a-z 0-9 _ - 组成，2–30 位")
    title = (title or "").strip()
    if not title:
        raise ValueError("剧名不能为空")
    root = os.path.join(PROJ_ROOT, pid)
    if os.path.exists(root):
        raise ValueError("项目 %s 已存在" % pid)
    mode = "modern" if mode in ("modern", "当代", "都市") else "period"
    lock = dict(LOCK_MODERN if mode == "modern" else LOCK_PERIOD)
    if anchor_zh.strip():
        lock["anchor_zh"] = anchor_zh.strip()
        lock["era"] = anchor_zh.strip()
    if anchor_en.strip():
        lock["anchor_en"] = anchor_en.strip()
    try:
        episodes = max(0, int(episodes or 0))
    except Exception:
        episodes = 0
    meta = {"id": pid, "title": title, "alias": alias or title, "genre": genre or "待定",
            "format": {"aspect": aspect, "fps": int(fps or 24), "episodes": episodes,
                       "target_sec": target_sec},
            "era": lock["era"],
            "stage": "新建，待导入剧本", "created": time.strftime("%Y-%m-%d")}
    for d in DIRS:
        os.makedirs(os.path.join(root, d), exist_ok=True)
    json.dump(meta, open(os.path.join(root, "project.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    json.dump(lock, open(os.path.join(root, "项目设定", "世界锁定.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    last_ep = max(1, episodes or 1)
    open(os.path.join(root, "项目设定", "视觉设定.md"), "w", encoding="utf-8").write(
        VS_TPL % (title, lock["anchor_zh"], "EP%03d" % last_ep))
    json.dump({"episode": "E01", "scene": "待填", "note": "每镜: name/len(124 或 192)/motion/line/frame",
               "storyboard": False, "shots": []},
              open(os.path.join(root, "镜头", "首帧表_E01.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    open(os.path.join(root, "README.md"), "w", encoding="utf-8").write(README_TPL % title)
    return meta


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    pid = args[0] if args else next_id()
    title = args[1] if len(args) > 1 else pid
    mode = "modern" if "--modern" in sys.argv else "period"
    eps = 0
    anchor = ""
    for i, a in enumerate(sys.argv):
        if a == "--episodes" and i + 1 < len(sys.argv):
            eps = sys.argv[i + 1]
        if a == "--anchor" and i + 1 < len(sys.argv):
            anchor = sys.argv[i + 1]
    print(json.dumps(create_project(pid, title, episodes=eps, mode=mode, anchor_zh=anchor),
                     ensure_ascii=False))
