import subprocess, sys, os, time, urllib.request
d = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂"
subprocess.Popen([sys.executable, "serve.py"], cwd=d,
                 stdout=open(os.path.join(d, "serve.log"), "a", encoding="utf-8"),
                 stderr=subprocess.STDOUT, creationflags=0x00000008)
for i in range(20):
    time.sleep(0.6)
    try:
        urllib.request.urlopen("http://127.0.0.1:8901/api/overview?p=project1", timeout=5).read()
        print("up after", i)
        break
    except Exception as e:
        print("wait", i, e)
