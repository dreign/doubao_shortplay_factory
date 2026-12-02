import sys,time
sys.path.insert(0,r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂")
import worker as w
names=["E04_S01","E04_S03","E04_S04","E04_S05","E04_S08"]
for n in names:
    t0=time.time(); r=w.render_shot("project1","E04",next(s for s in w.shots_of("project1","E04") if s["name"]==n),"preview")
    print(n,r,"%.1fmin"%((time.time()-t0)/60),flush=True)
