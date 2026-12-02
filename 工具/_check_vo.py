import subprocess, re, os, json, sys
root = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
FF = json.load(open(os.path.join(root, "recipes.json"), encoding="utf-8"))["ffmpeg"]
p = os.path.join(root, "projects", "project1")
vo = os.path.join(p, "产出", "配音", "E02")
def info(f):
    r = subprocess.run([FF, "-hide_banner", "-i", f], capture_output=True, encoding="utf-8", errors="ignore")
    o = r.stderr or ""
    d = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", o)
    v = re.search(r"Video: .*?, (\d+)x(\d+)", o)
    a = "Audio: aac" in o
    return (float(d.group(3)) if d else 0), (v.group(1) + "x" + v.group(2) if v else "-"), a
for f in sorted(os.listdir(vo)):
    if not f.endswith(".mp4"):
        continue
    du, res, has = info(os.path.join(vo, f))
    print("%-12s %6.2fs %-9s audio=%s" % (f.replace(".mp4", ""), du, res, has))
du, res, has = info(os.path.join(p, "产出", "成片", "E02_预览.mp4"))
print("成片 %6.2fs %s audio=%s" % (du, res, has))
