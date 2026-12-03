# -*- coding: utf-8 -*-
import json,glob,os,re
import assets as A
PEOPLE=["陈知白","沈照夜","周德海","李大人","摄政王","太后","赵文远","陈父","陈母"]
KEY={"素衣医女":["医女","素衣"],"暗卫窄袖":["暗卫","窄袖","夜行"],"宫装":["宫装","宫裙","钗环"],
     "钦差蟒袍":["蟒袍","钦差服"],"青衫书生":["青衫","书生"],"太子常服":["太子常服","杏黄"],
     "素色常服":["素色常服","素袍","常服"],"明黄龙袍":["龙袍","明黄"],"青袍县令":["青袍","县令服"],
     "逃命软巾":["软巾","逃命","狼狈"],"绯袍":["绯袍"],"绯袍下狱":["下狱","囚"],"蟒袍":["蟒袍"],
     "朝服":["朝服"],"甲胄":["甲胄","铠甲"]}
idx=A.load_index("project2")
out=[]
for f in sorted(glob.glob("projects/project2/镜头/首帧表_E*.json")):
    if re.search(r"_bak_",f): continue
    ep=re.search(r"(E\d+)\.json",f).group(1)
    for s in json.load(open(f,encoding="utf-8")).get("shots",[]):
        refs=s.get("refs") or []
        body=(s.get("frame") or "")+(s.get("motion") or "")
        for who in PEOPLE:
            if who not in refs and who not in body: continue
            look=(s.get("looks") or {}).get(who) or "（自动）"
            hit=[k for k,ws in KEY.items() if any(w in body for w in ws)]
            out.append((ep,s.get("name"),who,look,"/".join(hit)))
# 只打印带造型关键词或显式 looks 的
for r in out:
    if r[3]!="（自动）" or r[4]:
        print("%s %-12s %-5s looks=%-10s 正文提到=%s" % r)
