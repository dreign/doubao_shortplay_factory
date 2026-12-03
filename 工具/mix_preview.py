"""按 mix.json 混一条 E31 音频预览（无对白版）。全部素材 48k/16bit 立体声。
音量口径：gain 直接视作 dBFS 峰值目标（对白假想 -8，BGM -18，环境 -30，hit -6）。
"""
import json, os, wave
import numpy as np

SR = 48000
ROOT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project2\音频"
MIX = os.path.join(ROOT, "EP031", "mix.json")
OUT = os.path.join(ROOT, "EP031", "e31_audio_preview_novo.wav")


def load(p):
    with wave.open(p, "rb") as w:
        n = w.getnframes()
        ch = w.getnchannels()
        x = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float64) / 32768.0
    if ch == 1:
        x = np.stack([x, x], 1)
    else:
        x = x.reshape(-1, ch)[:, :2]
    return x


def place(buf, x, at, gain_db, loop_to=None):
    if loop_to:
        need = int(loop_to * SR)
        if len(x) < need:
            x = np.tile(x, (need // len(x)) + 1)
    i = int(round(at * SR))
    if i >= len(buf):
        return
    seg = x[: len(buf) - i]
    buf[i:i + len(seg)] += seg * (10 ** (gain_db / 20.0))


d = json.load(open(MIX, encoding="utf-8"))
total = 0.0
for s in d["shots"]:
    total = max(total, s["at"] + s["len"])
N = int(round(total * SR)) + 1
mix = np.zeros((N, 2))

# BGM 床
bed = load(os.path.join(ROOT, "BGM", "e31_bed.wav"))
bed = bed / (np.max(np.abs(bed)) or 1) * (10 ** (-18 / 20.0))
place(mix, bed, 0.0, 0.0)

for s in d["shots"]:
    for a in s.get("amb", []):
        p = os.path.join(ROOT, a["file"])
        if os.path.exists(p):
            place(mix, load(p), s["at"] + a.get("at", 0.0), a["gain"], loop_to=s["len"])
        else:
            print("MISS", a["file"])
    for e in s.get("sfx", []):
        p = os.path.join(ROOT, e["file"])
        if os.path.exists(p):
            place(mix, load(p), s["at"] + e["at"], e["gain"])
        else:
            print("MISS", e["file"])

for h in d.get("hits", []):
    p = os.path.join(ROOT, h["file"])
    if os.path.exists(p):
        x = load(p)
        x = x / (np.max(np.abs(x)) or 1)
        place(mix, x, h["at"], h["gain"])
    else:
        print("MISS", h["file"])

for si in d.get("silence", []):
    i0 = int(si["at"] * SR)
    i1 = min(N, int((si["at"] + si["len"]) * SR))
    mix[i0:i1] *= 0.004

peak = np.max(np.abs(mix)) or 1
if peak > 0.98:
    mix = mix / peak * 0.98
pcm = (mix * 32767).astype(np.int16)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with wave.open(OUT, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("wrote", OUT, round(N / SR, 3), "s peak", round(peak, 3))
