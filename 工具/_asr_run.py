import sys, json, os
sys.path.insert(0, r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂")
os.chdir(r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂")
import worker
r = worker.asr_check("project1", "E02")
print("result:", "None" if r is None else json.dumps(r["summary"], ensure_ascii=False))
if r:
    for k,v in r["by_shot"].items():
        print(k, round(v["ratio"],3), v["ok"], v["text"][:24])
print("items:", 0 if not r else len(r.get("items", [])))
