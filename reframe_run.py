"""按清单重跑首帧：先备份旧图，再逐集补帧（只跑清单里的镜）。"""
import json, os, shutil, sys, time

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
P = "project2"
sys.path.insert(0, ROOT)
import worker as W

todo = json.load(open(os.path.join(ROOT, "projects", P, "状态", "重跑首帧清单_20261203.json"), encoding="utf-8"))
FIRST = os.path.join(ROOT, "projects", P, "镜头", "首帧")
BAK = os.path.join(FIRST, "_旧_20261203")
os.makedirs(BAK, exist_ok=True)

moved = 0
for ep, items in todo.items():
    for it in items:
        src = os.path.join(FIRST, f"首帧_{it['name']}.png")
        if os.path.exists(src):
            shutil.move(src, os.path.join(BAK, f"首帧_{it['name']}.png"))
            moved += 1
print(f"旧图备份 {moved} 张 -> {BAK}", flush=True)

total = sum(len(v) for v in todo.values())
done = 0
t_all = time.time()
for ep, items in todo.items():
    names = [x["name"] for x in items]
    print(f"\n=== {ep}  {len(names)} 镜  {time.strftime('%H:%M:%S')}", flush=True)
    t0 = time.time()
    try:
        n = W.fill_frames(P, ep, only=names)
        print(f"=== {ep} 完成 {n}/{len(names)}  用时 {(time.time()-t0)/60:.1f} min", flush=True)
        done += n
    except Exception as e:
        print(f"=== {ep} 异常：{e}", flush=True)
    print(f"累计 {done}/{total}  已用 {(time.time()-t_all)/60:.1f} min", flush=True)

print(f"\n全部结束 {done}/{total}  总用时 {(time.time()-t_all)/60:.1f} min", flush=True)
