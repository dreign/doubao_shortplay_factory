import json, urllib.request, sys

H = "http://127.0.0.1:8188"
oi = json.load(urllib.request.urlopen(H + "/object_info", timeout=120))

WANT = ["TextEncodeAceStepAudio1.5", "EmptyAceStep1.5LatentAudio", "ACEStep15KeystoneConfig",
        "ModelSamplingACEStep", "ACEStepAudioPostProcessor", "ConditioningStableAudio",
        "EmptyLatentAudio", "VAEDecodeAudio", "SaveAudioAdvanced", "AudioVolumeNormalization",
        "SoundFlow_Mixer", "ACEStep15MusicalControls", "VAELoader", "UNETLoader", "CLIPLoader"]


def brief(name, spec):
    req = spec.get("input", {}).get("required", {})
    opt = spec.get("input", {}).get("optional", {})
    out = {}
    for k, v in list(req.items()) + list(opt.items()):
        t = v[0] if isinstance(v, list) and v else v
        if isinstance(t, list):
            t = "ENUM[" + ", ".join(map(str, t[:8])) + ("..." if len(t) > 8 else "") + "]"
        d = v[1] if isinstance(v, list) and len(v) > 1 and isinstance(v[1], dict) else {}
        out[k] = {"type": t, **{kk: d[kk] for kk in ("default", "min", "max") if kk in d}}
    print("### " + name + "  -> out: " + str(spec.get("output")))
    print(json.dumps(out, ensure_ascii=False, indent=1)[:1800])


for w in WANT:
    if w in oi:
        brief(w, oi[w])
    else:
        print("### " + w + "  MISSING")

# 枚举模型名
for node, key in [("UNETLoader", "unet_name"), ("CLIPLoader", "clip_name"), ("VAELoader", "vae_name"),
                  ("CheckpointLoaderSimple", "ckpt_name")]:
    if node in oi:
        vals = oi[node]["input"]["required"].get(key, [None])[0]
        if isinstance(vals, list):
            hit = [v for v in vals if any(s in v.lower() for s in ("ace", "stable", "audio", "qwen_4b", "qwen_0.6b", "music"))]
            print("### " + node + "." + key + " -> " + json.dumps(hit, ensure_ascii=False))
