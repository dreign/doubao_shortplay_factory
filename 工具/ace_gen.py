"""ACE-Step 1.5 turbo 文本生音乐（ComfyUI API 直连，SamplerCustomAdvanced 链）。
用法：
  python ace_gen.py --tags "dark cinematic drone, low cello, wind" --duration 12 --bpm 70 \
      --keyscale "C minor" --seed 1 --out x.wav [--steps 8] [--cfg 1.0] [--shift 1.0]
"""
import argparse, json, os, time, urllib.request, urllib.parse, urllib.error, uuid

H = "http://127.0.0.1:8188"


def post(graph):
    data = json.dumps({"prompt": graph, "client_id": uuid.uuid4().hex}).encode()
    req = urllib.request.Request(H + "/prompt", data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError("HTTP %s: %s" % (e.code, e.read().decode("utf-8", "ignore")[:1500]))


def wait(pid, timeout=2400):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            hist = json.load(urllib.request.urlopen(H + "/history/" + pid, timeout=30))
        except Exception:
            hist = {}
        if pid in hist:
            return hist[pid]
        time.sleep(2)
    raise TimeoutError("ACE 生成超时")


def gen(tags, neg, duration, bpm, keyscale, seed, steps, cfg, shift, prefix, out, lang="en", tsig="4", encoder="task"):
    enc_in = {"clip": ["3", 0], "text": tags, "task_type": "text2music",
              "bpm": bpm, "duration": float(duration), "keyscale": keyscale,
              "timesignature": tsig, "language": lang, "seed": seed,
              "lyrics": "", "track_name": "None", "cfg_scale": 2.0,
              "temperature": 0.85, "top_p": 0.9, "top_k": 0, "min_p": 0.0}
    g = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "acestep_v1.5_turbo.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "ModelSamplingACEStep", "inputs": {"model": ["1", 0], "shift": shift}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_4b_ace15.safetensors", "type": "ace", "device": "default"}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": "ace_1.5_vae.safetensors"}},
        "5": {"class_type": "ACEStep15TaskTextEncode", "inputs": enc_in},
        "6": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["5", 0]}},
        "7": {"class_type": "EmptyAceStep1.5LatentAudio", "inputs": {"seconds": float(duration), "batch_size": 1}},
        "8": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "9": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "10": {"class_type": "BasicScheduler", "inputs": {"model": ["2", 0], "scheduler": "simple", "steps": steps, "denoise": 1.0}},
        "11": {"class_type": "CFGGuider", "inputs": {"model": ["2", 0], "positive": ["5", 0], "negative": ["6", 0], "cfg": cfg}},
        "12": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["8", 0], "guider": ["11", 0],
                                                                 "sampler": ["9", 0], "sigmas": ["10", 0], "latent_image": ["7", 0]}},
        "13": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["12", 0], "vae": ["4", 0]}},
        "14": {"class_type": "SaveAudio", "inputs": {"audio": ["13", 0], "filename_prefix": prefix}},
    }
    r = post(g)
    if "prompt_id" not in r:
        raise RuntimeError("提交失败: " + json.dumps(r, ensure_ascii=False)[:800])
    pid = r["prompt_id"]
    print("queued", pid, flush=True)
    hist = wait(pid)
    st = hist.get("status", {})
    if st.get("status_str") == "error":
        msg = json.dumps(st, ensure_ascii=False)
        raise RuntimeError("执行报错: " + msg[:1500])
    for node, v in hist.get("outputs", {}).items():
        for a in v.get("audio", []):
            q = urllib.parse.urlencode({"filename": a["filename"], "subfolder": a.get("subfolder", ""), "type": a.get("type", "output")})
            data = urllib.request.urlopen(H + "/view?" + q, timeout=180).read()
            os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
            open(out, "wb").write(data)
            print("saved", out, len(data) // 1024, "KB", flush=True)
            return out
    raise RuntimeError("无音频输出: " + json.dumps(hist.get("outputs", {}), ensure_ascii=False)[:600])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tags", required=True)
    ap.add_argument("--neg", default="")
    ap.add_argument("--duration", type=float, default=12)
    ap.add_argument("--bpm", type=int, default=80)
    ap.add_argument("--keyscale", default="C minor")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--steps", type=int, default=8)
    ap.add_argument("--cfg", type=float, default=1.0)
    ap.add_argument("--shift", type=float, default=1.0)
    ap.add_argument("--prefix", default="audio/ace")
    ap.add_argument("--out", required=True)
    ap.add_argument("--lang", default="en")
    ap.add_argument("--tsig", default="4")
    ap.add_argument("--encoder", default="task", choices=["task"])
    a = ap.parse_args()
    gen(a.tags, a.neg, a.duration, a.bpm, a.keyscale, a.seed, a.steps, a.cfg, a.shift, a.prefix, a.out, a.lang, a.tsig, a.encoder)
