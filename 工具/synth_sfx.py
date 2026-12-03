"""合成 E31 预告片全部拟音、环境与重音素材（无版权，48k 立体声）。
输出到 projects/project2/音频/SFX/
"""
import json, os, wave
import numpy as np

SR = 48000
OUT = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project2\音频\SFX"
rng = np.random.default_rng(20261203)


def save(name, x, peak=0.89):
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    m = np.max(np.abs(x)) or 1.0
    x = x / m * peak
    pcm = (x * 32767).astype(np.int16)
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def n_of(sec):
    return int(SR * sec)


def noise(n, seed=None):
    r = np.random.default_rng(seed) if seed is not None else rng
    return r.standard_normal(n)


def band(x, lo, hi, order=2):
    """FFT 域带通（零相位，够用）。"""
    f = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1 / SR)
    m = np.ones_like(freqs)
    lo = max(lo, 1)
    m *= 1 / (1 + (lo / np.maximum(freqs, 1e-6)) ** (2 * order))
    m *= 1 / (1 + (freqs / hi) ** (2 * order))
    return np.fft.irfft(f * m, len(x))


def low(x, fc, order=2):
    return band(x, 1, fc, order)


def high(x, fc, order=2):
    f = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1 / SR)
    m = 1 / (1 + (fc / np.maximum(freqs, 1e-6)) ** (2 * order))
    return np.fft.irfft(f * m, len(x))


def ad(n, a, d):
    """attack/release 线性包络（秒）。"""
    e = np.ones(n)
    na, nd = max(1, int(a * SR)), max(1, int(d * SR))
    na = min(na, n)
    nd = min(nd, n)
    e[:na] = np.linspace(0, 1, na)
    e[-nd:] *= np.linspace(1, 0, nd)
    return e


def expdec(n, tau):
    return np.exp(-np.arange(n) / (tau * SR))


def verb(x, mix=0.22, decay=0.6, lp=5000):
    n = len(x) + int(decay * SR)
    y = np.zeros(n)
    y[:len(x)] += x
    for d, g in ((0.031, 0.42), (0.047, 0.33), (0.071, 0.26), (0.103, 0.19), (0.149, 0.13)):
        k = int(d * SR)
        y[k:k + len(x)] += x * g
    y = low(y, lp)
    y = y / (np.max(np.abs(y)) or 1)
    return y * mix + np.pad(x, (0, n - len(x))) * (1 - mix)


def stereo(x, spread=0.006):
    d = int(spread * SR)
    l = x
    r = np.pad(x, (d, 0))[:len(x)]
    return np.stack([l, r * 0.97], 1)


def tone(f, n, amp=1.0, tau=None):
    t = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * t) * amp
    if tau:
        s *= expdec(n, tau)
    return s


def sweep(f0, f1, n, amp=1.0):
    t = np.arange(n) / SR
    k = (f1 / f0) ** (1 / (n / SR))
    ph = 2 * np.pi * f0 * (k ** t - 1) / np.log(k)
    return np.sin(ph) * amp


# ---------------- 环境床（8s 循环） ----------------
def amb(name, lo, hi, level=0.5, mod=0.15, air=0.0, seed=1, seconds=8.0):
    n = n_of(seconds)
    x = band(noise(n, seed), lo, hi)
    if air:
        x += 0.35 * band(noise(n, seed + 7), hi * 1.2, 12000)
    t = np.arange(n) / SR
    lfo = 1 + mod * np.sin(2 * np.pi * 0.11 * t + seed) * np.sin(2 * np.pi * 0.037 * t)
    x = x * lfo
    x = x / (np.max(np.abs(x)) or 1) * level
    save(name, stereo(np.tile(x, 1)))


amb("amb_street_far", 180, 2200, 0.5, 0.25, 0.15, 11)
amb("amb_waste_wind", 90, 1400, 0.55, 0.35, 0.05, 12)
amb("amb_gate_hall", 120, 3000, 0.45, 0.2, 0.1, 13)
amb("amb_hall_room", 80, 900, 0.35, 0.08, 0.0, 14)
amb("amb_street_crowd", 250, 3500, 0.5, 0.3, 0.2, 15)
amb("amb_room_night", 60, 700, 0.3, 0.06, 0.0, 16)
amb("amb_ertang_night", 70, 1100, 0.32, 0.1, 0.0, 17)
amb("amb_street_wind", 150, 2600, 0.42, 0.28, 0.12, 18)
amb("amb_study_night", 65, 800, 0.3, 0.07, 0.0, 19)
amb("amb_dusk_wind", 110, 1800, 0.45, 0.3, 0.08, 20)
amb("amb_throne_reverb", 90, 2400, 0.4, 0.12, 0.1, 21)
amb("amb_alley_wind", 160, 2800, 0.4, 0.26, 0.1, 22)

# ---------------- 纸 ----------------
n = n_of(0.42)
x = band(noise(n, 31), 1200, 6500) * ad(n, 0.05, 0.3)
x *= 0.7 + 0.5 * np.abs(np.sin(2 * np.pi * 11 * np.arange(n) / SR))
save("paper_brush_01", stereo(x, 0.004))

n = n_of(0.55)
x = band(noise(n, 32), 900, 5200) * ad(n, 0.06, 0.4)
x *= 0.6 + 0.6 * np.abs(np.sin(2 * np.pi * 9 * np.arange(n) / SR))
save("paper_brush_02", stereo(x, 0.004))

n = n_of(0.16)
save("paper_flap", stereo(band(noise(n, 33), 700, 4500) * ad(n, 0.01, 0.12), 0.005))

n = n_of(0.2)
x = band(noise(n, 34), 300, 3000) * expdec(n, 0.035) + 0.5 * tone(180, n, 1, 0.05)
save("paper_slap", stereo(x, 0.003))

n = n_of(0.26)
save("finger_paper", stereo(band(noise(n, 35), 1500, 7000) * ad(n, 0.02, 0.2) * 0.6, 0.003))

# ---------------- 玉 / 金属 ----------------
n = n_of(0.5)
x = tone(2620, n, 0.8, 0.05) + tone(3970, n, 0.5, 0.035) + tone(5310, n, 0.25, 0.02)
x += band(noise(n, 41), 2000, 9000) * expdec(n, 0.008) * 0.6
save("jade_click", stereo(verb(x, 0.25, 0.35, 7000), 0.002))

n = n_of(0.14)
save("thumb_press", stereo(low(noise(n, 42), 600) * expdec(n, 0.02), 0.002))

n = n_of(0.9)
x = tone(1180, n, 0.7, 0.18) + tone(1760, n, 0.5, 0.13) + tone(2630, n, 0.35, 0.09)
x = np.tanh(x * 2.2) * 0.7
save("metal_stinger", stereo(verb(x, 0.3, 0.5, 6000), 0.003))

n = n_of(1.1)
x = tone(2100, n, 0.35, 0.4) + band(noise(n, 43), 2500, 8000) * ad(n, 0.15, 0.6) * 0.3
save("sword_hum", stereo(x, 0.004))

n = n_of(0.45)
x = band(noise(n, 44), 1800, 7000) * expdec(n, 0.06)
x += tone(1450, n, 0.4, 0.05) + tone(2200, n, 0.3, 0.04)
save("armor_clink", stereo(verb(x, 0.18, 0.4, 8000), 0.003))

n = n_of(1.2)
x = np.zeros(n)
for i, off in enumerate((0.0, 0.09, 0.17, 0.26, 0.33)):
    k = int(off * SR)
    seg = band(noise(n - k, 45 + i), 1500, 6000) * expdec(n - k, 0.05)
    seg += tone(1300 + 180 * i, n - k, 0.35, 0.04)
    x[k:] += seg
save("armor_clatter", stereo(verb(x, 0.2, 0.5, 7000), 0.004))

# ---------------- 布 ----------------
def cloth(name, dur, lo, hi, seed, att=0.04, rel=0.3, amp=0.7, spread=0.005):
    n = n_of(dur)
    x = band(noise(n, seed), lo, hi) * ad(n, att, rel)
    x *= 0.65 + 0.45 * np.abs(np.sin(2 * np.pi * 7 * np.arange(n) / SR))
    save(name, stereo(x * amp, spread))


cloth("cloth_tear", 0.45, 700, 4000, 51, 0.01, 0.4, 0.8)
cloth("robe_spread", 0.8, 300, 2500, 52, 0.08, 0.6, 0.6)
cloth("cape_spread", 1.0, 250, 2200, 53, 0.1, 0.7, 0.6)
cloth("cloth_move", 0.5, 400, 3000, 54, 0.05, 0.4, 0.5)
cloth("robe_swish", 0.7, 350, 2800, 55, 0.06, 0.5, 0.6)
cloth("sleeve_move", 0.4, 500, 3200, 56, 0.04, 0.3, 0.4)
cloth("cloth_kneel", 0.35, 250, 1800, 57, 0.02, 0.3, 0.7)

# ---------------- 泥 / 土 / 身体 ----------------
n = n_of(0.6)
x = low(noise(n, 61), 400) * ad(n, 0.02, 0.5) + low(noise(n, 62), 1200) * expdec(n, 0.1) * 0.4
save("mud_hand", stereo(x, 0.006))

n = n_of(0.7)
x = band(noise(n, 63), 800, 5000) * ad(n, 0.05, 0.6) * 0.5
save("mat_rustle", stereo(x, 0.006))

n = n_of(0.5)
x = low(noise(n, 64), 500) * ad(n, 0.03, 0.4) * 0.8
save("corpse_hand", stereo(x, 0.005))

n = n_of(0.3)
x = band(noise(n, 65), 600, 4000) * ad(n, 0.02, 0.25) * 0.4
save("hand_away", stereo(x, 0.004))

n = n_of(0.5)
x = tone(70, n, 1.0, 0.09) + low(noise(n, 66), 900) * expdec(n, 0.05) * 0.7
save("forehead_brick", stereo(verb(x, 0.18, 0.5, 3000), 0.003))

n = n_of(0.9)
x = tone(58, n, 1.0, 0.12) + low(noise(n, 67), 700) * expdec(n, 0.07) * 0.8
x += tone(2400, n, 0.15, 0.02)
save("knee_slab", stereo(verb(x, 0.22, 0.7, 4000), 0.003))

n = n_of(0.3)
x = tone(95, n, 0.9, 0.05) + band(noise(n, 68), 300, 3000) * expdec(n, 0.04) * 0.6
save("step_forward", stereo(verb(x, 0.12, 0.25, 4000), 0.004))

n = n_of(0.9)
x = np.zeros(n)
for i, off in enumerate((0.0, 0.34, 0.68)):
    k = int(off * SR)
    seg = tone(90, n - k, 0.9, 0.05) + band(noise(n - k, 69 + i), 400, 3500) * expdec(n - k, 0.05) * 0.55
    x[k:] += seg
save("steps_stone", stereo(verb(x, 0.18, 0.6, 4500), 0.004))

n = n_of(0.8)
x = np.zeros(n)
for i, off in enumerate((0.0, 0.30, 0.58)):
    k = int(off * SR)
    seg = tone(120, n - k, 0.5, 0.04) + band(noise(n - k, 71 + i), 500, 4000) * expdec(n - k, 0.04) * 0.35
    x[k:] += seg
save("steps_light", stereo(x, 0.004))

n = n_of(1.4)
x = np.zeros(n)
for i, off in enumerate((0.0, 0.075, 0.19, 0.27, 0.4, 0.52)):
    k = int(off * SR)
    seg = low(noise(n - k, 73 + i), 1000) * expdec(n - k, 0.06) * 0.6
    x[k:] += seg
save("kneel_many", stereo(verb(x, 0.2, 0.8, 3500), 0.006))

n = n_of(0.5)
x = sweep(1300, 420, n_of(0.09), 1.0)
x = np.pad(x * expdec(len(x), 0.04), (0, n - len(x)))
save("blood_drop", stereo(verb(x, 0.15, 0.3, 6000), 0.002))

n = n_of(0.35)
x = sweep(1100, 380, n_of(0.07), 1.0)
x = np.pad(x * expdec(len(x), 0.03), (0, n - len(x)))
save("blood_drip", stereo(x, 0.002))

n = n_of(1.2)
t = np.arange(n) / SR
beat = np.zeros(n)
for off in (0.0, 0.21):
    k = int(off * SR)
    seg = tone(52, n - k, 1.0, 0.07) * (1 + 0.3 * np.sin(2 * np.pi * 2 * np.arange(n - k) / SR))
    beat[k:] += seg
save("heartbeat", stereo(low(beat, 200), 0.002))

n = n_of(0.9)
save("tinnitus_4k", stereo(tone(3980, n, 0.4) * ad(n, 0.25, 0.45), 0.003))

n = n_of(1.4)
x = band(noise(n, 81), 3000, 9000) * ad(n, 0.5, 0.7) * 0.25
save("incense_sway", stereo(x, 0.006))

n = n_of(1.1)
t = np.arange(n) / SR
x = band(noise(n, 82), 900, 2600)
x *= 1 + 0.6 * np.sin(2 * np.pi * 0.4 * t)
x *= ad(n, 0.2, 0.5)
save("door_hinge", stereo(x * 0.8, 0.005))

# ---------------- 钟磬 ----------------
n = n_of(3.4)
x = np.zeros(n)
for f, a, tau in ((196, 0.9, 1.9), (392, 0.5, 1.3), (540, 0.35, 1.0),
                  (728, 0.22, 0.7), (1090, 0.14, 0.5), (1740, 0.09, 0.35)):
    x += tone(f, n, a, tau)
x += band(noise(n, 83), 2000, 9000) * expdec(n, 0.03) * 0.4
x *= ad(n, 0.004, 0.2)
save("bell_chime", stereo(verb(x, 0.3, 1.2, 6000), 0.008), peak=0.8)

# ---------------- 土 / 玉 + 上升 ----------------
n = n_of(0.4)
x = band(noise(n, 84), 200, 2500) * ad(n, 0.03, 0.3) * 0.7
save("soil_drop", stereo(x, 0.005))

n = n_of(0.45)
x = band(noise(n, 85), 150, 2000) * ad(n, 0.02, 0.35) * 0.7
x += tone(280, n, 0.15, 0.05)
save("soil_on_jade", stereo(x, 0.005))

n = n_of(2.6)
x = band(noise(n, 86), 200, 6000) * (np.linspace(0, 1, n) ** 2) * 0.5
x += tone(2650, n, 0.15) * np.linspace(0, 1, n) ** 3
x += tone(3970, n, 0.1) * np.linspace(0, 1, n) ** 3
save("swell_shimmer", stereo(x, 0.008))

# ---------------- 重音（hits） ----------------
n = n_of(2.4)
x = sweep(62, 34, n, 1.0) * expdec(n, 0.5)
x += low(noise(n, 91), 300) * expdec(n, 0.12) * 0.8
save("impact_heavy", stereo(verb(x, 0.3, 1.2, 2500), 0.004), peak=0.95)

n = n_of(1.6)
x = sweep(80, 30, n, 1.0) * expdec(n, 0.3)
save("impact_sub", stereo(x, 0.002), peak=0.95)

n = n_of(2.8)
t = np.arange(n) / SR
saw = 2 * ((55 * t) % 1) - 1
x = np.tanh(saw * 3.0) * 0.8 + 0.5 * np.sin(2 * np.pi * 27.5 * t)
x += 0.3 * np.tanh((2 * ((110 * t) % 1) - 1) * 3.0)
x = low(x, 900) * ad(n, 0.03, 1.6)
save("braam", stereo(verb(x, 0.32, 1.5, 3000), 0.006), peak=0.92)

n = n_of(2.0)
t = np.arange(n) / SR
saw = 2 * ((65 * t) % 1) - 1
x = np.tanh(saw * 2.2) * 0.6 + 0.4 * np.sin(2 * np.pi * 32.5 * t)
x = low(x, 700) * ad(n, 0.05, 1.2)
save("braam_soft", stereo(verb(x, 0.28, 1.2, 2500), 0.006), peak=0.85)

n = n_of(0.75)
x = tone(880, n, 0.6, 0.2) + tone(1320, n, 0.4, 0.15) + tone(1980, n, 0.25, 0.1)
x = np.tanh(x * 1.8) * 0.7
save("stinger_short", stereo(verb(x, 0.25, 0.4, 6000), 0.004))

n = n_of(1.2)
x = tone(660, n, 0.4, 0.35) + tone(990, n, 0.3, 0.25) + tone(1480, n, 0.2, 0.18)
x += band(noise(n, 92), 3000, 10000) * expdec(n, 0.02) * 0.5
save("stinger_button", stereo(verb(x, 0.3, 0.6, 7000), 0.005), peak=0.88)

n = n_of(4.2)
x = band(noise(n, 93), 300, 8000) * (np.linspace(0, 1, n) ** 1.8)
x += 0.4 * band(noise(n, 94), 2000, 12000) * (np.linspace(0, 1, n) ** 3)
save("riser", stereo(x, 0.008))

print("SFX files:", len([f for f in os.listdir(OUT) if f.endswith(".wav")]))
