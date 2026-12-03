"""补测：preview 107 帧复查 + r2v_preview（预览双人 480p）124 帧。"""
import glob, json, os, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import worker as W

P = "project2"
LOG = os.path.join(HERE, "状态", "帧长基准_20261203.jsonl")
PROMPT = ('The woman in a dark blue narrow-sleeved robe steps back half a pace, '
          'eyes fixed on the man before her. Medium close-up, slow push in, '
          'indoor candlelight with cold shadow on the wall. '
          'She says in a low voice: "You are not who you say you are."')
SEED = 20261203

shutil.copy2(os.path.join(W.PROJ_ROOT, P, "镜头", "首帧", "首帧_EP001_S01.png"),
             os.path.join(W.INP, "首帧_BENCH.png"))
cands = sorted(glob.glob(os.path.join(W.PROJ_ROOT, P, "资产", "人物", "*.png")))
shutil.copy2(cands[0], os.path.join(W.INP, "人物_BENCH.png"))


def run(recipe, length, tag, refs=None):
    save = f"_bench_{tag}"
    t0 = time.time()
    rec = {"recipe": recipe, "len": length, "tag": tag, "at": time.strftime("%H:%M:%S")}
    try:
        g = W.graph("BENCH", length, PROMPT, recipe, save, refs=refs, seed=SEED)
        probs = W.validate(g)
        if probs:
            rec.update({"status": "invalid", "err": probs[:4]})
        else:
            pid = W.post(g)
            st = W.wait(pid, timeout=2400)
            sec = round(time.time() - t0, 1)
            mp4 = os.path.join(W.OUT, save + ".mp4")
            rec.update({"status": st, "sec": sec, "min": round(sec / 60, 2),
                        "sec_per_frame": round(sec / length, 3),
                        "bytes": os.path.getsize(mp4) if os.path.exists(mp4) else 0})
    except Exception as e:
        rec.update({"status": "exception", "err": str(e)[:200],
                    "sec": round(time.time() - t0, 1)})
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps(rec, ensure_ascii=False), flush=True)


print("bench2 start", time.strftime("%H:%M:%S"), flush=True)
with W.gpu_lock("帧长基准补测"):
    run("preview", 107, "pv107b")
    run("r2v_preview", 124, "rp124", refs=["首帧_BENCH.png", "人物_BENCH.png"])

for f in ("首帧_BENCH.png", "人物_BENCH.png"):
    p = os.path.join(W.INP, f)
    if os.path.exists(p):
        os.remove(p)
for f in glob.glob(os.path.join(W.OUT, "_bench_*.mp4")):
    try:
        os.remove(f)
    except Exception:
        pass
print("bench2 done", time.strftime("%H:%M:%S"), flush=True)
