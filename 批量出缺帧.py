"""E03 批量出缺帧：逐镜 POST /api/frame(auto=true)，轮询任务状态直到 done/failed。"""
import json
import os
import sys
import time
import urllib.request

ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
P = "project1"
EP = sys.argv[1] if len(sys.argv) > 1 else "E03"
PROJ = os.path.join(ROOT, "projects", P)
TASKS = os.path.join(PROJ, "状态", "帧任务.json")
FRAMES = os.path.join(PROJ, "镜头", "首帧")
API = "http://127.0.0.1:8901/api/frame"


def post(body):
    req = urllib.request.Request(API, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))


def tasks():
    if not os.path.exists(TASKS):
        return []
    try:
        return json.load(open(TASKS, encoding="utf-8"))
    except Exception:
        return []


def main():
    d = json.load(open(os.path.join(PROJ, "镜头", "首帧表_%s.json" % EP), encoding="utf-8"))
    ss = d["shots"] if isinstance(d, dict) and "shots" in d else d
    missing = [s["name"] for s in ss if not os.path.exists(os.path.join(FRAMES, "首帧_%s.png" % s["name"]))]
    print("缺帧 %d 镜：%s" % (len(missing), "、".join(missing)), flush=True)
    for i, shot in enumerate(missing, 1):
        t0 = time.time()
        try:
            r = post({"p": P, "ep": EP, "shot": shot, "auto": True})
        except Exception as e:
            print("%d/%d %s 提交失败 %s" % (i, len(missing), shot, e), flush=True)
            continue
        if not r.get("ok"):
            print("%d/%d %s 被拒：%s" % (i, len(missing), shot, r.get("error")), flush=True)
            continue
        tid = (r.get("task") or {}).get("id")
        while time.time() - t0 < 10 * 60:
            time.sleep(4)
            rec = next((x for x in tasks() if x.get("id") == tid), None)
            if rec and rec.get("state") in ("done", "failed"):
                print("%d/%d %s %s %.1fs %s" % (i, len(missing), shot, rec["state"],
                                                time.time() - t0, rec.get("out") or rec.get("error") or ""),
                      flush=True)
                break
        else:
            print("%d/%d %s 超时" % (i, len(missing), shot), flush=True)


if __name__ == "__main__":
    main()
