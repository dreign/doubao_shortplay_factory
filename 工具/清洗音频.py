"""清洗音频（Inworld Voice Isolator v1 封装）

把带噪/带 BGM 的录音洗成干净人声，同时输出被去掉的背景；并打印一份
"洗前 vs 洗后"的客观对比（电平、高频保留、波形相关度），用来判断模型是
只去噪声，还是顺带把人声也磨了。

用法：
  python 清洗音频.py <输入> [输出人声.wav] [--bg 背景.wav] [--device cuda] [--mode offline]
  输入可以是 wav / mp3 / m4a / mp4（视频会先用 ffmpeg 抽音轨）

依赖：inworld-voice-isolation（装在 ComfyUI 的 venv 里）
  C:\\Users\\Administrator\\ComfyUI-Installs\\ComfyUI\\ComfyUI\\.venv\\Scripts\\python.exe
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CFG = json.load(open(os.path.join(ROOT, "recipes.json"), encoding="utf-8"))
FF = CFG["ffmpeg"]

import numpy as np
import torch
import soundfile as sf


def to_wav(src, dst):
    """任意音视频 -> 48k 单声道 float wav"""
    subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src,
                    "-vn", "-ac", "1", "-ar", "48000", "-c:a", "pcm_f32le", dst], check=True)
    return dst


def stats(x, sr, tag):
    rms = float(np.sqrt(np.mean(x ** 2)) + 1e-12)
    peak = float(np.max(np.abs(x)) + 1e-12)
    # 分频带能量占比（判断高频是否被削）
    spec = np.abs(np.fft.rfft(x[: sr * 5] if len(x) > sr * 5 else x)) ** 2
    freqs = np.fft.rfftfreq(len(x[: sr * 5] if len(x) > sr * 5 else x), 1 / sr)
    total = spec.sum() + 1e-12
    def band(a, b):
        return float(spec[(freqs >= a) & (freqs < b)].sum() / total)
    print(f"  {tag}: RMS {20*np.log10(rms):.1f} dBFS · peak {20*np.log10(peak):.1f} dBFS · "
          f"2-4k {band(2000,4000)*100:.1f}% · 8-16k {band(8000,16000)*100:.1f}%")
    return rms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("voice", nargs="?", default=None)
    ap.add_argument("--bg", default=None)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--mode", default="offline", choices=["offline", "streaming"])
    ap.add_argument("--model", default="inworld/voice-isolator")
    a = ap.parse_args()

    src = os.path.abspath(a.src)
    out_v = os.path.abspath(a.voice) if a.voice else os.path.splitext(src)[0] + "_clean.wav"
    out_b = os.path.abspath(a.bg) if a.bg else os.path.splitext(out_v)[0] + "_background.wav"
    tmp = os.path.join(HERE, "_tmp_in.wav")

    print(f"[1/4] 抽音轨 -> {tmp}")
    to_wav(src, tmp)
    x, sr = sf.read(tmp, dtype="float32")
    print(f"      时长 {len(x)/sr:.1f}s · {sr} Hz · 单声道")
    print("[2/4] 洗前指标")
    rms_in = stats(x, sr, "原始")

    if a.device == "cuda":
        torch.cuda.reset_peak_memory_stats()

    print(f"[3/4] 推理（{a.mode} / {a.device}）")
    from inworld import voice_isolation
    t0 = time.time()
    model = voice_isolation.VoiceIsolator(a.model, device=a.device)
    t1 = time.time()
    if a.mode == "offline":
        voice = model.isolate(x, sr)
    else:
        session = model.stream()
        outs = []
        x48 = x
        for i in range(0, len(x48), 960):
            outs.append(session.push(x48[i:i + 960]))
        outs.append(session.flush())
        voice = torch.cat(outs).cpu().numpy() if outs and torch.is_tensor(outs[0]) else np.concatenate(outs)
    t2 = time.time()

    voice = np.asarray(voice, dtype="float32").reshape(-1)
    n = min(len(voice), len(x))
    voice, xin = voice[:n], x[:n]

    sf.write(out_v, voice, sr, subtype="FLOAT")
    bg = (xin - voice).astype("float32")
    sf.write(out_b, bg, sr, subtype="FLOAT")

    print("[4/4] 洗后指标")
    rms_out = stats(voice, sr, "人声")
    stats(bg, sr, "被去掉")
    corr = float(np.corrcoef(xin, voice)[0, 1]) if n > 10 else 0.0
    gain = 20 * np.log10((rms_out + 1e-12) / (rms_in + 1e-12))
    peak_mem = (torch.cuda.max_memory_allocated() / 1024 ** 2) if a.device == "cuda" else 0
    print(f"\n耗时 {t2-t0:.1f}s（加载 {t1-t0:.1f}s + 推理 {t2-t1:.1f}s），"
          f"RTF {(t2-t1)/(len(x)/sr):.2f}x，峰值显存 {peak_mem:.0f} MB")
    print(f"人声增益 {gain:+.1f} dB · 波形相关度 {corr:.3f}")
    print(f"输出：\n  人声 {out_v}\n  背景 {out_b}")


if __name__ == "__main__":
    main()
