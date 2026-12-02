"""首帧生成引擎：本地 ComfyUI + Qwen Image 2.1（改图 / 文生图）。

对外只暴露 generate()：把参考图 + 提示词变成一张 768x1344 的竖屏首帧候选图。
实测要点（2026-11-30）：
- 文本编码器必须是 qwen3vl_8b_int8_convrot.safetensors，
  换成 qwen3.5_9b_..._pe_i2i 会出「糊成一团」的废图。
- 采样走 SamplerCustomAdvanced + ManualSigmas 9 步（euler, cfg=1）。
"""
import json
import os
import shutil
import time
import urllib.parse
import urllib.request
import uuid

COMFY = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")
COMFY_INPUT = os.environ.get("COMFY_INPUT", r"C:\Users\Administrator\ComfyUI-Shared\input")

UNET = "qwen_image_2.1_int8_convrot.safetensors"
CLIP = "qwen3vl_8b_int8_convrot.safetensors"
VAE = "qwen_image_2.1_vae_bf16.safetensors"
SIGMAS = "1.0, 0.978453, 0.954180, 0.926626, 0.895080, 0.845148, 0.704534, 0.414568, 0.150000, 0"
NEG = "文字, 字幕, 水印, logo, 变形, 多手, 多指, 塑料感, 过度磨皮"
SIZE = (768, 1344)


def _req(url, data=None, timeout=30):
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"} if body else {})
    return urllib.request.urlopen(r, timeout=timeout)


def _stage_images(ref_files, tag):
    """把参考图复制进 ComfyUI 的 input 目录，返回可利用的 LoadImage 文件名。"""
    os.makedirs(COMFY_INPUT, exist_ok=True)
    names = []
    for i, src in enumerate(ref_files[:6], 1):
        ext = os.path.splitext(src)[1] or ".png"
        nm = "短剧_帧_%s_%d%s" % (tag, i, ext)
        shutil.copyfile(src, os.path.join(COMFY_INPUT, nm))
        names.append(nm)
    return names


def build_graph(image_names, prompt, seed=0, width=SIZE[0], height=SIZE[1], prefix="首帧"):
    g = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": UNET, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": CLIP, "type": "qwen_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}},
        "6": {"class_type": "TextEncodeQwenImage21", "inputs": {
            "clip": ["2", 0], "vae": ["3", 0], "resolution": 1024,
            "prompt": prompt, "negative_prompt": NEG}},
        "7": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "8": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["11", 0], "guider": ["12", 0], "sampler": ["13", 0],
            "sigmas": ["14", 0], "latent_image": ["7", 0]}},
        "11": {"class_type": "RandomNoise", "inputs": {"noise_seed": int(seed) or 0}},
        "12": {"class_type": "CFGGuider", "inputs": {"model": ["1", 0], "positive": ["6", 0],
                                                     "negative": ["6", 1], "cfg": 1.0}},
        "13": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "14": {"class_type": "ManualSigmas", "inputs": {"sigmas": SIGMAS}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": "%s_%s" % (prefix, time.strftime("%m%d%H%M%S"))}},
    }
    for i, nm in enumerate(image_names, 1):
        nid = str(100 + i)
        g[nid] = {"class_type": "LoadImage", "inputs": {"image": nm}}
        sid = str(110 + i)
        g[sid] = {"class_type": "ImageScaleToTotalPixels", "inputs": {
            "image": [nid, 0], "upscale_method": "lanczos", "megapixels": 1, "resolution_steps": 32}}
        g["6"]["inputs"]["images.image_%d" % i] = [sid, 0]
    return g


def generate(ref_files, prompt, out_path, seed=0, tag=None, on_log=None,
             width=SIZE[0], height=SIZE[1], prefix="首帧", on_prompt=None):
    """跑一张图，写到 out_path（PNG）。返回 (ok, 说明, 用时秒)。
    on_prompt(pid) 在提交成功后回调，用来把"本机 ComfyUI 正在跑哪张图"记到队列里。"""
    t0 = time.time()
    tag = tag or uuid.uuid4().hex[:8]
    log = on_log or (lambda *_: None)
    if not ref_files:
        prompt = "生成一张竖屏电影感剧照，画面无任何文字。" + prompt
    names = _stage_images(ref_files, tag)
    g = build_graph(names, prompt, seed, width, height, prefix)
    try:
        r = _req(COMFY + "/prompt", {"prompt": g, "client_id": "doubao-drama-frame"})
        pid = json.load(r)["prompt_id"]
    except Exception as e:
        return False, "提交 ComfyUI 失败：%s" % e, time.time() - t0
    if on_prompt:
        try:
            on_prompt(pid)
        except Exception:
            pass
    log("已提交 ComfyUI，prompt_id=%s" % pid)
    deadline = time.time() + 15 * 60
    while time.time() < deadline:
        time.sleep(3)
        try:
            h = json.load(_req(COMFY + "/history/" + pid, timeout=20))
        except Exception:
            continue
        if pid not in h:
            continue
        st = h[pid].get("status", {})
        for m in st.get("messages", []) or []:
            if m and m[0] == "execution_error":
                msg = (m[1] or {}).get("exception_message", "")
                return False, "ComfyUI 执行出错：%s" % (msg[:200] or "未知"), time.time() - t0
        for v in (h[pid].get("outputs") or {}).values():
            for im in (v.get("images") or []):
                q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im.get("subfolder", ""),
                                            "type": im.get("type", "output")})
                try:
                    data = urllib.request.urlopen(COMFY + "/view?" + q, timeout=60).read()
                except Exception as e:
                    return False, "取图失败：%s" % e, time.time() - t0
                os.makedirs(os.path.dirname(out_path), exist_ok=True)
                open(out_path, "wb").write(data)
                return True, "ok", round(time.time() - t0, 1)
        return False, "ComfyUI 跑完但没有出图", time.time() - t0
    return False, "等待 ComfyUI 超时（15 分钟）", time.time() - t0
