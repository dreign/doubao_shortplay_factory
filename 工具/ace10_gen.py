"""ACE-Step 1.0（checkpoint 一体化）文本生音乐，跑通优先。"""
import argparse, json, os, time, urllib.request, urllib.parse, urllib.error, uuid

H = "http://127.0.0.1:8188"


def post(graph):
    data = json.dumps({"prompt": graph, "client_id": uuid.uuid4().hex}).encode()
    req = urllib.request.Request(H + "/prompt", data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError("HTTP %s: %s" % (e.code, e.read().decode("utf-8", "ignore")[:1200]))


def gen(tags, duration, bpm, keyscale, seed, steps, cfg, prefix, out, lyrics=""):
    g = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "ace_step_v1_3.5b.safetensors"}},
        "2": {"class_type": "TextEncodeAceStepAudio", "inputs": {
            "clip": ["1", 1], "tags": tags, "lyrics": lyrics, "bpm": bpm, "duration": float(duration),
            "timesignature": "4", "language": "en", "keyscale": keyscale,
            "generate_audio_codes": True, "cfg_scale": 2.0, "temperature": 0.85, "top_p": 0.9,
            "top_k": 0, "min_p": 0.0, "seed": seed, "lyrics_strength": 0.99}},
        "3": {"class_type": "EmptyAceStepLatentAudio", "inputs": {"seconds": float(duration), "batch_size": 1}},
        "4": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "seed": seed, "steps": steps, "cfg": cfg,
            "sampler_name": "euler", "scheduler": "simple",
            "positive": ["2", 0], "negative": ["2", 0], "latent_image": ["3", 0], "denoise": 1.0}},
        "5": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["4", 0], "vae": ["1", 2]}},
        "6": {"class_type": "SaveAudio", "inputs": {"audio": ["5", 0], "filename_prefix": prefix}},
    }
    r = post(g)
    pid = r["prompt_id"]
    print("queued", pid, flush=True)
    t0 = time.time()
    while time.time() - t0 < 2400:
        hist = json.load(urllib.request.urlopen(H + "/history/" + pid, timeout=30))
        if pid in hist:
            h = hist[pid]
            if h.get("status", {}).get("status_str") == "error":
                raise RuntimeError("执行报错: " + json.dumps(h["status"], ensure_ascii=False)[:1200])
            for node, v in h.get("outputs", {}).items():
                for a in v.get("audio", []):
                    q = urllib.parse.urlencode({"filename": a["filename"], "subfolder": a.get("subfolder", ""), "type": a.get("type", "output")})
                    data = urllib.request.urlopen(H + "/view?" + q, timeout=180).read()
                    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
                    open(out, "wb").write(data)
                    print("saved", out, len(data) // 1024, "KB", flush=True)
                    return out
            raise RuntimeError("无音频输出: " + json.dumps(h.get("outputs", {}), ensure_ascii=False)[:500])
        time.sleep(2)
    raise TimeoutError("超时")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tags", required=True)
    ap.add_argument("--duration", type=float, default=12)
    ap.add_argument("--bpm", type=int, default=80)
    ap.add_argument("--keyscale", default="C minor")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--steps", type=int, default=40)
    ap.add_argument("--cfg", type=float, default=5.0)
    ap.add_argument("--prefix", default="audio/ace10")
    ap.add_argument("--out", required=True)
    ap.add_argument("--lyrics", default="")
    a = ap.parse_args()
    gen(a.tags, a.duration, a.bpm, a.keyscale, a.seed, a.steps, a.cfg, a.prefix, a.out, a.lyrics)
