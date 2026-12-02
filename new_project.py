"""新建一个短剧项目骨架。用法: python new_project.py project2 "剧名" [--copy-assets]
生成 projects/project2 的目录、project.json、首帧表模板、占位说明。"""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
DIRS = ["剧本", "资产/人物", "资产/场景", "资产/道具", "镜头/首帧",
        "产出/预览", "产出/正式", "产出/配音", "产出/成片", "产出/质检", "日志", "状态"]

if __name__ == "__main__":
    pid, title = sys.argv[1], sys.argv[2]
    root = os.path.join(HERE, "projects", pid)
    if os.path.exists(root):
        sys.exit(f"{pid} 已存在")
    for d in DIRS:
        os.makedirs(os.path.join(root, d), exist_ok=True)
    json.dump({"id": pid, "title": title, "alias": title, "genre": "待定",
               "format": {"aspect": "9:16", "fps": 24, "episodes": 0, "target_sec": 75},
               "stage": "新建，待导入剧本", "created": time.strftime("%Y-%m-%d")},
              open(os.path.join(root, "project.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump({"episode": "E01", "scene": "待填", "note": "每镜: name/len(124 或 192)/motion/line/frame",
               "shots": []}, open(os.path.join(root, "镜头", "首帧表_E01.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    open(os.path.join(root, "README.md"), "w", encoding="utf-8").write(
        f"# {title}\n\n1. 剧本/EP001/剧本.md —— 用 short-drama-write 写\n"
        "2. 资产/ —— 人物定妆、场景空镜，命名 `角色_定妆底图.png`\n"
        "3. 镜头/首帧表_E01.json —— 每镜 name/len/motion/line\n"
        "4. 镜头/首帧/首帧_<镜名>.png —— 1152×2048 竖版\n"
        "5. 打开 http://127.0.0.1:8901 点「整集预览」→ 满意后「整集正式」→「配音成片」\n")
    print(root)
