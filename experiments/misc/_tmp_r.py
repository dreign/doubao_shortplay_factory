# -*- coding: utf-8 -*-
import refcheck as R
for nm in ["钦差服（玄色蟒袍）","圣旨（黄绫）","李大人（李崇）","城外乱坟（陈父坟）","明黄龙袍","陈知白·钦差蟒袍","周德海","县衙门口"]:
    st, info = R.resolve_ref("project2", nm, "E17", {})
    print("%-20s %-10s %s" % (nm, st, (info.get("file") or "").split("\\")[-1] or info.get("inferred","")))
