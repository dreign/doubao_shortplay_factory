import sys, time
sys.path.insert(0, r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂")
import worker as W
t=time.time()
n=W.fill_frames("project2","E31")
print("E31 补帧 %d 镜 %.1f min"%(n,(time.time()-t)/60))
