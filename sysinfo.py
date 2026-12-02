"""系统信息采集：把「这部剧是怎么生成出来的」固化成一页可查的方案快照。

设计约定
- 一切能自动取的一律自动取：硬件走 winreg/ctypes，ComfyUI 走 /system_stats，
  首帧参数直接 import frame_engine 读模块常量，口型参数从 dub_engine 源码正则取，
  视频档位读 方案注册表.json，配音读 声音设定.json + recipes.json。
- 版本号唯一出口是 方案注册表.json 的 meta.version；本模块只读不改。
  方案有变动时：改方案 → 递增 meta.version（同日多次改动写成 YYYY.MM.DD.N）→ 这页自动跟着变。
- 模型清单 = 各方案声明引用的模型名，再去模型库定位文件（只报「在哪、多大、哪天」，
  不认识 safetensors 内部版本，因为文件本身没有语义版本）。
"""
import glob
import json
import os
import platform
import re
import shutil
import subprocess
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
COMFY = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")

_MODEL_IDX = {"at": 0.0, "map": {}}


# ---------------------------------------------------------------- 基础工具
def _gb(n):
    return round(float(n) / (1024 ** 3), 2)


def _read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


PAT = re.compile(r"[A-Za-z0-9_\.\-]+\.safetensors")


def _safetensors_in(text):
    return sorted(set(PAT.findall(text or "")))


# ---------------------------------------------------------------- 硬件
def _cpu_name():
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                           r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
        v, _ = winreg.QueryValueEx(k, "ProcessorNameString")
        return re.sub(r"\s+", " ", v).strip()
    except Exception:
        return platform.processor() or "未知"


def _mem_bytes():
    """物理内存总量/可用量（bytes），Windows 走 GlobalMemoryStatusEx。"""
    try:
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        m = MS()
        m.dwLength = ctypes.sizeof(MS)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return m.ullTotalPhys, m.ullAvailPhys
    except Exception:
        pass
    return 0, 0


def _gpu_driver():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=5)
        return (out.stdout or "").strip().splitlines()[0].strip()
    except Exception:
        return ""


def _host():
    total, avail = _mem_bytes()
    disks = []
    seen = set()
    for d in ("C:\\", os.path.splitdrive(HERE)[0] + "\\"):
        if d in seen or not os.path.exists(d):
            continue
        seen.add(d)
        try:
            u = shutil.disk_usage(d)
            disks.append({"drive": d[:2], "total_gb": _gb(u.total),
                          "used_gb": _gb(u.used), "free_gb": _gb(u.free)})
        except Exception:
            pass
    return {
        "os": "%s %s" % (platform.system(), platform.release()),
        "cpu": _cpu_name(),
        "cores": os.cpu_count(),
        "ram_total_gb": _gb(total) if total else 0,
        "ram_free_gb": _gb(avail) if avail else 0,
        "disks": disks,
        "python": platform.python_version(),
    }


# ---------------------------------------------------------------- ComfyUI
def _comfy():
    out = {"online": False, "addr": COMFY}
    try:
        with urllib.request.urlopen(COMFY + "/system_stats", timeout=6) as r:
            st = json.load(r)
    except Exception as e:
        out["error"] = str(e)[:120]
        return out
    s = st.get("system") or {}
    dev = (st.get("devices") or [{}])[0] or {}
    argv = s.get("argv") or []

    def _arg(flag):
        try:
            return argv[argv.index(flag) + 1]
        except Exception:
            return ""

    out.update({
        "online": True,
        "version": s.get("comfyui_version"),
        "frontend": s.get("required_frontend_version"),
        "templates": s.get("installed_templates_version"),
        "python": (s.get("python_version") or "").split(" (")[0],
        "torch": s.get("pytorch_version"),
        "deploy": s.get("deploy_environment"),
        "input_dir": _arg("--input-directory"),
        "output_dir": _arg("--output-directory"),
        "gpu": re.sub(r"^\s*cuda:\d+\s*", "",
                      re.sub(r"\s*:\s*cudaMallocAsync\s*$", "", dev.get("name") or "")),
        "gpu_name": dev.get("name") or "",
        "vram_total_gb": _gb(dev.get("vram_total") or 0),
        "vram_free_gb": _gb(dev.get("vram_free") or 0),
        "ram_free_gb": _gb(s.get("ram_free") or 0),
        "driver": _gpu_driver(),
        "packages": [{"name": p.get("name"), "ver": p.get("installed")}
                     for p in (s.get("comfy_package_versions") or [])],
    })
    try:
        with urllib.request.urlopen(COMFY + "/queue", timeout=6) as r:
            q = json.load(r)
        out["queue_running"] = len(q.get("queue_running") or [])
        out["queue_pending"] = len(q.get("queue_pending") or [])
    except Exception:
        pass
    return out


# ---------------------------------------------------------------- 图像方案（首帧）
def _image():
    out = {"engine": "本地 ComfyUI · Qwen Image 2.1"}
    try:
        import frame_engine as FE
        out.update({
            "unet": getattr(FE, "UNET", ""),
            "clip": getattr(FE, "CLIP", ""),
            "vae": getattr(FE, "VAE", ""),
            "sigmas": getattr(FE, "SIGMAS", ""),
            "neg": getattr(FE, "NEG", ""),
        })
        size = getattr(FE, "SIZE", (0, 0))
        out["size"] = "%s×%s" % (size[0], size[1])
    except Exception as e:
        out["error"] = "读 frame_engine 失败：%s" % str(e)[:100]
    src = _read_text(os.path.join(HERE, "frame_engine.py"))
    m = re.search(r'"sampler_name":\s*"([\w\-]+)"', src)
    out["sampler"] = m.group(1) if m else ""
    m = re.search(r'"cfg":\s*([\d.]+)', src)
    out["cfg"] = m.group(1) if m else ""
    m = re.search(r"ref_files\[:(\d+)\]", src)
    out["refs_max"] = int(m.group(1)) if m else 0
    m = re.search(r"deadline\s*=\s*time\.time\(\)\s*\+\s*(\d+)\s*\*\s*60", src)
    out["timeout_min"] = int(m.group(1)) if m else 0
    out["sigmas_n"] = len([x for x in (out.get("sigmas") or "").split(",") if x.strip()]) - 1
    out["note"] = "采样 SamplerCustomAdvanced + ManualSigmas；参考图每张过 ImageScaleToTotalPixels(1MP, 32 步, lanczos)"
    return out


# ---------------------------------------------------------------- 视频方案
def _video():
    reg = _read_json(os.path.join(HERE, "方案注册表.json"), {}) or {}
    meta = reg.get("meta") or {}
    schemes = reg.get("schemes") or {}
    rows = []
    for sid, s in schemes.items():
        rows.append({
            "id": sid,
            "tier": s.get("tier"),
            "label": s.get("label"),
            "size": s.get("size"),
            "steps": s.get("steps"),
            "mode": s.get("mode"),
            "model": s.get("model"),
            "clip": s.get("clip"),
            "vae": s.get("vae"),
            "lora": s.get("lora"),
            "sec": s.get("sec"),
            "verified": bool(s.get("verified")),
            "note": s.get("verified_note") or s.get("resolution_note") or "",
            "best_for": s.get("best_for") or [],
            "avoid": s.get("avoid") or [],
        })
    key = lambda r: r["id"]
    return {
        "version": meta.get("version") or "",
        "scope": meta.get("scope") or "",
        "naming": meta.get("naming") or {},
        "preview": sorted([r for r in rows if r["tier"] == "preview"], key=key),
        "final": sorted([r for r in rows if r["tier"] == "final"], key=key),
        "cast_rules": reg.get("cast_rules") or {},
    }, rows


def _lip_params():
    src = _read_text(os.path.join(HERE, "dub_engine.py"))
    out = {"engine": "MiniMax H3 Ref2VA 音频驱动（替换口型）"}
    m = re.search(r'unet_name":\s*"([\w\.\-]+)"', src)
    out["unet"] = m.group(1) if m else ""
    m = re.search(r'clip_name":\s*"([\w\.\-]+)"', src)
    out["clip"] = m.group(1) if m else ""
    m = re.search(r'adapter_name":\s*"([\w\.\-]+)"', src)
    out["adapter"] = m.group(1) if m else ""
    m = re.search(r'shift_video":\s*(\d+),\s*"shift_audio":\s*(\d+)', src)
    if m:
        out["shift_video"], out["shift_audio"] = int(m.group(1)), int(m.group(2))
    m = re.search(r'"steps":\s*(\d+),\s*"min_raw_t":\s*([\d.]+),\s*"max_raw_t":\s*([\d.]+)', src)
    if m:
        out["steps"], out["max_raw_t"] = int(m.group(1)), float(m.group(3))
    m = re.search(r'"selection":\s*"([\w\-]+)"', src)
    out["sparse_attention"] = m.group(1) if m else ""
    m = re.search(r'"min_tokens":\s*(\d+)', src)
    out["dense_attn_min_tokens"] = int(m.group(1)) if m else 0
    m = re.search(r'mp\s*=\s*([\d.]+)\s+if\s+size\s*==\s*"preview"\s+else\s*([\d.]+)', src)
    if m:
        out["mp_preview"], out["mp_final"] = float(m.group(1)), float(m.group(2))
    out["vae"] = "minimax_h3_video_vae_fp16"
    out["audio_vae"] = "minimax_h3_audio_vae_fp32"
    return out


def _loudness():
    """响度口径从 worker.py 的常量读，避免页面写死一个和实际跑的对不上。"""
    src = _read_text(os.path.join(HERE, "worker.py"))
    m = re.search(r"LOUD_I,\s*LOUD_TP,\s*LOUD_LRA\s*=\s*([-\d.]+),\s*([-\d.]+),\s*([-\d.]+)", src)
    if m:
        return "两遍 loudnorm · I %s LUFS / TP %s dB / LRA %s" % (m.group(1), m.group(2), m.group(3))
    return "-16 LUFS"


# ---------------------------------------------------------------- 配音
def _voice():
    vs = _read_json(os.path.join(HERE, "声音设定.json"), {}) or {}
    cfg = _read_json(os.path.join(HERE, "recipes.json"), {}) or {}
    pace = cfg.get("speech_pace") or {}
    roles = []
    for name, c in (vs.get("characters") or {}).items():
        roles.append({"name": name, "id": c.get("id"), "seed": c.get("seed"),
                      "accent": c.get("accent"), "instruction": c.get("instruction_cn")})
    return {
        "engine": "Breeze-TTS-2 本地音色库",
        "model": vs.get("comfy_model") or "",
        "model_file": "Breeze-TTS-2-int8-hybrid.safetensors",
        "dtype": "auto",
        "device": "cuda",
        "design_node": "BreezeTTS2VoiceDesign（设计初版音色）",
        "clone_node": "BreezeTTS2VoiceClone（参考音克隆）",
        "default_seed": vs.get("default_seed"),
        "roles": roles,
        "pace": {"cps": pace.get("cps"), "line_cps": pace.get("line_cps"),
                 "max_line_sec": pace.get("max_line_sec"), "gap_sec": pace.get("gap_sec"),
                 "tempo_cap": pace.get("tempo_cap")},
        "loudness": _loudness(),
        "audio_policy": cfg.get("audio_policy") or {},
        "lip": _lip_params(),
    }


# ---------------------------------------------------------------- 模型库定位
def _model_roots():
    roots = [r"D:\ai\models",
             r"C:\Users\Administrator\ComfyUI-Installs\ComfyUI\ComfyUI\models",
             r"C:\Users\Administrator\ComfyUI-Shared\models"]
    extra = os.path.join(os.environ.get("APPDATA") or "", "Comfy Desktop", "instance-model-paths")
    for y in glob.glob(os.path.join(extra, "*.yaml")):
        for line in _read_text(y).splitlines():
            m = re.search(r"base_path:\s*'([^']+)'", line)
            if m:
                roots.append(m.group(1))
    seen, out = set(), []
    for r in roots:
        k = os.path.normcase(os.path.normpath(r))
        if k not in seen and os.path.isdir(r):
            seen.add(k)
            out.append(r)
    return out


def _model_index(ttl=300):
    now = time.time()
    if _MODEL_IDX["map"] and now - _MODEL_IDX["at"] < ttl:
        return _MODEL_IDX["map"]
    idx, files = {}, []
    for root in _model_roots():
        for dp, _dn, fn in os.walk(root):
            for f in fn:
                if f.lower().endswith((".safetensors", ".gguf", ".pth", ".ckpt")):
                    files.append(os.path.join(dp, f))
    for p in files:
        name = os.path.basename(p)
        if name in idx:
            continue
        try:
            st = os.stat(p)
        except Exception:
            continue
        idx[name] = {"path": p, "gb": _gb(st.st_size),
                     "date": time.strftime("%Y-%m-%d", time.localtime(st.st_mtime)),
                     "dir": os.path.basename(os.path.dirname(p))}
    _MODEL_IDX["map"], _MODEL_IDX["at"] = idx, now
    return idx


def _collect_models(rows, image, voice, lip):
    want = {}

    def add(name, kind, role):
        n = (name or "").strip()
        if not n:
            return
        if not n.lower().endswith((".safetensors", ".gguf", ".pth", ".ckpt")):
            n = n + ".safetensors"
        w = want.setdefault(n, {"name": n, "kinds": [], "roles": []})
        if kind not in w["kinds"]:
            w["kinds"].append(kind)
        if role not in w["roles"]:
            w["roles"].append(role)

    add(image.get("unet"), "图像", "首帧 UNET")
    add(image.get("clip"), "图像", "首帧 CLIP")
    add(image.get("vae"), "图像", "首帧 VAE")
    for r in rows:
        tag = "%s %s" % (r["id"], r.get("label") or "")
        add(r.get("model"), "视频", tag)
        add(r.get("clip"), "视频", tag)
        add(r.get("vae"), "视频", tag)
        add(r.get("lora"), "视频", tag)
    add(voice.get("model_file"), "配音", "音色克隆")
    for n in _safetensors_in(_read_text(os.path.join(HERE, "dub_engine.py"))):
        add(n, "口型", "H3 口型")
    idx = _model_index()
    out = []
    for n, w in want.items():
        f = idx.get(n)
        out.append({"name": n, "kinds": w["kinds"], "roles": w["roles"][:6],
                    "roles_n": len(w["roles"]),
                    "found": bool(f),
                    "gb": f["gb"] if f else 0,
                    "date": f["date"] if f else "",
                    "dir": f["dir"] if f else ""})
    order = {"图像": 0, "视频": 1, "口型": 2, "配音": 3}
    out.sort(key=lambda x: (order.get((x["kinds"] or ["z"])[0], 9), x["name"]))
    return out


# ---------------------------------------------------------------- 汇总
def collect(project="project1"):
    t0 = time.time()
    host = _host()
    comfy = _comfy()
    image = _image()
    video, rows = _video()
    voice = _voice()
    models = _collect_models(rows, image, voice, voice.get("lip") or {})

    checks = []
    for d in host.get("disks") or []:
        if d["free_gb"] < 15:
            checks.append({"level": "warn",
                           "text": "%s 盘仅剩 %.1f GB，渲染前先清产出/备份" % (d["drive"], d["free_gb"])})
    if not comfy.get("online"):
        checks.append({"level": "err", "text": "ComfyUI 未连上（%s），图像/视频/口型都跑不了" % COMFY})
    miss = [m["name"] for m in models if not m["found"]]
    if miss:
        checks.append({"level": "err", "text": "模型缺失 %d 个：%s" % (len(miss), "、".join(miss[:4]))})
    if (comfy.get("vram_free_gb") or 99) < 4:
        checks.append({"level": "warn", "text": "显存仅剩 %.1f GB，提交 H3 前先 /free" % comfy["vram_free_gb"]})

    return {
        "version": {"scheme": video["version"], "project": project,
                    "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "elapsed": round(time.time() - t0, 1)},
        "host": host,
        "comfy": comfy,
        "image": image,
        "video": video,
        "voice": voice,
        "models": models,
        "checks": checks,
    }


if __name__ == "__main__":
    print(json.dumps(collect(), ensure_ascii=False, indent=2))
