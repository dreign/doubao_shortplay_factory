import sys, time
sys.path.insert(0, r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂")
import worker as W
t=time.time()
n=W.fill_frames("project2","E31",only=["EP031_S08","EP031_S11"])
print("重出 %d 镜 %.1f min"%(n,(time.time()-t)/60))
