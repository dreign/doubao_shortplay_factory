import sys, os, json, io
sys.path.insert(0, r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂")
os.chdir(r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂")
import worker
r = worker.baked_text_check("project1", "E02", worker.shots_of("project1", "E02"))
print(json.dumps(r, ensure_ascii=False, indent=1))
json.dump(r, io.open(os.path.join("projects","project1","状态","baked_E02.json"),"w",encoding="utf-8"), ensure_ascii=False, indent=1)
