"""配音流水线 · Breeze-TTS-2 本地角色音色库 + 逐镜对白轨 + H3 音频驱动口型

依赖同目录的 worker.py（复用 h3_prompt/parse_line/shots_of/post/wait/FF 等）。

用法：
  python dub_engine.py vb                  # 给 声音设定.json 里所有角色各出 2 版候选音
  python dub_engine.py vb 苏念念 顾北辰 --n 3
  python dub_engine.py pick 苏念念 2        # 选定候选 2 作为该角色参考音
  python dub_engine.py line E01            # 逐镜生成配音 wav（产出/配音轨/E01）
  python dub_engine.py lip E01 S05         # 首帧 + 配音 wav → 口型对齐片段
  python dub_engine.py ep E01 --size preview   # 台词轨 + 单人口型替换，一条命令跑完
  python dub_engine.py list                # 查看音色库状态
"""
import argparse, hashlib, json, os, re, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import worker as W

PROJ = "project1"
VDIR = os.path.join(HERE, "projects", PROJ, "资产", "声音")
RDIR = os.path.join(HERE, "projects", PROJ, "产出", "配音轨")
LDIR = os.path.join(HERE, "projects", PROJ, "产出", "口型")
SETTINGS = os.path.join(HERE, "声音设定.json")
FC, INP, OUT = W.FC, W.INP, W.OUT


def load_settings():
    return json.load(open(SETTINGS, encoding="utf-8"))


def char_dir(name):
    return os.path.join(VDIR, name)


def _copy_in(src, name):
    """把素材放进 ComfyUI input 目录，返回可在 LoadAudio/LoadImage 里用的文件名。"""
    os.makedirs(INP, exist_ok=True)
    dst = os.path.join(INP, name)
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copyfile(src, dst)
    return name


def _walk_files(obj):
    if isinstance(obj, dict):
        if obj.get("filename"):
            yield obj
        for v in obj.values():
            yield from _walk_files(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_files(v)


def _out_file(node_out):
    """history 里某个节点的输出 → 本机绝对路径；兼容 audio/video/images 各种键名。"""
    for it in _walk_files(node_out):
        return os.path.join(OUT, it.get("subfolder", ""), it["filename"])
    raise RuntimeError("history 里没有产物文件：" + json.dumps(node_out, ensure_ascii=False)[:200])


AUTOGROW_KEYS = ("values", "ref_images", "ref_audios", "ref_videos", "ref_video_audios")


def _validate(graph):
    """worker.validate 不认 COMFY_AUTOGROW_V3 的 values.a / ref_images.ref_image_0 写法，
    这里把这类"动态槽已被展开"的误报滤掉，其余照旧。"""
    probs = W.validate(graph)
    keep = []
    for p in probs:
        hit = next((k for k in AUTOGROW_KEYS if ("缺必填输入 %s" % k) in p), None)
        if hit:
            nid = re.search(r"节点 (\S+)\(", p)
            node = graph.get(nid.group(1)) if nid else None
            if node and any(k.startswith(hit + ".") for k in (node.get("inputs") or {})):
                continue
        keep.append(p)
    return keep


def _queue_ids():
    u = __import__("urllib.request", fromlist=["u"])
    q = json.loads(u.urlopen(f"{FC}/queue", timeout=15).read())
    return {it[1] for it in (q.get("queue_running") or [])} | {it[1] for it in (q.get("queue_pending") or [])}


def _wait_or_dropped(pid, timeout=900):
    """等任务出结果。返回 ('done', outputs) / ('dropped', None) / ('timeout', None)。
    外部客户端（sd_studio）会周期性子清空 pending，本任务被清掉时立刻返回 dropped 以便重投。"""
    u = __import__("urllib.request", fromlist=["u"])
    t0 = time.time()
    gone = 0
    while time.time() - t0 < timeout:
        h = json.loads(u.urlopen(f"{FC}/history/{pid}", timeout=20).read())
        if pid in h:
            item = h[pid]
            st = (item.get("status") or {}).get("status_str")
            if st == "error":
                raise RuntimeError("任务报错：" + json.dumps(item.get("status"), ensure_ascii=False)[:300])
            return "done", item.get("outputs") or {}
        if pid in _queue_ids():
            gone = 0
        else:
            gone += 1
            if gone >= 3:            # 连续 3 次(约 9s)既不在队列也不在历史 → 被清了
                return "dropped", None
        time.sleep(3)
    return "timeout", None


def free_vram():
    """提交重活前让 ComfyUI 卸掉已驻留模型（TTS/分离），16G 卡上 H3 与 Breeze 同时驻留会 OOM。"""
    u = __import__("urllib.request", fromlist=["u"])
    req = u.Request(f"{FC}/free", data=json.dumps({"unload_models": True, "free_memory": True}).encode(),
                    headers={"Content-Type": "application/json"})
    try:
        u.urlopen(req, timeout=20).read()
        print("  已请求卸载驻留模型", flush=True)
        time.sleep(8)
    except Exception as e:
        print("  卸载请求失败（忽略）:", e, flush=True)


def run_graph(graph, timeout=900, tag="", tries=5):
    probs = _validate(graph)
    if probs:
        raise RuntimeError("图校验失败：" + "；".join(probs[:3]))
    for k in range(1, tries + 1):
        pid = W.post(graph)
        print(f"  提交 {tag} {pid[:8]} ..." + ("" if k == 1 else f"（第 {k} 次）"), flush=True)
        st, outs = _wait_or_dropped(pid, timeout=timeout)
        if st == "done":
            return outs
        if st == "dropped":
            print(f"  {tag} 被外部客户端清了队列，重投", flush=True)
            time.sleep(5)
            continue
        raise RuntimeError(f"{tag} 等待超时 {timeout}s")
    raise RuntimeError(f"{tag} 连续 {tries} 次被清队列，放弃")


def seed_of(*parts):
    s = "|".join(str(x) for x in parts)
    return int(hashlib.md5(s.encode("utf-8")).hexdigest()[:8], 16) % 2147483647


# ---------- 1) 音色库：候选音 ----------
def graph_voice_design(text, instruction, seed, prefix):
    return {
        "1": {"class_type": "BreezeTTS2LoadModel", "inputs": {
            "model": "int8 hybrid (recommended)", "dtype": "auto", "device": "cuda",
            "attention": "auto", "decode_mode": "eager", "download_if_missing": False}},
        "2": {"class_type": "BreezeTTS2VoiceDesign", "inputs": {
            "breeze_model": ["1", 0], "text": text, "instruction": instruction,
            "cfg_scale": 4.0, "max_new_tokens": 1500, "temperature": 0.9, "top_k": 50,
            "top_p": 1.0, "repetition_penalty": 1.1, "depth_temperature": 0.9,
            "depth_top_k": 50, "depth_top_p": 1.0, "seed": seed}},
        "3": {"class_type": "SaveAudioMP3", "inputs": {
            "audio": ["2", 0], "filename_prefix": prefix, "quality": "V0"}},
    }


def cmd_vb(args):
    st = load_settings()
    names = args.names or list(st["characters"])
    n = args.n or 2
    for name in names:
        c = st["characters"].get(name)
        if not c:
            print(f"[跳过] 声音设定.json 里没有 {name}")
            continue
        d = os.path.join(char_dir(name), "候选")
        os.makedirs(d, exist_ok=True)
        for i in range(1, n + 1):
            dst = os.path.join(d, "v%d.mp3" % i)
            if os.path.exists(dst) and not args.force:
                print(f"[已有] {name} v{i}")
                continue
            seed = c.get("seed", 20261202) + i * 17
            g = graph_voice_design(c["audition"], c["instruction_cn"], seed,
                                   "配音/音色库/%s/v%d" % (c["id"], i))
            print(f"[设计] {name} v{i} seed={seed}", flush=True)
            outs = run_graph(g, timeout=600, tag=name)
            src = _out_file(outs["3"]["audio"])
            shutil.copyfile(src, dst)
            print("   ->", dst)
        meta = {"id": c["id"], "instruction_cn": c["instruction_cn"], "audition": c["audition"],
                "seed": c.get("seed"), "accent": c.get("accent", ""), "candidates": n}
        json.dump(meta, open(os.path.join(char_dir(name), "音色.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)


# ---------- 2) 定版：候选 → 参考音 ----------
def cmd_pick(args):
    st = load_settings()
    name, idx = args.name, args.index
    src = os.path.join(char_dir(name), "候选", "v%d.mp3" % idx)
    if not os.path.exists(src):
        raise SystemExit(f"没有 {src}")
    d = char_dir(name)
    ref = os.path.join(d, "参考.wav")
    W._run([W.FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src,
            "-ar", "32000", "-ac", "1", ref], check=True)
    text = st["characters"][name]["audition"]
    open(os.path.join(d, "参考.txt"), "w", encoding="utf-8").write(text)
    meta = json.load(open(os.path.join(d, "音色.json"), encoding="utf-8"))
    meta["picked"] = idx
    meta["reference"] = "参考.wav"
    meta["reference_text"] = text
    json.dump(meta, open(os.path.join(d, "音色.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{name} 已定版：候选 v{idx} -> 参考.wav")


def ref_of(name, st):
    """取角色参考音；没定版就退回候选 v1；再没有返回 None。"""
    d = char_dir(name)
    ref = os.path.join(d, "参考.wav")
    if os.path.exists(ref) and os.path.exists(os.path.join(d, "参考.txt")):
        return ref, open(os.path.join(d, "参考.txt"), encoding="utf-8").read().strip()
    c1 = os.path.join(d, "候选", "v1.mp3")
    if os.path.exists(c1):
        return c1, st["characters"].get(name, {}).get("audition", "")
    return None, ""


# ---------- 3) 逐镜台词 ----------
def graph_line(text, ref_name, ref_text, seed, prefix):
    return {
        "1": {"class_type": "BreezeTTS2LoadModel", "inputs": {
            "model": "int8 hybrid (recommended)", "dtype": "auto", "device": "cuda",
            "attention": "auto", "decode_mode": "eager", "download_if_missing": False}},
        "2": {"class_type": "LoadAudio", "inputs": {"audio": ref_name}},
        "3": {"class_type": "BreezeTTS2VoiceClone", "inputs": {
            "breeze_model": ["1", 0], "text": text, "reference_audio": ["2", 0],
            "reference_text": ref_text, "cfg_scale": 1.0, "max_new_tokens": 1500,
            "temperature": 0.85, "top_k": 50, "top_p": 1.0, "repetition_penalty": 1.1,
            "depth_temperature": 0.85, "depth_top_k": 50, "depth_top_p": 1.0, "seed": seed}},
        "4": {"class_type": "SaveAudioMP3", "inputs": {
            "audio": ["3", 0], "filename_prefix": prefix, "quality": "V0"}},
    }


def seg_dur(path):
    return W.dur_of(path)


def build_track(segs, target, out_wav):
    """segs=[(wav, dur, text)]，按时间线拼成 target 秒的对白轨；放不下就轻压缩，不拖慢。"""
    tmp = out_wav + ".mix.wav"
    gap, tail, delay = 0.16, 0.16, 0.12
    avail = max(target - delay - tail, 0.6)
    natural = sum(d for _, d, _ in segs) + gap * (len(segs) - 1)
    if natural <= avail:
        k = 1.0
        if len(segs) > 1:
            gap = min(0.9, gap + (avail - natural) * 0.8 / (len(segs) - 1))
    else:
        gap = 0.10
        need = sum(d for _, d, _ in segs) + gap * (len(segs) - 1)
        k = min(1.30, need / max(avail, 0.6))
    filters, labels, t = [], [], delay
    for i, (w, d, _) in enumerate(segs):
        chain = ([f"atempo={k:.3f}"] if abs(k - 1.0) > 0.03 else [])
        chain.append(f"adelay={int(t * 1000)}|{int(t * 1000)}")
        filters.append(f"[{i}:a]" + ",".join(chain) + f"[s{i}]")
        labels.append(f"[s{i}]")
        t += d / k + gap
    filters.append(f"anullsrc=r=32000:cl=stereo,atrim=0:{target:.3f}[base]")
    filters.append("".join(labels) + f"[base]amix=inputs={len(labels) + 1}:normalize=0:dropout_transition=0,"
                   f"atrim=0:{target:.3f},asetpts=PTS-STARTPTS[a]")
    W._run([W.FF, "-y", "-hide_banner", "-loglevel", "error"] +
           sum([["-i", w] for w, _, _ in segs], []) +
           ["-filter_complex", ";".join(filters), "-map", "[a]",
            "-ar", "32000", "-ac", "2", tmp], check=True)
    W.loud_file(tmp, out_wav)
    os.path.exists(tmp) and os.remove(tmp)


def norm_shot(name, ep):
    """允许命令行写 S05 或 E01_S05。"""
    return name if name.startswith(ep + "_") else "%s_%s" % (ep, name)


def cmd_line(args):
    st = load_settings()
    ep = args.ep
    shots = W.shots_of(PROJ, ep)
    if not shots:
        raise SystemExit("没有镜头表 " + ep)
    outdir = os.path.join(RDIR, ep)
    os.makedirs(outdir, exist_ok=True)
    only = {norm_shot(x, ep) for x in (args.shots or [])}
    for s in shots:
        if only and s["name"] not in only:
            continue
        if not (s.get("line") or "").strip():
            continue
        dst = os.path.join(outdir, s["name"] + ".wav")
        if os.path.exists(dst) and not args.force:
            print(f"[已有] {s['name']}")
            continue
        segs = W.parse_line(s["line"])
        target = max(s.get("len", 124) / 24.0, 1.0)
        tmpd = os.path.join(outdir, "_tmp")
        os.makedirs(tmpd, exist_ok=True)
        items = []
        print(f"[台词] {s['name']} {len(segs)} 句 / 目标 {target:.2f}s", flush=True)
        for i, (who, txt) in enumerate(segs):
            ref, ref_text = ref_of(who, st)
            if not ref:
                ref, ref_text = ref_of("_default", st)
            if not ref:
                print(f"  [跳过] {who} 没有参考音（先跑 vb + pick）")
                items = []
                break
            ref_name = _copy_in(ref, "vb_%s_ref%s" % (hashlib.md5(who.encode()).hexdigest()[:6],
                                                     os.path.splitext(ref)[1]))
            w = os.path.join(tmpd, "%s_%02d.mp3" % (s["name"], i))
            if not os.path.exists(w) or args.force:
                g = graph_line(txt, ref_name, ref_text,
                               seed_of(who, txt, s["name"]), "配音/行/%s/%s_%02d" % (ep, s["name"], i))
                outs = run_graph(g, timeout=600, tag=f"{s['name']}#{i}")
                shutil.copyfile(_out_file(outs["4"]["audio"]), w)
            items.append((w, seg_dur(w), txt, who))
        if not items:
            continue
        build_track([(w, d, t) for w, d, t, _ in items], target, dst)
        meta = {"shot": s["name"], "target": round(target, 3), "wav": os.path.basename(dst),
                "segments": [{"who": who, "text": txt, "sec": round(d, 2)} for _, d, txt, who in items],
                "built": time.strftime("%Y-%m-%d %H:%M:%S")}
        json.dump(meta, open(os.path.join(outdir, s["name"] + ".json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print("   ->", dst)


# ---------- 4) 口型替换 ----------
LIP_TEMPLATE_HEAD = """subject_definitions:
<Subject 1> is the person shown in <Picture 1>. Use <Picture 1> as the identity reference. Preserve the same facial identity, facial proportions, apparent age, hairstyle, skin tone, and visible clothing throughout the shot.
<Audio 1> is the exact source vocal performance and the sole timing reference for the person's mouth movement. Use this audio as supplied.

retention_analysis:
<Subject 1> (appears throughout [Shot 1]): fully_preserved - retain the identity and appearance from <Picture 1>; only natural performance-related facial movement is added.
<Audio 1>: fully_preserved - retain the source vocal timing and content. Do not invent replacement dialogue, vocals, lyrics, or music.

detailed_description:
"""

LIP_TEMPLATE_TAIL = """
overall_soundscape:
Use only the exact source track <Audio 1>. No added ambience, no extra sound effects, no secondary voices, no background music.

non_diegetic_music:
None. The original source track <Audio 1> is the only soundtrack."""


def lipsync_prompt(s, speaker=""):
    """拿这镜原有的英文描述，摘掉所有台词/念白指令，换成"口型跟随 <Audio 1>"。"""
    p = W.h3_prompt(s, PROJ)
    body = p.split("integrated_multimodal_description:", 1)[-1].split("overall_soundscape:", 1)[0]
    body = re.sub(r"<d>.*?</d>", "", body, flags=re.S)
    parts = re.split(r"(?<=[.!?])\s+", body)
    drop = ("speaks", "says", "says in", "same speaker", "Every line is delivered", "Each line is spoken",
            "Only the words inside", "The dialogue is AUDIO ONLY", "The mouth of every on-screen speaker",
            "spoken words finish", "off-screen voiceover")
    kept = [x.strip() for x in parts if x.strip() and not any(k in x for k in drop)]
    desc = " ".join(kept)
    who = speaker or "the principal on-screen character"
    desc += (" Exactly one on-screen speaker: %s. Only that person's mouth moves, and it follows exactly the vocal"
             " performance in <Audio 1>: lip shapes, mouth opening, jaw movement, breaths, sustained vowels,"
             " syllables and pauses. Every other person visible in <Picture 1> stays visible in the same place,"
             " at the same size, keeps their mouth closed, never speaks, never lip-syncs the track." % who)
    desc += (" This is a mouth-only edit of <Picture 1>, not a new shot. Reproduce <Picture 1> frame for frame:"
             " same number of people, same faces, same clothing, same framing, same crop, same lens, same subject"
             " size, same background and same props. Keep every head fully inside the frame exactly as in"
             " <Picture 1>; if <Picture 1> shows more than one person, all of them must still be in the shot."
             " No push-in, no zoom, no reframing, no crop, no camera move, no cut, no new or re-composed subject,"
             " no close-up, no removal of any person.")
    desc += (" Do not invent any words, do not add any speech, do not add any music."
             " Keep the original room tone and diegetic ambience; the mouth follows <Audio 1>, the scene keeps"
             " its own background sound.")
    return LIP_TEMPLATE_HEAD + desc + LIP_TEMPLATE_TAIL


def graph_lipsync(first_frame, audio_name, prompt, seed, size, prefix):
    mp = 0.40 if size == "preview" else 1.05
    return {
        "115": {"class_type": "ResolutionSelector", "inputs": {
            "aspect_ratio": "9:16 (Portrait Widescreen)", "megapixels": mp, "multiple": 32}},
        "119": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_video_vae_fp16.safetensors"}},
        "120": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"}},
        "123": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "127": {"class_type": "UNETLoader", "inputs": {
            "unet_name": "minimax_h3_fl2va_pruned_int8_convrot.safetensors", "weight_dtype": "default"}},
        "128": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "type": "minimax", "device": "default"}},
        "129": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "231": {"class_type": "LoadImage", "inputs": {"image": first_frame}},
        "247": {"class_type": "LoadAudio", "inputs": {"audio": audio_name}},
        "250": {"class_type": "CR Prompt Text", "inputs": {"prompt": prompt}},
        "135": {"class_type": "Load LakonLab Adapter", "inputs": {
            "model": ["127", 0], "adapter_name": "pi_h3_4step_dwd_adapter_int8_convrot.safetensors",
            "adapter_strength": 1.0}},
        "303": {"class_type": "SoundFlow_GetLength", "inputs": {"audio": ["247", 0]}},
        "136": {"class_type": "MiniMaxH3SigmaShift", "inputs": {
            "model": ["135", 0], "shift_video": 12, "shift_audio": 3}},
        "132": {"class_type": "ComfyMathExpression", "inputs": {
            "values.a": ["303", 0],
            "expression": "max(5, round(a * 24)) + (5 - (max(5, round(a * 24)) % 17)) % 17"}},
        "304": {"class_type": "BlockSparseAttention", "inputs": {
            "model": ["136", 0], "selection": "sol-attn", "selection.tau": 1.0,
            "start_percent": 0.0, "end_percent": 1.0, "dense_blocks": "0, 1", "min_tokens": 12288,
            "extra_tokens": 0, "sink_conditioning": "exact_kv_and_rows", "verbose": False}},
        "230": {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": {
            "clip": ["128", 0], "vae": ["119", 0], "audio_vae": ["120", 0],
            "ref_images.ref_image_0": ["231", 0],
            "ref_audios.ref_audio_0": ["247", 0],
            "prompt": ["250", 0], "width": ["115", 0], "height": ["115", 1],
            "length": ["132", 1], "ref_image_size": "match"}},
        "124": {"class_type": "pi-Flow Scheduler", "inputs": {
            "model": ["304", 0], "steps": 2, "min_raw_t": 0.0, "max_raw_t": 0.93,
            "final_step_size_scale": 0.6}},
        "126": {"class_type": "BasicGuider", "inputs": {"model": ["304", 0], "conditioning": ["230", 0]}},
        "302": {"class_type": "VRGDG_MiniMaxH3AudioDrive", "inputs": {
            "av_latent": ["230", 1], "source_audio": ["247", 0], "audio_vae": ["120", 0]}},
        "125": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["129", 0], "guider": ["126", 0], "sampler": ["123", 0],
            "sigmas": ["124", 0], "latent_image": ["302", 0]}},
        "122": {"class_type": "DWD Decode", "inputs": {"samples": ["125", 0]}},
        "130": {"class_type": "CreateVideo", "inputs": {
            "images": ["122", 0], "audio": ["302", 1], "fps": 24.0, "bit_depth": 8}},
        "92": {"class_type": "SaveVideo", "inputs": {
            "video": ["130", 0], "filename_prefix": prefix, "format": "mp4", "codec": "auto"}},
    }


def speaker_of(s):
    """从台词里取第一个发言人，翻成英文外观描述（en_hint），给口型提示词锁"谁在说"。"""
    segs = W.parse_line(s.get("line") or "")
    if not segs:
        return ""
    who = segs[0][0]
    try:
        c = load_settings()["characters"].get(who) or {}
    except Exception:
        c = {}
    return c.get("en_hint") or ""


def cmd_lip(args):
    ep = args.ep
    shots = {s["name"]: s for s in W.shots_of(PROJ, ep)}
    names = [norm_shot(x, ep) for x in args.shots]
    if not names:
        raise SystemExit("指定镜头，例如 lip E01 S05")
    outdir = os.path.join(LDIR, ep)
    os.makedirs(outdir, exist_ok=True)
    free_vram()
    for nm in names:
        s = shots.get(nm)
        if not s:
            print(f"[跳过] 无此镜 {nm}")
            continue
        wav = os.path.join(RDIR, ep, nm + ".wav")
        if not os.path.exists(wav):
            print(f"[跳过] {nm} 没有配音轨，先跑 line")
            continue
        frame = os.path.join(HERE, "projects", PROJ, "镜头", "首帧", "首帧_%s.png" % nm)
        if not os.path.exists(frame):
            print(f"[跳过] {nm} 没有首帧图")
            continue
        dst = os.path.join(outdir, nm + ".mp4")
        if os.path.exists(dst) and not args.force:
            print(f"[已有] {nm}")
            continue
        frame_name = _copy_in(frame, "ls_%s_%s%s" % (ep, nm, os.path.splitext(frame)[1]))
        audio_name = _copy_in(wav, "ls_%s_%s.wav" % (ep, nm))
        spk = speaker_of(s)
        g = graph_lipsync(frame_name, audio_name, lipsync_prompt(s, spk),
                          seed_of(nm, "lipsync"), args.size, "口型/%s/%s" % (ep, nm))
        print(f"[口型] {nm} {args.size}", flush=True)
        outs = run_graph(g, timeout=1800, tag=nm)
        src = _out_file(outs["92"])
        shutil.copyfile(src, dst)
        print("   ->", dst)


def graph_sep(audio_name, prefix):
    """Inworld voice-isolator：输出 0 = 人声，1 = 背景（音效/环境）。本地权重已缓存在 HF hub。"""
    return {
        "1": {"class_type": "LoadAudio", "inputs": {"audio": audio_name}},
        "2": {"class_type": "InworldVoiceIsolate", "inputs": {
            "audio": ["1", 0], "model": "voice-isolator-v1", "device": "cuda",
            "precision": "bf16", "lookahead_frames": 0, "offline_passes": 1}},
        "3": {"class_type": "SaveAudioMP3", "inputs": {
            "audio": ["2", 0], "filename_prefix": prefix + "_voice", "quality": "V0"}},
        "4": {"class_type": "SaveAudioMP3", "inputs": {
            "audio": ["2", 1], "filename_prefix": prefix + "_bed", "quality": "V0"}},
    }


def cmd_sep(args):
    """把成片/预览的音轨拆成 人声 + 背景（音效/环境），落 产出/音轨分离/<EP>/。"""
    ep = args.ep
    shots = {s["name"]: s for s in W.shots_of(PROJ, ep)}
    names = [norm_shot(x, ep) for x in args.shots] or list(shots)
    outdir = os.path.join(HERE, "projects", PROJ, "产出", "音轨分离", ep)
    os.makedirs(outdir, exist_ok=True)
    for nm in names:
        src = None
        for tier in ("精修", "正式", "预览"):
            f = os.path.join(HERE, "projects", PROJ, "产出", tier, ep, nm + ".mp4")
            if os.path.exists(f):
                src = f
                break
        if not src:
            print(f"[跳过] {nm} 没有片")
            continue
        vw = os.path.join(outdir, nm + "_src.wav")
        if not os.path.exists(vw) or args.force:
            W._run([W.FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src,
                    "-vn", "-ar", "48000", "-ac", "1", vw], check=True)
        voice = os.path.join(outdir, nm + "_voice.wav")
        bed = os.path.join(outdir, nm + "_bed.wav")
        if os.path.exists(voice) and os.path.exists(bed) and not args.force:
            print(f"[已有] {nm}")
            continue
        an = _copy_in(vw, "sep_%s_%s.wav" % (ep, nm))
        g = graph_sep(an, "配音/分离/%s/%s" % (ep, nm))
        print(f"[分离] {nm}", flush=True)
        outs = run_graph(g, timeout=900, tag=nm)
        for node, dst in (("3", voice), ("4", bed)):
            tmp = _out_file(outs[node])
            W._run([W.FF, "-y", "-hide_banner", "-loglevel", "error", "-i", tmp,
                    "-ar", "32000", "-ac", "2", dst], check=True)
        print("   ->", voice, "/", bed)


def cmd_mix(args):
    """配音轨 + 原片背景轨（音效）混回去：人声换成克隆配音，背景保留，不加任何音乐。"""
    ep = args.ep
    shots = W.shots_of(PROJ, ep)
    sepdir = os.path.join(HERE, "projects", PROJ, "产出", "音轨分离", ep)
    outdir = os.path.join(HERE, "projects", PROJ, "产出", "配音", ep)
    os.makedirs(outdir, exist_ok=True)
    pick = {norm_shot(x, ep) for x in (args.shots or [])}
    for s in shots:
        nm = s["name"]
        if pick and nm not in pick:
            continue
        tts = os.path.join(RDIR, ep, nm + ".wav")
        bed = os.path.join(sepdir, nm + "_bed.wav")
        if not os.path.exists(tts):
            continue
        video = None if args.no_lip else os.path.join(LDIR, ep, nm + ".mp4")
        if not video or not os.path.exists(video):
            video = None
            for tier in ("精修", "正式", "预览"):
                f = os.path.join(HERE, "projects", PROJ, "产出", tier, ep, nm + ".mp4")
                if os.path.exists(f):
                    video = f
                    break
        if not video:
            print(f"[跳过] {nm} 没有视频")
            continue
        dst = os.path.join(outdir, nm + ("_Breeze.mp4" if args.no_lip else ".mp4"))
        if os.path.exists(dst) and not args.force:
            print(f"[已有] {nm}")
            continue
        dur = W.dur_of(video)
        shift = 0.0
        if args.no_lip:
            # 只换音轨时，把配音对到原片开口那一刻，避免"还没张嘴就出声"
            srcw = os.path.join(sepdir, nm + "_src.wav")
            if os.path.exists(srcw):
                try:
                    _, o1, _ = W.speech_span(srcw)
                    _, o2, _ = W.speech_span(tts)
                    shift = max(0.0, o1 - o2)
                except Exception as e:
                    print("  对齐失败（忽略）:", e)
        ms = int(round(shift * 1000))
        inputs = ["-i", video, "-i", tts]
        filters = []
        pre = "[1:a]aresample=32000" + ((",adelay=%d|%d" % (ms, ms)) if ms else "")
        if os.path.exists(bed):
            inputs += ["-i", bed]
            filters = [pre + "[v];[2:a]aresample=32000,volume=0.9[b];"
                       "[v][b]amix=inputs=2:normalize=0:dropout_transition=0[a]"]
        else:
            filters = [pre + "[a]"]
        W._run([W.FF, "-y", "-hide_banner", "-loglevel", "error"] + inputs +
               ["-filter_complex", ";".join(filters), "-map", "0:v", "-map", "[a]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "32000",
                "-t", "%.3f" % dur, dst], check=True)
        print("   ->", dst)


def cmd_ep(args):
    class A:
        pass
    a = A()
    a.ep = args.ep
    a.shots = []
    a.force = args.force
    cmd_line(a)
    st = load_settings()
    shots = W.shots_of(PROJ, args.ep)
    picks = []
    for s in shots:
        if not (s.get("line") or "").strip():
            continue
        segs = W.parse_line(s["line"])
        if len({who for who, _ in segs}) == 1 and os.path.exists(os.path.join(RDIR, args.ep, s["name"] + ".wav")):
            picks.append(s["name"])
    if not picks:
        print("没有可替换口型的单人台词镜")
        return
    class B:
        pass
    b = B()
    b.ep = args.ep
    b.shots = picks
    b.size = args.size
    b.force = args.force
    cmd_lip(b)


def episodes():
    d = os.path.join(HERE, "projects", PROJ, "镜头")
    return sorted(m.group(1) for m in (re.match(r"首帧表_(E\d+)\.json$", f) for f in os.listdir(d)) if m)


def cmd_all(args):
    """全剧配音流水：某镜预览片落盘且不再变动后，按 line → sep → mix --no-lip 补齐配音版。
    边走边等：渲染还在跑时不断扫，渲染出多少配多少。无台词镜保留 H3 原生音轨。"""
    class NS:
        pass

    eps = args.eps or episodes()
    while True:
        okc = wait = fail = 0
        for ep in eps:
            for s in W.shots_of(PROJ, ep):
                nm = s["name"]
                if not (s.get("line") or "").strip():
                    continue
                pv = os.path.join(HERE, "projects", PROJ, "产出", "预览", ep, nm + ".mp4")
                if not os.path.exists(pv) or time.time() - os.path.getmtime(pv) < 45:
                    wait += 1
                    continue
                out = os.path.join(HERE, "projects", PROJ, "产出", "配音", ep, nm + "_Breeze.mp4")
                if os.path.exists(out) and not args.force:
                    okc += 1
                    continue
                try:
                    if not os.path.exists(os.path.join(RDIR, ep, nm + ".wav")):
                        a = NS(); a.ep = ep; a.shots = [nm]; a.force = False
                        cmd_line(a)
                    sepd = os.path.join(HERE, "projects", PROJ, "产出", "音轨分离", ep)
                    if not (os.path.exists(os.path.join(sepd, nm + "_bed.wav"))):
                        a = NS(); a.ep = ep; a.shots = [nm]; a.force = False
                        cmd_sep(a)
                    a = NS(); a.ep = ep; a.shots = [nm]; a.force = False; a.no_lip = True
                    cmd_mix(a)
                    okc += 1
                except Exception as e:
                    fail += 1
                    print(f"[失败] {ep} {nm}: {e}", flush=True)
        print(f"[总览] 已出 {okc} / 待渲染 {wait} / 本轮失败 {fail}  {time.strftime('%H:%M:%S')}", flush=True)
        if args.once:
            break
        time.sleep(args.sleep)


def cmd_list(args):
    st = load_settings()
    for name in st["characters"]:
        d = char_dir(name)
        cand = len([x for x in os.listdir(os.path.join(d, "候选")) if x.endswith(".mp3")]) \
            if os.path.isdir(os.path.join(d, "候选")) else 0
        ref = "✔" if os.path.exists(os.path.join(d, "参考.wav")) else "—"
        print(f"{name:<6} {st['characters'][name]['id']:<3} 候选 {cand:>2}  参考 {ref}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("vb")
    p.add_argument("names", nargs="*")
    p.add_argument("--n", type=int, default=2)
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_vb)

    p = sub.add_parser("pick")
    p.add_argument("name")
    p.add_argument("index", type=int)
    p.set_defaults(fn=cmd_pick)

    p = sub.add_parser("line")
    p.add_argument("ep")
    p.add_argument("shots", nargs="*")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_line)

    p = sub.add_parser("lip")
    p.add_argument("ep")
    p.add_argument("shots", nargs="*")
    p.add_argument("--size", choices=["preview", "final"], default="preview")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_lip)

    p = sub.add_parser("ep")
    p.add_argument("ep")
    p.add_argument("--size", choices=["preview", "final"], default="preview")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_ep)

    p = sub.add_parser("sep")
    p.add_argument("ep")
    p.add_argument("shots", nargs="*")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_sep)

    p = sub.add_parser("mix")
    p.add_argument("ep")
    p.add_argument("shots", nargs="*")
    p.add_argument("--force", action="store_true")
    p.add_argument("--no-lip", action="store_true",
                   help="只换音轨、不动画面（Breeze 直接配音到原片），产物写 <镜>_Breeze.mp4")
    p.set_defaults(fn=cmd_mix)

    p = sub.add_parser("all")
    p.add_argument("eps", nargs="*", help="只跑某些集，如 E01 E02；留空=全剧")
    p.add_argument("--force", action="store_true")
    p.add_argument("--once", action="store_true", help="只扫一轮就退出")
    p.add_argument("--sleep", type=int, default=45)
    p.set_defaults(fn=cmd_all)

    p = sub.add_parser("list")
    p.set_defaults(fn=cmd_list)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()

