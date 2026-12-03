import json, urllib.request

H = "http://127.0.0.1:8188"
oi = json.load(urllib.request.urlopen(H + "/object_info", timeout=120))

for n in ["ACEStep15NativeCoverGuider", "ACEStep15NativeLegoGuider", "ACEStep15HybridGuider",
          "SamplerCustomAdvanced", "KSamplerSelect", "BasicScheduler", "ACEStep15KeystoneConfig",
          "ACEStep15SilenceLatent", "ACEStepLatentToAudio"]:
    if n not in oi:
        print("###", n, "MISSING")
        continue
    s = oi[n]
    print("###", n, "out", s.get("output"), "->", s.get("output_name"))
    for k, v in s["input"].get("required", {}).items():
        t = v[0] if isinstance(v, list) and v else v
        if isinstance(t, list):
            t = "ENUM" + str(t[:10])
        d = v[1] if isinstance(v, list) and len(v) > 1 and isinstance(v[1], dict) else {}
        print("   ", k, t, {kk: d[kk] for kk in ("default",) if kk in d})

# 找所有输出 GUIDER 的节点
print("--- GUIDER producers ---")
for name, s in oi.items():
    if "GUIDER" in (s.get("output") or []):
        print("  ", name, s.get("output"))
