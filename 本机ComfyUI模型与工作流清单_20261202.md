# 本机 ComfyUI 模型与工作流功能清单

盘点时间：2026-12-02 00:45
实例：`C:\Users\Administrator\ComfyUI-Installs\ComfyUI\ComfyUI`（端口 8188，当前运行中）
模型根：`D:\ai\models`（主，Comfy Desktop 默认根）；`C:\Users\Administrator\ComfyUI-Shared\models` 为空
工作流目录：`C:\Users\Administrator\ComfyUI-Installs\ComfyUI\ComfyUI\user\default\workflows`（55 个 json）
自定义节点：`…\ComfyUI\custom_nodes`（33 个目录）

---

## 一、总览

| 目录 | 文件数 | 体积 | 说明 |
|---|---:|---:|---|
| diffusion_models | 20 | 207.6 GB | MiniMax H3 视频全家桶、Qwen Image、Flux2、音乐 DiT、抠像/超分 |
| text_encoders | 24 | 246.0 GB | H3 的 Qwen3-VL 32B、Gemma 3/4、T5、Qwen3.5、音乐文本编码器 |
| loras | 25 | 19.5 GB | H3 加速/步数适配器、Qwen 功能 LoRA、Pika Flex |
| checkpoints | 4 | 17.2 GB | ACE-Step、Stable Audio Open、YuE2、SDPose |
| vae | 26 | 17.2 GB | H3 视频/音频 VAE、ACE VAE、LTX-2.5 音视频 VAE、各类图像 VAE |
| model_patches | 1 | 2.1 GB | H3 Fun ControlNet Union |
| omnivoice | 2 | 2.3 GB | OmniVoice（Qwen3 骨架 + 8 层音频 codebook 的语音模型） |
| audio_encoders | 1 | 1.3 GB | SheetSage2（音频→乐谱/结构分析） |
| 其余（detection/upscale/embeddings/veda 等） | — | <1 GB | 人脸检测、4x 超分、负向 embedding、H3 VEDA 预览 |

合计约 **513 GB**。TTS 权重另在 `…\ComfyUI\models\breezetts2`（5.2 GB，不在 D 盘根下）。

---

## 二、音频能力：本机确实有 TTS、音乐、音效、分离、分析

### 2.1 语音合成 TTS（可做角色配音与音色克隆）

| 模型/组件 | 路径 | 体积 | 能力 |
|---|---|---:|---|
| **Breeze-TTS-2**（int8 hybrid） | `…\ComfyUI\models\breezetts2\drbaph_Breeze-TTS-2-comfyui\Breeze-TTS-2-int8-hybrid.safetensors` | 4.64 GB | 零样本音色克隆 / 声音设计 / 多说话人；节点 `BreezeTTS2VoiceClone`（参考音频 + 参考文本 + cfg + temperature + top_k）、`BreezeTTS2VoiceDesign`、`BreezeTTS2VoiceDirection`、`BreezeTTS2MultiSpeaker`、`BreezeTTS2Speaker` |
| Breeze 音频 tokenizer | 同目录 `audio_tokenizer\model.safetensors` | 651 MB | 声码器/编解码，配对上面主模型 |
| **OmniVoice** | `D:\ai\models\omnivoice\model.safetensors` + `config.json` | 2.34 GB | Qwen3-1B 级语音 LLM，8 路音频 codebook（8/8/6/6/4/4/2/2），典型用于语音克隆/多语种 TTS |
| 云侧 TTS 节点（需 API Key） | 节点库 | — | `ElevenLabsInstantVoiceClone`、`FishAudioTextToSpeech`、`HeyGenVoiceClone…`、`ByteDanceSeedAudio`，本机未配 key 时不可用 |

Breeze-TTS-2 的两个关键点：**音色由参考音频决定**（clone），**风格/情绪由文本内嵌事件与 direction 节点决定**，同一个参考 + 同一 seed 下音色稳定，这正是解决"跨镜换嗓音"的抓手。

### 2.2 音乐生成（当前按你的口径"禁止背景音乐"，仅备查）

| 模型 | 路径 | 体积 | 能力 |
|---|---|---:|---|
| **MiniMax Music 3 DiT** | `diffusion_models\minimax_music3_dit_fp16.safetensors` | 4.69 GB | 文生音乐/歌曲，配套 `minimax_music3_text_encoder_pruned_int8_convrot`（8.77 GB）、`minimax_music3_dav`（207 MB）、节点 `ComfyCloudMiniMaxMusic3TextToAudioNode`、`MiniMaxMusic3TextEncode` |
| **ACE-Step v1.5 turbo** | `diffusion_models\acestep_v1.5_turbo.safetensors` | 4.57 GB | 文生音乐/续写/重绘/翻唱，配套 `qwen_4b_ace15` / `qwen_0.6b_ace15` 文本编码器、`ace_1.5_vae`；节点族 `ACEStep15*`（语义提取、音乐控制、Lego/Repaint/Extend Guider） |
| **ACE-Step v1 3.5B** | `checkpoints\ace_step_v1_3.5b.safetensors` | 7.34 GB | 老版一体化 checkpoint |
| **Stable Audio Open 1.0** | `checkpoints\stable-audio-open-1.0.safetensors` | 4.63 GB | 文生音频：**音效（SFX）**与环境声、短音乐；节点 `ConditioningStableAudio`、`EmptyLatentAudio` |
| **YuE2 3B** | `checkpoints\yue2_3b_int8_convrot.safetensors` | 3.78 GB | 中文歌曲生成/翻唱，节点 `YuE2GenerateMusic`、`YuE2GenerateABC`、`EmptyYuE2LatentAudio` |
| 其他 | — | — | `SoniloMusic15`、`SoniloTextToMusic`、`SoniloVideoToMusic`、`PikaMusicNode`、`PikaSoundtrackNode`（云/插件节点） |

### 2.3 音效（SFX）与环境声

- **Stable Audio Open 1.0** 是本机唯一现成的"音效/环境声"底模（文生音频，可出脚步、碗盘、门轴、雨声一类短片段），配套 `ConditioningStableAudio` + `VAEDecodeAudio`。
- ACE-Step 1.5 也能出短音效，但它是音乐向（节拍/结构控制强），音效不是主用途。
- H3 自身的 `overall_soundscape` 仍是最省事的镜内音效来源；若要"可复用音效库"，才走 Stable Audio。

### 2.4 音频分析、分离、修复（一致性质检的关键工具）

| 模型/节点 | 路径 | 能力 |
|---|---|---|
| **MelBandRoformer fp32** | `diffusion_models\MelBandRoformer_fp32.safetensors` (871 MB) | 人声/伴奏/背景分离（SDR 级），用于把对白 stem 与音效 stem 拆开 |
| **SheetSage2 bf16** | `audio_encoders\sheetsage2_bf16.safetensors` (1.32 GB) | 音频→乐谱/结构分析，节点 `SheetSage2AudioToABC`；可做"这条是不是音乐"的客观判别 |
| 分离节点 | `audio-separation-nodes-comfyui`、`ComfyUI-Inworld-Voice-Isolation` | `AudioSeparation`、`AudioSeparatorSimple`、`InworldVoiceIsolate`、`ElevenLabsAudioIsolation`（云） |
| 音频处理 | `soundflow`、`1hewNodes`、VHS | 裁剪/拼接/淡入淡出/压缩/EQ/变调/变速/响度归一：`SoundFlow_Mixer`、`SoundFlow_DuckCompressor`、`AudioVolumeNormalization`、`AudioTimeStretch`、`AudioSpeedShift` |
| H3 音频节点 | `minimax-h3-audio-T8` | 一整套 `MiniMaxH3Audio*T8`：音频条件、音画 latent 分离、音头/音尾审计、声画时钟、Speaker 路由审计、Voice Library 存取 |

### 2.5 音视频联合与对口型（H3 原生）

| 模型/能力 | 路径 | 说明 |
|---|---|---|
| H3 视频 VAE | `vae\minimax_h3_video_vae_int8_convrot` / `fp16` | 视频 latent 编解码 |
| **H3 音频 VAE** | `vae\minimax_h3_audio_vae_fp32.safetensors` (577 MB) | 把音频编进 H3 的 AV latent，原生出声/对口型的基础 |
| LTX-2.5 音频 VAE | `vae\ltx-2.5-audio-vae-bf16.safetensors` (348 MB) | LTX 音视频同生成链路 |
| H3 VEDA 预览 | `veda\minimax_h3_r2va_veda_preview_fp8.safetensors` | VEDA 稀疏注意力预览 |

---

## 三、视频与图像模型（与音频链路相关，简列）

**视频（H3 家族，均在 `diffusion_models`）**
- `minimax_h3_fl2va_pruned_int8_convrot`（20.0 GB，本项目预览/正式主力）
- `minimax_h3_fl2va_int8_convrot`（32.5 GB，未剪枝）
- `minimax_h3_ref2va_pruned_int8_convrot`（20.0 GB，多角色 Ref2VA）
- `Minimax-h3_Singularity_ref2va_v2_int8`（32.4 GB，第三方融合版）
- `minimax_h3_image_pruned_int8_convrot`（20.0 GB，图生视频）
- `minimax_h3_fl2va_pruned_fp8_scaled`（20.0 GB，fp8 备选）
- 加速件：`pi_h3_2step_dwd_adapter` / `pi_h3_4step_dwd_adapter`（各 2.09 GB）、`minimax_h3_fl2v_turbo_8step`、`minimax_h3_ref2v_turbo_4step`、`pika_h3_flex_fl2va/ref2va`、`lightx2v_turbo_4step`
- ControlNet：`minimax_h3_fun_controlnet_union_pruned_int8_convrot`（2.19 GB）
- LTX-2.5：`ltx-2.5-video-vae-bf16` + `gemma4-12b-with-proj-ltx-2.5`，工作流 `video_ltx2_5_*`

**图像（首帧链路）**
- `qwen_image_2.1_int8_convrot` / `qwen_image_2.1_turbo_int8_convrot`（各 6.9 GB）+ `qwen3vl_8b_int8_convrot`（8.9 GB）+ `qwen_image_2.1_vae_bf16`
- `qwen_image_edit_2511_int8_convrot`（19.5 GB）+ Lightning 4step LoRA
- `flux-2-klein-9b-fp8`（9.0 GB）+ `mistral_3_small_flux2_bf16`（33.9 GB，文本编码）+ `flux2-vae`
- `z_image_turbo_bf16`（11.7 GB）
- 超分/修复：`seedvr2_3b_int8_convrot`（3.3 GB）、`4x-ClearRealityV1_Soft_v1`

---

## 四、工作流清单（按功能）

### 4.1 音频工作流（本机现成可跑）

| 工作流 | 功能 | 关键节点 | 适用 |
|---|---|---|---|
| `Breeze-TTS2 声音设计.json` | 纯 TTS：文字→语音，用"声音设计"生成音色（不依赖参考音频） | `BreezeTTS2LoadModel` → `BreezeTTS2VoiceDesign` → `SaveAudioMP3` / `PreviewAudio` | 给 8 个角色**批量设计初版音色**，产出参考音 |
| `audio_minimax_music_3.json` | 文生音乐（MiniMax Music 3） | `ComfyCloudMiniMaxMusic3TextToAudioNode`（子图）+ `SaveAudioAdvanced` | 需要 BGM/歌曲时（当前口径禁） |
| `audio_yue2_text2music.json` | 文生中文歌曲（YuE2） | `YuE2*`（子图）+ `SaveAudioAdvanced` | 主题曲/插曲（当前口径禁） |
| `audio_yue2_music_cover.json` | 歌曲翻唱/改词（YuE2 + SheetSage2） | `LoadAudio` + `YuE2*` + `SheetSage2AudioToABC` | 已有旋律改词重唱 |

**音效现状：没有现成的音效工作流**。Stable Audio Open 的节点（`ConditioningStableAudio`、`EmptyLatentAudio`、`VAEDecodeAudio`）都在，但没打包成 json；要做"音效库"需要新建一张 workflow（10 分钟内可搭）。

### 4.2 对口型 / 音频驱动（配音一致性的执行端）

| 工作流 | 功能 | 关键节点 | 备注 |
|---|---|---|---|
| `MiniMax_H3_LipSync_piH3_DWD_4step.json` | **音频驱动口型**：给首帧图 + 配音 wav，重渲染出口型对齐的 768p 片段 | `VRGDG_MiniMaxH3AudioDrive` + `MiniMaxH3ReferenceToVideo` + pi-Flow 4 步 + DWD 解码；`LoadAudio`、`SoundFlow_GetLength` | 24 节点，最干净的一条；本机首选 |
| `MiniMax+H3+-+视频对口型极速版.json` | 已有视频 + 音频 → 只改嘴部（MediaPipe 人脸遮罩局部重绘） | `MediaPipeFaceLandmarker`、`MediaPipeFaceMask`、`SetLatentNoiseMask`、`LTXVConcatAVLatent`、`VAEEncodeAudio` | 59 节点，适合"画面已定稿、只修口型" |
| `Minimax+H3+数字人+-+音频驱动生视频.json` | 数字人：图 + 音频 → 说话视频（T8 音频条件） | `MiniMaxH3AudioConditioningT8`、`MiniMaxH3DualClockSamplerT8`、`MiniMaxH3AVDecodeT8` | 21 节点，T8 套件版 |
| `Minimax+H3+bot+piH3-DWD2.json` / `+Pika6.json` | 音频驱动 + 加速（piH3 4 步 / Pika6 6 步） | `AudioCrop` + `VRGDG_MiniMaxH3AudioDrive` + 对应加速链 | 产物带 S32 音频，适合长台词 |
| `minimaxh3+Pika极速音频驱动数字人音乐MV（单采singv2模型）.json` | 唱歌/MV 对口型 | Pika + singv2 | 歌曲类 |
| `Minimax+H3+动作迁移.json`、`MiniMaxH3动作迁移…舞蹈复刻.json` | 动作/舞蹈迁移（音频可选） | — | 非对白类 |

### 4.3 视频生成（短剧生产链）

| 工作流 | 功能 | 规格 |
|---|---|---|
| `短剧_预览_piH3_2步_480p.json` | 本项目预览档 | 480×864，2 步 piH3 + DWD，约 66 s/镜 |
| `短剧_生产_piH3_4步_768p.json` | 本项目正式档 | 768×1376，4 步，约 140 s/镜 |
| `短剧_多角色_Ref2VA4步_608p.json` | 多角色锁脸 | Ref2VA 608×1088 |
| `短剧_衔接_首尾帧4步_480p.json` | 上下镜过渡 | FLF 480×864 |
| `短剧_生产_lightx2v4步_768p.json` | 冷调备选正式档 | lightx2v 768p |
| `H3_Production_Native_20step.json` | 20 步原生画质上限 | 慢，仅关键镜 |
| `Video_pika_h3_flex_*`、`pika_h3_flex_*_production/preview` | Pika Flex 加速链 | T2V/FL2VA/Ref2VA |
| `video_minimax_h3_i2v / t2v / r2v / multiframe_reference` | H3 官方四类入口 | 图生/文生/参考/多帧 |
| `MINIMAX-H3工作流合集_多流程整合版.json`、`▶▷MiniMaxH3-加速视频流整合.json` | 合集/整合 | 含 T2V、I2V、Ref2VA、动作迁移 |
| `MiniMaxH3+Image+角色设定图编辑器标准版.json`、`h3-character-sheet-designer` | 角色定型稿/四视图 | 配合首帧 |
| `video_ltx2_5_t2v/i2v/flf2v` | LTX-2.5 音视频同生成 | 备选画风 |
| `（实验性）Minimax H3全能参考 二采工作流`、`MV_6镜头_H3参考生视频` | 二采/多镜 MV | 实验 |

### 4.4 图像工作流

| 工作流 | 功能 |
|---|---|
| `image_qwen_image_2_1_t2i.json` / `image_qwen_image_2_1_image_edit.json` / `image_qwen_image_2_1_turbo_t2i.json` | Qwen Image 2.1 文生图 / 改图 / 加速（本项目首帧） |
| `Qwen2.1-Turbo-生图 / 改图 / 括图` | Qwen 2.1 Turbo 三件套（含扩图） |
| `image_flux2_klein_image_edit_9b_base/distilled`、`image_flux2_klein_image_edit_4b_distilled`、`image_flux2_text_to_image_9b` | Flux2 Klein 改图/文生图 |
| `image_z_image_turbo.json` | Z-Image Turbo 快速出图 |
| `image_minimax_h3_image_t2i/edit.json` | H3 图像模型 |
| `中文海报生成.json` | 中文海报排版生成 |
| `utility_seedvr2_3b_int8_upscale_video.json` | SeedVR2 视频超分 |
| `template_qwen_multiangle.app.json` | 多角度模板 |

---

## 五、自定义节点（音频相关重点）

- `ComfyUI-Breeze-TTS-2` —— TTS 克隆/设计/方向/多说话人（本机唯一本地 TTS 落点）
- `audio-separation-nodes-comfyui` —— 人声/伴奏分离（配 MelBandRoformer）
- `ComfyUI-Inworld-Voice-Isolation` —— 人声隔离
- `minimax-h3-audio-T8` —— H3 音频条件/音画时钟/音尾审计/Voice Library
- `soundflow` —— 音频拼接、压缩、EQ、混音、变调
- `ComfyUI-MiniMaxH3_Director`、`ComfyUI-MiniMax-H3-Turbo`、`comfyui-piflow`、`TE-Speed-MiniMaxH3` —— H3 加速与调度
- `ComfyUI-QwenVL` —— Qwen 视觉/文本编码
- `ComfyUI-LayerStyle`、`comfyui-kjnodes`、`rgthree-comfy`、`comfyui-videohelpersuite` —— 图像/视频通用件
- `h3-character-sheet-designer` —— 角色四视图/定型稿
- 其余：`ComfyUI-GGUF`（GGUF 加载）、`ComfyUI_UniBlockSwap`（显存换页）、`ComfyUI-ReservedVRAM`、`comfyui_memory_cleanup`、`ComfyUI-1hewNodes`（音频时长/保存）、`Goohaitools-comfyui`、`derfuu_comfyui_moddednodes`、`ComfyUI-Jjk-Nodes`、`comfyui-easy-use`、`comfyui-logicutils`、`comfyui_ryanonyheinside`、`comfyui-vrgamedevgirl`、`comfyui-easy-use`

---

## 六、对白配音一致性：业内怎么做 + 本机怎么落

### 6.1 业内主流的两条路线

**路线 A：配音先行 + 对口型（AI 短剧的事实标准）**

1. **音色资产化**：每个角色先定一条 10–30 秒干净参考音（单人、无音乐、普通话、口气中性），存成 voice profile。TTS 走零样本克隆（CosyVoice2/3、F5-TTS、IndexTTS2、GPT-SoVITS、Fish Audio、ElevenLabs、火山/ MiniMax 语音），固定 `voice_id + 参考音 + seed + 语速/情绪参数`。
2. **先出哑片**：画面阶段不让模型出声，只出"人在说话但不发声"的镜头（口型微动或中性口型）。
3. **整集配音一次成型**：按行切句合成，句间留 0.15–0.25 s，用 atempo ≤1.15 对齐到镜长；全片统一 loudnorm −16 LUFS、统一房间混响、按景别调距离感。
4. **对口型**：用 LatentSync 1.6 / Wav2Lip / VideoRetalking / Sync.so / Kling LipSync / H3 AudioDrive 把口型驱动到这条配音轨。这样音色跨镜恒定，口型天然对得上。
5. **一致性抽检**：每集抽 10–20% 镜头做 speaker embedding 相似度（ECAPA-TDNN/WavLM，cos > 0.75）与 F0 中位数、语速 cps 复核，不合格只重跑该镜。

**路线 B：原生音视频模型直接出声（本项目现状）**

- 优点：口型、气息、环境声一次成型，最自然、最省人力。
- 缺点：**每条镜头独立采样，音色/语速/口音会漂**。能做的一致性手段只有：把角色音色写死成固定描述词、固定 seed、一镜一句、事后抽检 + 重跑；控制力弱于路线 A。

### 6.2 给本项目的建议（按现成模型即可落地）

**推荐：混合路线 —— H3 出声定稿，配音轨做"一致性母版"，只对漂移镜做对口型替换。**

1. **建 8 人音色库**：用 `Breeze-TTS2 声音设计` 先给苏念念、顾北辰、顾夫人、顾老爷子、苏母、苏强、王姨、小美各生成 3 版试听，选 1 版，再用 `BreezeTTS2VoiceClone` 反推 20–30 秒参考音，存 `资产\声音\<角色>\reference.wav + reference.txt`。
2. **对白轨独立**：每镜台词用固定参考音 + 固定 seed 生成 wav，落 `产出\配音轨\<EP>\<镜>.wav`；同一角色全剧同一参考、同一 temperature。
3. **口型替换**：对"音色漂移超标"或"原生口型对不上"的镜，走 `MiniMax_H3_LipSync_piH3_DWD_4step`（首帧 + 配音 wav → 768p 口型对齐片段）。画面其余镜头保留 H3 原生音轨，两者混用不冲突。
4. **音效/环境**：镜内声场继续用 H3 `overall_soundscape`；需要可复用音效库时，用 Stable Audio Open 新建一张 SFX workflow（脚步/碗盘/门/雨/街道），按 2–6 秒片段出，统一 −18 LUFS 入库。
5. **质检闭环**：每集跑 ASR 回读（台词是否准确）、`AudioVolumeNormalization` 统一响度、MelBandRoformer 分离后确认对白 stem 无 BGM（当前"禁背景音乐"口径正好用分离结果证明）、抽样 speaker 相似度。
6. **禁止项**：`non_diegetic_music` 继续固定 `N/A`，音乐工作流（Music3/YuE2/ACE）只备案不启用。

**成本参考（本机实测口径）**：H3 预览 66 s/镜、正式 140 s/镜；对口型 4 步 768p 与正式档同量级（约 2–3 分钟/镜）。若一集 14 镜里 4 镜需要换口型，一集约多 10–12 分钟。全剧 256 镜里预计 20–30% 需要换，属于可接受的一次性投入。
