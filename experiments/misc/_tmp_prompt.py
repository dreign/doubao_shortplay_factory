# -*- coding: utf-8 -*-
import worker as W
for ep, sh in [("E31","EP031_S06"), ("E09","EP009_S01"), ("E31","EP031_S11")]:
    r = W.prompt_pair("project2", ep, sh)
    t = r.get("frame_auto") or ""
    print("="*20, ep, sh, "群演段:", "群演（没有参考图" in t)
    print(t[:900])
    print()
