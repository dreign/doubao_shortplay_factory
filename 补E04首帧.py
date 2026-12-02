import sys,time
sys.path.insert(0,r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂")
import worker as w
t0=time.time()
w.fill_frames("project1","E04")
print("总耗时 %.1f min" % ((time.time()-t0)/60))
