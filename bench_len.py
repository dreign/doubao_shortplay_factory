"""帧长基准：同一首帧、同一提示词、同一 seed，只变 length，测真实墙钟耗时。

用途：给 90 秒版方案定镜长耗时，回填《分镜视频方案_编号与选型_90秒版》第八节。
不写项目状态、不进产出目录、不计成本，只落 状态/帧长基准_<日期>.jsonl。
"""
import glob, json, os, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import worker as W

P = "project2"
DAY = "20261203"
LOG = os.path.join(HERE, "状态", f"帧长基准_{DAY}.jsonl")
os.makedirs(os.path.dirname(LOG), exist_ok=True)

PROMPT = ('The woman in a dark blue narrow-sleeved robe steps back half a pace, '
          'eyes fixed on the man before her. Medium close-up, slow push in, '
          'indoor candlelight with cold shadow on the wall. '
          'She says in a low voice: "You are not who you say you are."')
SEED = 20261203

# 首帧：项目里现成的一张
src = os.path.join(W.PROJ_ROOT, P, "镜头", "首帧", "首帧_EP001_S01.png")
shutil.copy2(src, os.path.join(W.INP, "首帧_BENCH.png"))

# 人物参考图（multi / ref2va 档用）
person = ""
cands = sorted(glob.glob(os.path.join(W.PROJ_ROOT, P, "资产", "人物", "*.png")))
if cands:
    person = os.path.basename(cands[0])
    shutil.copy2(cands[0], os.path.join(W.INP, "人物_BENCH.png"))
    person = "人物_BENCH.png"


def write(rec):
    rec["at"] = time.strftime("%H:%M:%S")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps(rec, ensure_ascii=False), flush=True)


def run(recipe, length, tag, refs=None, note=""):
    save = f"_bench_{tag}"
    t0 = time.time()
    try:
        g = W.graph("BENCH", length, PROMPT, recipe, save, refs=refs, seed=SEED)
        probs = W.validate(g)
        if probs:
            write({"recipe": recipe, "len": length, "tag": tag, "note": note,
                   "status": "invalid", "err": probs[:4], "sec": round(time.time() - t0, 1)})
            return
        pid = W.post(g)
        st = W.wait(pid, timeout=2400)
    except Exception as e:
        write({"recipe": recipe, "len": length, "tag": tag, "note": note,
               "status": "exception", "err": str(e)[:200], "sec": round(time.time() - t0, 1)})
        return
    sec = round(time.time() - t0, 1)
    mp4 = os.path.join(W.OUT, save + ".mp4")
    rec = {"recipe": recipe, "len": length, "tag": tag, "note": note,
           "status": st, "sec": sec, "min": round(sec / 60, 2),
           "sec_per_frame": round(sec / length, 3)}
    rec["file_ok"] = os.path.exists(mp4)
    rec["bytes"] = os.path.getsize(mp4) if rec["file_ok"] else 0
    write(rec)


print("bench start", time.strftime("%H:%M:%S"), "person=", person, flush=True)

with W.gpu_lock("帧长基准 " + DAY):
    # 预热：吸收 UNet/CLIP/VAE 首次加载，不入统计
    run("preview", 124, "warmup", note="预热，不计入")
    for L in (107, 124, 141, 158, 175, 192):
        run("preview", L, f"pv{L}")
    # 回到 124 复测一次，确认热态稳定
    run("preview", 124, "pv124b", note="124 复测")
    # 双人档（multi = Ref2VA 608×1088 4 步），对比 192 帧的 262 s
    if person:
        run("multi", 124, "mv124", refs=["首帧_BENCH.png", person])
    else:
        print("no person ref, skip multi", flush=True)

# 清理输入
for f in ("首帧_BENCH.png", "人物_BENCH.png"):
    p = os.path.join(W.INP, f)
    if os.path.exists(p):
        os.remove(p)
# 清理产物
for f in glob.glob(os.path.join(W.OUT, "_bench_*.mp4")):
    try:
        os.remove(f)
    except Exception:
        pass

print("bench done", time.strftime("%H:%M:%S"), flush=True)
