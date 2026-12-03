lines = open("index.html", encoding="utf-8").read().splitlines()
i = max(k for k,l in enumerate(lines) if "<script>" in l)
j = max(k for k,l in enumerate(lines) if "</script>" in l)
open("_tmp_check.js","w",encoding="utf-8").write("\n".join(lines[i+1:j]))
