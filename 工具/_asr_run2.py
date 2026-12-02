import sys, json, os
sys.path.insert(0, r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂")
os.chdir(r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂")
import worker
r = worker.asr_check("project1", "E02")
print("r:", None if r is None else r["summary"])
