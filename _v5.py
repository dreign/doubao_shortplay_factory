# -*- coding: utf-8 -*-
import assets as A, worker as W
cases=[("E01","EP001_S01","陈知白"),("E05","EP005_S05","沈照夜"),("E21","EP021_S01","摄政王"),
       ("E24","EP024_S01","摄政王"),("E26","EP026_S01","沈照夜"),("E28","EP028_S01","陈知白"),
       ("E30","EP030_S08","陈知白"),("E30","EP030_S08","沈照夜"),("E31","EP031_S11","陈知白")]
for ep,sh,who in cases:
    p=A.pick_look("project2","人物",who,ep,{"looks":{}})
    lab=A.look_label("project2","人物",who,ep,{"looks":{}})
    print("%s %-12s %-4s -> %-8s %s" % (ep,sh,who,(p or {}).get("id") or "(空)", lab))
print()
r=W.prompt_pair("project2","E05","EP005_S05")
t=r.get("frame_auto") or ""
import re
m=re.search(r"人物服装[^。]*",t)
print("E05 S05 服装段:", (m.group(0)[:120] if m else "（无，说明走参考图）"))
print("参考图说明:", re.search(r"参考图说明：[^。]*",t).group(0)[:100] if re.search(r"参考图说明：[^。]*",t) else "无")
