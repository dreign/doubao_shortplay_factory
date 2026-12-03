# 豆包短剧工厂

本地全链路 AI 竖屏短剧生产线：首帧图 → 视频 → 配音 → 口型对齐 → 拼片 → 响度 → 质检，全部跑在本机 ComfyUI 上，用一套网页控制台串起来。

当前项目：`project1`《闪婚后，霸总说我是他的命》，18 集 / 254 镜 / 9:16 / 24fps。
**方案版本：`2026.12.02.1`**（唯一真源是 `方案注册表.json` 的 `meta.version`，方案有改动就递增；同日多次改动写 `YYYY.MM.DD.N`）

---

## 一、生成链路

```
剧本/分镜表 (plan: "P02/F02")
   │
   ├─ 1. 首帧图   Qwen Image 2.1（本地 ComfyUI，768×1344）
   │
   ├─ 2. 视频     MiniMax H3（预览档 480×864 / 正式档 608×1088~768×1376）
   │
   ├─ 3. 配音     Breeze-TTS-2 本地音色库（10 个角色，固定 seed 保一致）
   │
   ├─ 4. 口型     MiniMax H3 Ref2VA 音频驱动（只替换口型，不重画画面）
   │
   ├─ 5. 拼片     ffmpeg 串镜 + 两遍 loudnorm（-16 LUFS）
   │
   └─ 6. 质检     音轨 ASR 回读 / 帧间差 / 时长对齐
```

两条视频路线是硬约定：

- **预览档 P**：最小分辨率、最快出片，只用来定节奏 / 口型 / 构图
- **正式档 F**：720P 级画质与速度均衡，用于可交付版本

分镜表每一镜用 `plan` 字段关联方案编号，如 `"P02/F02"`，斜杠前预览、斜杠后正式。

---

## 二、硬件基线

| 项 | 值 |
| --- | --- |
| CPU | Intel Core Ultra 9 275HX（24 线程） |
| 内存 | 63.46 GB |
| 显卡 | NVIDIA GeForce RTX 5080 Laptop GPU，15.89 GB 显存，驱动 621.24 |
| 系统 | Windows 11 |
| ComfyUI | 0.47.0（前端 1.59.15，独立部署 local-desktop2-standalone） |
| PyTorch | 2.12.1+cu130 ／ Python 3.13.12 |

> 单卡 16 GB 的硬约束：H3 视频模型与 Breeze-TTS 不能同时驻留，提交重活前会调 ComfyUI `/free` 卸模型。控制台「系统信息」页会把当前可用显存标出来，低于 4 GB 提醒先卸。

---

## 三、视频方案（12 档）

### 预览档 P

| 方案 | 用途 | 画幅 | 步数 | 模式 | 主模型 | 估时/镜 |
| --- | --- | --- | --- | --- | --- | --- |
| P01 | 对话·单人（主力） | 480×864 | 2 | fl2va | h3_fl2va_pruned_int8 | 67s |
| P02 | 对话·双人同框 | 480×864 | 4 | ref2va | h3_ref2va_pruned_int8 | 100s |
| P03 | 群戏·三人以上 | 608×1088 | 4 | ref2va | h3_ref2va_pruned_int8 | 128s |
| P04 | 空镜·环境·道具特写 | 480×864 | 2 | fl2va | h3_fl2va_pruned_int8 | 67s |
| P05 | 衔接·上下镜过渡 | 480×864 | 4 | flf | h3_fl2va_pruned_int8 | 120s |
| P06 | 动作·运镜（需保身份） | 480×864 | 4 | ref2va | h3_ref2va_pruned_int8 | 100s |

### 正式档 F

| 方案 | 用途 | 画幅 | 步数 | 模式 | 主模型 | 估时/镜 |
| --- | --- | --- | --- | --- | --- | --- |
| F01 | 对话·单人（正式主力） | 768×1376 | 4 | fl2va | h3_fl2va_pruned_int8 | 140s |
| F02 | 对话·双人同框（正式） | 608×1088 | 4 | ref2va | h3_ref2va_pruned_int8 | 128s |
| F03 | 群戏·三人以上（正式） | 608×1088 | 4 | ref2va | h3_ref2va_pruned_int8 | 128s |
| F04 | 空镜·环境·道具（正式） | 768×1376 | 4 | fl2va | h3_fl2va_pruned_int8 | 140s |
| F05 | 衔接·过渡（正式） | 480×864 | 4 | flf | h3_fl2va_pruned_int8 | 120s |
| F06 | 高光特写·关键镜重打 | 608×1056 | 16 | fl2va | h3_fl2va_pruned_int8 | 390s |

实测外推：E01 正式整集 12 镜零失败，41.6 min 渲染 + 语速校准 ≈ 42.5 min；全剧正式 ≈ 8.7 h。全剧预览 18 集 254 镜 1096.7 s（18.28 min），480×864，184.8 MB。

---

## 四、图像方案（首帧）

本地 ComfyUI + **Qwen Image 2.1**，输出 768×1344 竖屏。

| 项 | 值 |
| --- | --- |
| UNET | `qwen_image_2.1_int8_convrot.safetensors` |
| 文本编码 | `qwen3vl_8b_int8_convrot.safetensors` |
| VAE | `qwen_image_2.1_vae_bf16.safetensors` |
| 采样 | `SamplerCustomAdvanced` + `ManualSigmas` 9 步，euler，cfg 1.0 |
| sigmas | `1.0, 0.978453, 0.954180, 0.926626, 0.895080, 0.845148, 0.704534, 0.414568, 0.150000, 0` |
| 参考图 | 最多 6 张，每张过 `ImageScaleToTotalPixels`（1MP / 32 步 / lanczos） |
| 超时 | 15 分钟/张 |
| 负面词 | 文字, 字幕, 水印, logo, 变形, 多手, 多指, 塑料感, 过度磨皮 |

**关键坑**：文本编码器必须用 `qwen3vl_8b_int8_convrot`，换成 `qwen3.5_9b_..._pe_i2i` 会出糊成一团的废图（`frame_engine.py` 顶部已注明）。

---

## 五、配音方案

**Breeze-TTS-2 本地音色库**（`int8 hybrid`，dtype auto，device cuda），两个节点分工：

- `BreezeTTS2VoiceDesign` —— 按中文音色描述设计初版音色
- `BreezeTTS2VoiceClone` —— 用选定候选音做参考音克隆

每个角色固定 seed，保证同一角色每次重跑音色一致；默认 seed `20261202`，角色各自 1201–1210。音色定义在 `声音设定.json`，10 个角色：苏念念、顾北辰、小美、顾夫人、苏母、王姨、顾老爷子、苏强、司机、旁白。

| 项 | 值 |
| --- | --- |
| 语速口径 | 目标 6 字/秒，单句 ≤ 5 秒，atempo 上限 1.45 |
| 响度 | 两遍 loudnorm：I −16.0 LUFS / TP −1.5 dB / LRA 9.0（±0.7 内不重编码） |
| 音频策略 | 对白 allow · 音效 allow · 背景音乐 none |

### 口型对齐

`MiniMax H3 Ref2VA` 音频驱动，只替换口型、不重画画面：

| 项 | 值 |
| --- | --- |
| UNET | `minimax_h3_fl2va_pruned_int8_convrot.safetensors` |
| 文本编码 | `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` |
| 适配器 | `pi_h3_4step_dwd_adapter_int8_convrot.safetensors`（strength 1.0） |
| sigma shift | 视频 12 / 音频 3 |
| 步数 | 2 步，max_raw_t 0.93 |
| 稀疏注意力 | `sol-attn`，稠密块 0/1，min_tokens 12288 |
| 分辨率 | 预览 0.4 MP / 正式 1.05 MP |

---

## 六、主要依赖模型（15 个，合计 115.1 GB）

模型库根目录：`D:\ai\models`（另加 ComfyUI 自带 models 与 extra_model_paths）。

| 模型 | 用于 | 大小 |
| --- | --- | --- |
| `qwen_image_2.1_int8_convrot` | 首帧 UNET | 6.76 GB |
| `qwen3vl_8b_int8_convrot` | 首帧文本编码 | 8.71 GB |
| `qwen_image_2.1_vae_bf16` | 首帧 VAE | 0.63 GB |
| `minimax_h3_fl2va_pruned_int8_convrot` | 视频 fl2va / 口型 | 19.53 GB |
| `minimax_h3_ref2va_pruned_int8_convrot` | 视频 ref2va | 19.53 GB |
| `qwen3vl_32b_minimax_h3_int8_convrot` | 视频文本编码 | 25.28 GB |
| `qwen3vl_32b_minimax_h3_nvfp4_awq` | 视频/口型文本编码 | 14.61 GB |
| `minimax_h3_video_vae_int8_convrot` | 视频 VAE | 2.62 GB |
| `minimax_h3_video_vae_fp16` | 口型 VAE | 4.85 GB |
| `minimax_h3_audio_vae_fp32` | 口型音频 VAE | 0.56 GB |
| `minimax_h3_fl2v_lightx2v_turbo_4step` | 加速 LoRA | 1.82 GB |
| `minimax_h3_fl2v_turbo_8step_v1.0` | 加速 LoRA | 1.82 GB |
| `minimax_h3_ref2v_turbo_4step` | 加速 LoRA | 1.82 GB |
| `pi_h3_4step_dwd_adapter_int8_convrot` | 口型适配器 | 2.04 GB |
| `Breeze-TTS-2-int8-hybrid` | 配音 | 4.53 GB |

---

## 七、控制台

```bat
启动豆包短剧工厂.bat        :: 起 serve.py 并打开 http://127.0.0.1:8901
```

- 左侧：项目 / 18 集分集列表
- 中间：本集流程（剧本 → 资产 → 首帧 → 预览 → 审片 → 正式 → 配音 → 成片 → 质检 → 交付）+ 镜头卡
- 右栏：作业中心 / ComfyUI 队列 / 实时日志 / 整剧进度
- 右上角 **系统信息**：电脑、ComfyUI、图像方案、视频 12 档、配音与口型方案、15 个依赖模型，一页看全，顶上带方案版本号

`GET /api/sysinfo` 是同一份数据的接口版，采集约 0.1 s：硬件走注册表/`shutdown` 系统调用，ComfyUI 走 `/system_stats`，首帧参数直接 import `frame_engine` 读常量，口型参数从 `dub_engine` 源码正则取，视频档位读 `方案注册表.json`。

---

## 八、目录

```
豆包短剧工厂/
├─ serve.py            控制台服务与全部 HTTP 接口
├─ worker.py           渲染/拼片/质检执行器（plan_recipe、do_pace）
├─ frame_engine.py     首帧生成（Qwen Image 2.1）
├─ dub_engine.py       配音 + 口型（Breeze-TTS-2 / H3 Ref2VA）
├─ sysinfo.py          系统信息采集
├─ scheme_lint.py      方案校验/回填（分镜 plan 字段）
├─ 方案注册表.json      12 方案 + cast_rules + meta.version
├─ recipes.json        各档位实测参数
├─ 声音设定.json        10 角色音色/seed/描述
├─ index.html          控制台前端（单文件）
└─ projects/project1/  剧本 / 项目设定 / 状态 / 资产索引 / 镜头提示词
```

媒体（`产出/`、`镜头/首帧/`、`资产` 图片、`*.wav/mp4/png`）与运行日志一律不入库，`.gitignore` 已覆盖。

---

## 九、已知坑

- 双人镜走 `fl2va` 必被重算成单人特写（E01_S05 两次复现）→ 双人必须用 `ref2va`
- `multi` 档喂了双人参考也不保证同框（E01_S10 仍只出一人）
- 导演台对话镜会烧镜面乱码
- `do_pace`（语速校准）备份路径曾不分档位，正式档命中预览档 480×864 备份，把 768×1376 正式片覆盖成预览尺寸 → 已改为 `备份/语速校准/{preview|final}/{EP}` 并加尺寸闸
- 作业提交是 `POST /api/action`，作业操作是 `POST /api/job`；`/api/schemes` 改动后必须重启 serve 才生效

---

## 十、推送到 GitHub

仓库已 `git init -b main` 并完成首次提交（299 个文件，0.82 MB，媒体与日志全部忽略）。本机没有 `gh` CLI，remote 需要手动接上：

```bat
:: 1) HTTPS
git remote add origin https://github.com/<用户名>/<仓库名>.git
git push -u origin main

:: 2) SSH
git remote add origin git@github.com:<用户名>/<仓库名>.git
git push -u origin main
```

认证：HTTPS 用 Personal Access Token（需 `repo` 权限）当密码；SSH 需先把公钥加到 GitHub 账号。

方案版本号有变动时，先改 `方案注册表.json` 的 `meta.version`，再 `git add -A && git commit -m "chore: 方案 v<新版本号> …"`，系统信息页会自动跟着变。
