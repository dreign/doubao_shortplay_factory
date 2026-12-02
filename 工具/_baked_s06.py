import sys, os, json, io
sys.path.insert(0, r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂")
os.chdir(r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂")
import worker
ss=[s for s in worker.shots_of("project1","E02") if s["name"]=="E02_S06"]
print(json.dumps(worker.baked_text_check("project1","E02",ss), ensure_ascii=False))
