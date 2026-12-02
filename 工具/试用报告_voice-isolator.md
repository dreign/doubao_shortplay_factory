# voice-isolator 试用报告

组件：**inworld-ai/voice-isolator**（Inworld，2026-11-18 发布，代码与权重 Apache-2.0）
封装脚本：`工具/清洗音频.py`　实测日期：2026-11-29　硬件：RTX 5080 Laptop 16G

## 一、装在哪、怎么装

装在 ComfyUI 的 venv，借它现成的 torch 2.12.1+cu130（Python 3.13.12），不给系统 Python 再配一套 CUDA：

```powershell
$py = "C:\Users\Administrator\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe"
& $py -m pip install inworld-voice-isolation
```

`pip --dry-run` 确认过：只新增 `inworld-voice-isolation 1.0.0`，不动 torch / numpy / soundfile。

**权重不在 HF 直连可达范围**（`huggingface.co` 超时），必须走镜像拿：

```powershell
$env:HF_ENDPOINT = "https://hf-mirror.com"
```

缓存位置 `C:\Users\Administrator\.cache\huggingface\hub\models--inworld--voice-isolator`，两个 checkpoint：`denoiser.safetensors`（离线）与 `denoiser_realtime.safetensors`（流式）。

## 二、性能

| 项 | 实测 |
|---|---|
| 模型参数 | 64M（离线）/ 58M（流式） |
| 峰值显存 | **6605 MB**（16G 卡占用约 40%，可与 ComfyUI 共存但别同时跑 H3） |
| 推理速度 | 79.3s 音频用 21.3s，**RTF 0.27x**（首次加载含下载 12.4s，之后 0.9s） |
| 输出 | 48 kHz float wav，人声 + 被去掉的背景两条，时长与输入严格对齐 |

## 三、四个对照实验（判断它到底会不会伤语音）

| 输入 | 波形相关度 | 频带变化（0-2k / 2-4k / 4-8k / 8-12k，%） | 结论 |
|---|---|---|---|
| 干净 edge-tts（48k wav） | **1.000** | 93.8/3.4/2.1/0.7 → 完全一致 | 干净语音**原样透传**，不磨人声 |
| TTS 走 32k AAC 回环 | **1.000** | 一致 | 32k AAC 编码不是问题 |
| TTS + 粉噪 + 背景人声 + 440/660Hz 音乐床 | **0.996** | 一致 | SNR **1.8 → 21.5 dB**，真降噪 |
| E01 成片 对白段 30–45s | 0.823 | 5.45→1.35（4-8k） | 连对白上的噪声一起被拿走，高频略降 |
| E01 成片 环境段 0–10s | 0.726 | RMS **-18.5 → -52.5 dB** | 原素材底噪本身就跟对白一样响，模型把它关了 |

结论：**模型行为符合宣传**——只去环境，不伤干净人声。E01 上"看起来像被磨平"，是因为那版旧配方成片的底噪本来就大（环境段 RMS -18.5 dBFS，等于对白电平），被当成噪声清掉了。

顺带发现一个待查项：`成片/E01_正式.mp4` 的音轨底噪偏高（新 vo 链路加了 0.010 粉噪，理论上远低于此），下次重跑 E01 前后各测一次环境段 RMS，确认是不是旧配方遗留。

## 四、放在工厂里的位置

| 用途 | 建议 | 理由 |
|---|---|---|
| 参考音频清洗（音色克隆前） | ✅ 首选 | 3–10 秒素材带 BGM/环境时，先洗干净再喂 GPT-SoVITS / IndexTTS2 |
| 旧片翻新（换 BGM / 换配音） | ✅ 可用 | 剥一版"人声近似"做对轨参考，别当成品音轨 |
| 成片质检的客观指标 | ✅ 可加 | 跑一次看"背景残留占比"，能量化混音是否把对白压死 |
| 处理我们自己 TTS 出的成片 | ❌ 别用 | 干净信号透传，没有收益，反而多一次 6.6G 显存占用 |

## 五、命令

```powershell
$py = "C:\Users\Administrator\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe"
$env:HF_ENDPOINT = "https://hf-mirror.com"

# 输入可以是 wav / mp3 / m4a / mp4（视频自动抽音轨）
& $py .\工具\清洗音频.py <输入> <输出人声.wav> --bg <背景.wav>

# 流式模式（低延迟，质量略低）
& $py .\工具\清洗音频.py <输入> <输出.wav> --mode streaming
```

脚本会打印洗前/洗后的 RMS、分频带占比、波形相关度、耗时与峰值显存，先看指标再决定要不要用这条音频。
