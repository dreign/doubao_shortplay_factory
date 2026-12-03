# 05 · MiniMax H3 提示词白皮书

> 把散在各处的 H3 写法、官方规范、项目里踩出来的规则，收成一本能直接抄的手册。
> 适用：写 motion、调表演、做新镜头、审别人写好的提示词。

---

## 1. 先说模型特性（决定了后面所有规则）

H3 是**音视频同生成**模型：一次前向同时出画面、对白、环境声。所以提示词不是"描述画面"，是**给一个剧组下指令**——谁、在哪、说什么、镜头怎么动、有没有音乐。

四条特性直接决定写法：

1. **它真的会念台词**，所以台词要包在 `<d>` 里并标语言；否则会被当成画面描述。
2. **它会自己加字幕**，尤其"特写 + 说话"的镜，所以每次都要显式写"不要字幕"。
3. **它喜欢把模糊描述渲染成中景**——"wide shot" 这类词经常被理解成"看到人"而不是"看得很远"。
4. **每镜独立采样**，音色和语速会跨镜漂，所以要固定说话人 ID 与音色描述。

## 2. 硬规格（写错直接报错或画面错）

| 项 | 值 | 说明 |
|---|---|---|
| 帧数 | **17k + 5** | 73 / 107 / 124 / 141 / 158 / 175 / 192 |
| 对应时长 | 3.0 / 4.5 / 5.2 / 5.9 / 6.6 / 7.3 / 8.0 秒 | 24 fps |
| 单镜上限 | 192 帧 | 超了爆显存（16 GB 卡） |
| 分辨率 | 宽高均为 32 的倍数 | 608×1056、512×896、768×1376 都合规 |
| 画幅 | 与首帧一致 | 不一致时首帧被拉伸、末帧被裁 |
| 采样器 | `res_multistep` + `simple` | 别换 |
| Sigma Shift | 视频 10 / 音频 3 | 默认值最稳 |
| 模式 | `fl2va` 与 `ref2va` 不混用 | 底模不同 |

> 单镜超过 8 秒不是"调大参数"能解决的，**必须拆镜**。这是本项目切镜规则的物理来源。

## 3. 提示词骨架（四段，缺一段就出问题）

```
【第 1 段】首行：对齐指令（固定原文，一字不改）
For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.

【第 2 段】integrated_multimodal_description：画面 + 表演 + 台词
  [Shot 1] 风格与画幅声明
  → 运镜
  → Scene：场景与光
  → Wardrobe and identity：人物与服装锁定
  → Continuity：与上一镜的连戏
  → 台词（有台词时）或 静默声明（无台词时）

【第 3 段】overall_soundscape：环境物理声
【第 4 段】non_diegetic_music：配乐（本项目固定 N/A）
```

### 3.1 第 1 段：对齐指令

固定原文，一个字都不要改，后面跟一个空行。这行告诉模型"首帧是绝对锚点"。

### 3.2 第 2 段的内部顺序（不能乱）

```text
[Shot 1] Live-action, cinematic, 9:16 vertical. Set in a fictional Ming-style
Chinese imperial era, Han Chinese only. Wardrobe, props and set dressing follow
the reference images, never this sentence.        ← 风格声明（每镜相同）

Fast push-in.                                     ← 运镜（类型+幅度+速度）

Scene: the stone gate of the imperial examination hall, with a notice board,
a queue of waiting candidates and bare winter trees beyond, with the same set,
materials and light as the previous shot.         ← 场景锚

Wardrobe and identity: every on-screen character keeps the exact face, hair,
outfit, accessories and prop appearance of <Picture 1> and the previous shot;
no costume change, no added coat or layers, no swapped actor, no extra people.
                                                  ← 服装与身份锁定

Continuity: same location, light and wardrobe as the previous shot; positions
and props carried over (Chen Zhibai).             ← 连戏

（台词段 或 静默段）
```

**为什么这个顺序**：风格先定调，运镜定机位，场景定空间，服装定人，连戏定接点，台词定表演。顺序错了，模型会把服装当场景、把台词当描述。

### 3.3 有台词时

```text
At 0.50 seconds, a lean Chinese man in his early twenties, a poor scholar, with
a clear, low, tightly controlled voice (S1) speaks, quiet and deliberate, short
clipped phrases, almost flat, never raised, and says: <d>[Chinese] 谁塞的？</d>

Then at 1.18 seconds, the same speaker (S1) continues, quiet and deliberate,
short clipped phrases, almost flat, never raised, and says:
<d>[Chinese] 手这么快，是练过的。</d>

Every line is delivered back to back at a natural conversational pace — slightly
brisk, syllables tight, almost no pause between sentences; never a slow drawl,
never a broadcast announcer cadence, never padding each syllable.
```

四个要点：

1. **`(S1)` 说话人 ID 全程固定**。同一镜第二句用 `the same speaker (S1) continues`。
2. **首次出场给画像**：年龄 + 性别 + 身份 + 音色 + 语速 + 情绪。
3. **逐句给起念时间**：`At 0.50 seconds` / `Then at 1.18 seconds`，按标点切句。
4. **单句 ≤ 5 秒**，末句前留气口，整段不能顶满镜长。

### 3.4 无台词时（这段最容易漏）

```text
This is a silent shot: there is no dialogue and nobody speaks. No voice, no
whisper, no mumble, no breathy vocalization and no sigh; only ambient room tone.
Every on-screen character keeps their mouth still and does not move their lips.
There is no spoken audio anywhere in this shot — not on screen, not off screen,
not in the background.
```

不写这段，模型会自己"编"一句人声——这是本项目无台词镜最常见的返工原因。

### 3.5 第 3、4 段

```text
overall_soundscape: Quiet stone courtyard, faint cloth rustle, distant coughs
from the queue. No music.

non_diegetic_music: N/A
```

`overall_soundscape` 只写**画面内真实的物理声**（脚步、布料、风、碗碟），不写情绪词。
`non_diegetic_music` 本项目固定 `N/A`（禁 BGM 口径）。

### 3.6 每次都要挂的尾部负向

```text
No subtitles, captions, lower-thirds or on-screen text of any kind; never draw
any text into the frame. No signage, no watermark, no logo. Sound is diegetic
only: whatever the scene contains, nothing else. There is no background music,
no score and no soundtrack anywhere in this video; no instrument plays under
the scene.
```

这段是全局兜底，**每镜都挂**，不要省。

## 4. 四类常见错误

| 错误 | 表现 | 改法 |
|---|---|---|
| 台词没包 `<d>` | 模型把台词当画面内容，画里出现文字 | 一律 `<d>[Chinese] …</d>` |
| 一句太多字 | 话没说完画面就结束 | 按 4–5 字/秒估算，超了拆镜 |
| 运镜堆三个 | 动作糊成一团 | 每镜 1–2 个运镜词，多了删 |
| 描述服装细节 | 与参考图冲突，人物变形 | 服装交给参考图，正文只写"跟随参考图" |

## 5. 运镜词表

只用官方词，每个都带类型 + 幅度 + 速度：

| 类别 | 词 | 用法 |
|---|---|---|
| 推 | `push-in`（slow / steady / fast） | 强调情绪、逼近信息 |
| 拉 | `pull-out`（slow / steady） | 揭示环境、收尾 |
| 摇 | `pan left / right`（slow） | 横向展示空间 |
| 俯仰 | `tilt up / down` | 展示高度、压迫感 |
| 跟 | `tracking shot`（follow / side） | 人物移动 |
| 手持 | `handheld`（subtle） | 紧张、纪实 |
| 固定 | `Static camera, no movement.` | 对话主力 |

**反面例子**：`camera pushes in while panning right and tilting up` —— 三个动作同时，必糊。

## 6. 画面文字与字幕（零字口径）

- 画面里**默认一个可读字都不许有**。提示词出现 "menu / contract / notice / plaque / sign" 这类词，模型必然长出伪汉字。
- 需要纸面时写"折成方块的空白纸"，不要写"上面写着…"。
- 确实要出现文字（剧情要求），必须**逐字写进英文双引号**：`a wooden plaque reading "钦差"`，否则会变乱码。
- 字幕：每镜尾部的 `No subtitles, captions, lower-thirds…` 是唯一可靠手段。

## 7. 模板库（可直接抄）

### T1 单人对话（主力）

```text
For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.

integrated_multimodal_description: [Shot 1] Live-action, cinematic, 9:16 vertical. Set in a fictional Ming-style Chinese imperial era, Han Chinese only. Wardrobe, props and set dressing follow the reference images, never this sentence. Slow push-in, chest height. Scene: {场景英文}, with the same set, materials and light as the previous shot. Wardrobe and identity: every on-screen character keeps the exact face, hair, outfit, accessories and prop appearance of <Picture 1>; no costume change, no added coat or layers, no swapped actor, no extra people. Continuity: {连戏}. At 0.50 seconds, {角色画像} (S1) speaks, {情绪与语速}, and says: <d>[Chinese] {台词}</d>. No subtitles, captions, lower-thirds or on-screen text of any kind. There is no background music, no score.

overall_soundscape: {环境声}. No music.
non_diegetic_music: N/A
```

### T2 无台词空镜

把台词段换成 §3.4 的静默声明，运镜用 `Static camera` 或单一 slow push-in。

### T3 双人同框

> 必须走 `ref2va`，否则第二人会被删。提示词里两张参考图分别指名：

```text
<Picture 1> is {甲}, <Picture 2> is {乙}. Both keep their exact faces and outfits.
{A} stands on the left, {B} on the right, facing each other at arm's length.
```

### T4 群戏（3–4 人）

`ref2va` + `multi`，参考图按主次排，正文只锁"谁是主、谁是背景"，**不要逐人描述**，会互相污染。

### T5 物件特写

```text
[Shot 1] Extreme close-up, 100mm macro, shallow depth of field. Static camera.
Scene: {桌面/手部}. No person in frame. The {物件} occupies the lower third.
```
物件特写最容易被塞进伪文字，记得挂零字负向。

### T6 过渡镜（上下镜衔接）

用 `FLF2V`（首尾帧）或 `link` 配方，`Continuity` 段写清"从 A 状态到 B 状态"，动作只留一个。

### T7 预告混剪镜

`looks` 必须逐镜指定，不能依赖阶段默认（见 01 §4.4 P6）。

### T8 口型替换镜

首帧 + 配音 wav → `MiniMax_H3_LipSync_piH3_DWD_4step`，提示词里不写台词，只写"lip sync to the provided audio"。

## 8. 提交前检查清单

- [ ] 首行对齐指令原文完整，后跟空行
- [ ] 三字段顺序正确：`integrated_multimodal_description → overall_soundscape → non_diegetic_music`
- [ ] 运镜 1–2 个，带幅度与速度
- [ ] `Scene` 有具体空间与光，不是"same as before"糊过去
- [ ] `Wardrobe` 写明"跟随参考图"，没重复描述衣服
- [ ] 有台词：包 `<d>`、标 `(Sx)`、给起念时间、单句 ≤5 秒
- [ ] 无台词：写了静默声明
- [ ] 尾部负向齐全（无字幕、无文字、无音乐）
- [ ] 帧数落在 17k+5，宽高 32 对齐
- [ ] 台词按 4–5 字/秒估算能念完（`h3_lint.py` 会替你算）

跑一遍：`python h3_lint.py project2 --ep E03`

## 9. 已知口子（写的时候心里有数）

1. **一句台词跨两镜**：`<scenetrans>` / `<cutoff>` 没实现，跨镜同句会被当成两句各念一遍。要么拆句成两句都能独立成立，要么并成一镜。
2. **ref2va 档仍套 I2VA 三字段**：缺官方要求的 `subject_definitions / summary / retention_analysis / detailed_description` 六段式，多人镜的参考保持力弱于原生写法。
3. **台词顶满镜长**（E04_S11、E11_S05）只告警不自动拆。
4. **改提示词会改指纹**：全剧已完成集会被标 stale，要重启 serve 才加载新 worker。

## 10. 依据与出处

- 结构规范：`h3-prompt-writing` 技能 `references/base-en.txt`（I2VA 档）
- 全剧逐镜核查：`docs/参考/分镜H3符合度核查.md`（256 镜，结构层全通过）
- 模型参数：`docs/参考/本机ComfyUI模型与工作流清单.md` + ComfyUI 官方 H3 文档
- 实测数据：来自 `实验：同镜五版对比`、`E01 整集基准跑`、`E31 预告全链路`
