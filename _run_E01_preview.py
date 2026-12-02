import sys,os
sys.path.insert(0, r'C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂')
os.chdir(r'C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂')
import worker as W
W.do_render("project1","E01","preview", force=True)
