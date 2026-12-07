# 功能设计

> **这篇讲什么**
> 逐项说明用户能看到的每块功能：创作四模式与高级三项、作品库、播放器与全屏歌词、导出、设置页。
> 每项都写清「做什么 / 上游用哪个字段 / 边界在哪、坏了怎么降级」，功能边界以代码为准，不做界面上不存在的入口。

相关文档：[架构设计](./01-architecture.md) · [流程设计](./03-flows.md) · [思路与取舍](./04-design-notes.md)

---

## 1. 创作模式总览

七个模式共享同一条提交通道（`POST /api/generate`），区别只在 `task_type`、必填素材与几个专属字段。

| 模式 | 界面入口 | `task_type` | 需要源音频 | 目标模型 | 备注 |
|---|---|---|---|---|---|
| 灵感 | 主分段第 1 个 | `text2music` | 否 | turbo | 先 LLM 润色成参数，再人工确认 |
| 自定义 | 主分段第 2 个 | `text2music` | 否 | turbo | 全参数手填，可选参考音频 |
| 翻唱 | 主分段第 3 个 | `cover` | 是 | turbo | 源音频 + 还原强度 |
| 重绘 | 主分段第 4 个 | `repaint` | 是 | turbo | 源音频 + 波形选区 + 重绘强度 |
| 分轨 | 「高级」菜单 | `extract` | 是 | base | 一次 1–6 条音轨，共享 `group_id` |
| 加层 | 「高级」菜单 | `lego` | 是 | base | 源音频 + 指定要补的那一层 |
| 续写 | 「高级」菜单 | `complete` | 是 | base | 源音频 + 可选音轨类别 |

模型下拉只有三项：`自动（按任务）`、`v1.5 Turbo`、`v1.5 Base`。base 权重不在 `checkpoints/` 里时该项置灰并写明原因，不给出「能选但会失败」的选项。

---

## 2. 灵感：一句话 → 结构化参数 → 出歌

**做什么**
用户在输入卡里写一句话（例如「下雨天的 city pop，女声」），点一次「生成」先润色，落到可编辑的参数预览（风格 / 歌词 / BPM / 调性 / 拍号 / 时长），确认后再点一次「开始生成」真正提交。

**上游字段**
`POST /api/llm/polish` 返回的参数直接映射到上游 payload：`caption→prompt`、`lyrics→lyrics`、`bpm`、`key_scale`、`time_signature`、`duration→audio_duration`；`language` 在前端映射成短码（`中文→zh`、`英文→en`、`日文→ja`、`韩文→ko`…）再作为 `vocal_language` 上送，映射不到就不发。

**边界与降级**

| 情况 | 行为 |
|---|---|
| LLM 未配置（`LLM_BASE_URL` 为空或仍是 `example.com`） | 接口返回 503；前端 `isLlmUnavailable()` 判定为「可降级」，直接拿用户原话当 `caption`、`lyrics` 设 `[instrumental]`，不阻塞出歌，并提示已降级 |
| LLM 不可达 / 5xx / 返回内容解析不出 JSON | 桥接层自动重试一次；仍失败返回 502，前端同样降级 |
| 用户输入为空 | 前端提示「先写一句灵感描述」，不发请求 |
| LLM 返回越界值 | 桥接层 `_normalize()` 钳制：BPM 不合法置 `null`、拍号不在白名单清空、时长夹到 10s–`STUDIO_MAX_DURATION` |
| 想换一版描述 | 「重新润色」清掉草稿用当前提示词重跑一次 |

---

## 3. 自定义：全参数手填

**做什么**
风格描述、歌词（含 `[Verse]/[Chorus]/[Bridge]/[instrumental]` 快捷标签）、BPM、调性、拍号、时长、歌词语言、可选参考音频；「高级设置」里还有推理步数、shift、随机种子、音频格式。

**上游字段**
`prompt` / `lyrics` / `bpm` / `key_scale` / `time_signature` / `audio_duration` / `inference_steps` / `shift` / `seed`（带 `seed` 时同时发 `use_random_seed=false`）/ `audio_format` / `vocal_language`；参考音频走 `reference_audio_path`（`%TEMP%` 镜像后的绝对路径）。

```json
{ "caption": "city pop, female vocal, warm bass", "lyrics": "[Verse]…", "task_type": "text2music",
  "mode": "custom", "bpm": 104, "key_scale": "D minor", "time_signature": "4/4",
  "audio_duration": 45, "inference_steps": 8, "shift": 3.0,
  "batch_size": 1, "audio_format": "mp3", "model": "acestep-v15-turbo", "vocal_language": "zh" }
```

**边界与降级**

- 风格描述为空：前端拦下；桥接层再校验一次，返回 400「描述（caption）不能为空」。
- 调性/拍号留空 = 不指定，不写成空字符串上送（空值会污染上游默认行为）。
- 时长与批量在 `to_backend_payload()` 里被钳到 `[10, STUDIO_MAX_DURATION]` 与 `[1, STUDIO_MAX_BATCH]`，前端控件区间与之一致。
- 「Thinking 模式」不提供控件：它依赖内置 5Hz LM，本机显存没有余地，做了也只是假入口。

---

## 4. 翻唱（cover）

**做什么**
上传一段音频作为源，给一个新的风格描述，让模型按新风格重唱这首曲子；「还原强度」控制保留多少原曲特征。

**上游字段**
`src_audio_path`（临时目录镜像）、`audio_cover_strength`（0–1，默认 0.7，越高越接近原曲）。

**边界与降级**

| 情况 | 行为 |
|---|---|
| 没上传源音频 | 表单 `problem` 拦下；桥接层返回 400「源音频不能为空，请先上传音频」 |
| 素材 id 失效/过期（7 天） | 400「源音频已失效，请重新上传」 |
| 素材文件丢失 | 400「源音频文件已丢失，请重新上传」 |
| 批量 | 强制 `batch_size=1`：同一段源音频做多条只会得到几乎一样的结果 |
| 输出时长 | 上游会把输出锁到源音频长度，桥接层同步把 `audio_duration` 改成源时长，进度提示与落库时长才准 |

---

## 5. 重绘（repaint）

**做什么**
在源音频的波形上拖出一段区间，只重绘这一段，其余部分保持原样；「重绘强度」控制改动幅度。

**上游字段**
`src_audio_path`、`repainting_start`、`repainting_end`、`chunk_mask_mode="explicit"`、`repaint_mode="balanced"`、`repaint_strength`（0=尽量保留，1=纯扩散）、`batch_size=1`。

**边界与降级**

| 情况 | 行为 |
|---|---|
| 没在波形上选区 | 400「请先在波形上选择要重绘的区间」 |
| 选区短于 0.5 秒 | 400「重绘区间至少 0.5 秒」 |
| 选区超出音频长度 | 400「重绘区间超出音频长度（音频共 N 秒）」 |
| 掩码模式 | 固定 `explicit`：`auto` 会让模型自己决定改哪里，等于没用上选区 |
| 前端校验 | `MIN_REPAINT_SECONDS` 与桥接层 `MIN_REGION_SECONDS` 同值，避免「拖得到但提交被拒」 |

---

## 6. 高级三项：分轨 / 加层 / 续写

三项都需要 base 模型，都从「高级」二级菜单进入（四个主分段放不下七个模式）。

### 6.1 分轨（extract）

**做什么**
把一首歌拆成若干条音轨。一次可选 1–6 条，结果折叠成一张「分轨结果」卡片，逐条播放、逐条下载，也能整组导出。

**上游字段**
`track_name`（12 个固定词表之一：`vocals / backing_vocals / drums / bass / guitar / keyboard / synth / strings / percussion / brass / woodwinds / fx`）、`src_audio_path`、`inference_steps`（默认 32，base 是非蒸馏模型，步数太少分离会混）。

**边界与降级**

- 上游一次请求只能提**一条**音轨，所以桥接层对每条音轨各建一条作品行并共享 `group_id`，再依次提交；
- 源音频只镜像一次，N 条音轨共用一个临时路径；
- 选 0 条或多于 6 条：400；音轨名不在词表：400；
- 单个音轨提交失败只把那一行标 `failed`（错误写在自己那行），不连坐其它音轨；
- 进度不另开 SSE：作品库轮询时同组记录一起刷新，卡片显示「N/M 完成」。

### 6.2 加层（lego）

**做什么**
给一首已有的整首歌补上某一层（例如只加贝斯），其余保持不动。

**上游字段**
`src_audio_path`、`track_name`（必填，决定补哪一层）、`inference_steps` 默认 32、`batch_size=1`。

**边界**：没选音轨 → 400「请选择音轨（人声 / 鼓 / 贝斯 / 吉他 …）」。

### 6.3 续写（complete）

**做什么**
给一段没写完的音频补完后面的部分。

**上游字段**
`src_audio_path`、可选的 `track_classes`（要补的音轨类别，不指定就让模型自己判断）、`batch_size=1`。

**边界**：`track_classes` 里的非法名会被过滤掉，全被过滤就当作不指定，不报错。

---

## 7. 作品库

**做什么**
所有作品的单一入口：列表、搜索、只看已喜欢、上传音频入库、「更多」菜单。头部显示「N 首生成中」，有任务在跑时每 4 秒静默刷新一次（最多 10 分钟）。

| 功能 | 行为 | 实现位置 |
|---|---|---|
| 列表 | 按 `created_at` 倒序，分「今天 / 更早」两组，空组不显示 | `stores/library.ts:52-65` |
| 搜索 | 关键字同时匹配标题、描述、歌词；中文/日文输入法组词期间不做过滤，`compositionend` 后补一次 | `SearchBar.vue:16-28` |
| 只看已喜欢 | `favorite` 服务端持久化；乐观更新 + 失败只回滚 `favorite` 字段，连点期间用 `pendingFavorites` 去重 | `stores/library.ts:116-134` |
| 上传音频 | 浏览器读文件 → base64 → `POST /api/upload`，后端落盘 + `librosa` 分析 BPM/调性/时长后入库 | `LibraryView.vue:34-49` |
| 分轨折叠 | 同一 `group_id` 的多条音轨折叠成一行 `TrackGroupRow`，展开后逐条播放/下载，可整组导出 | `utils/groupTracks.ts:14-31` |
| 空状态 | 区分「还没有作品 / 没有搜索结果 / 还没有喜欢的作品」三种文案 | `EmptyState.vue` |

### 7.1 「更多」菜单（`TrackMenu`）

`scope="all"` 时有 8 项：

| 菜单项 | 行为 | 降级 |
|---|---|---|
| 生成封面 | `POST /tracks/{id}/cover/generate`，提示词默认由 `caption` 拼 | 图片模型未配置 → 503，菜单项直接说明未配置 |
| 上传封面 | 浏览器侧先校类型（png/jpeg/webp）与 8MB，再 base64 上送 | 类型/大小不合规直接中文报错，不发请求 |
| 移除封面 | `DELETE /tracks/{id}/cover` | 只是删文件失败：记 warning，`cover_path` 仍置空 |
| 风格和歌词 | `PATCH /tracks/{id}` 改 `caption/lyrics`，不重新生成音频 | 风格描述清空 → 400「风格描述不能为空」 |
| 详情 | 只读展示 BPM/调性/拍号/时长/模型/种子/创建时间，同一对话框可切到编辑 | — |
| 导出 | 打开导出勾选弹窗 | 无音频时导出会 400「没有可导出的内容」 |
| 下载 | `GET /api/audio/{id}?download=1` | 没有 `download_url` 时提示「还没有可下载的音频」 |
| 删除 | 二次确认 → `DELETE /tracks/{id}` | 音频文件被播放器占用时返回 409「音频文件仍被占用，请停止播放后重试」 |

`scope="cover"` 时只保留封面三项，供结果卡使用。

---

## 8. 播放器与全屏歌词

**播放器（底部播放条，横跨两栏）**
全 store 复用**一个** `HTMLAudioElement`，播 `GET /api/audio/{id}`（桥接层自实现 `Range`，可拖动进度/跳转）。控件：上一首 / 播放暂停 / 下一首 / 可拖动进度条 / 喜欢 / 更多 / 音量。

边界：`audio_url` 为 `null`（生成中、失败、文件丢失）时提示「该作品还没有可播放的音频」；浏览器拦截自动播放时提示手动点击；快速切歌产生的 `AbortError` 视为正常，不报错。队列只放 `succeeded` 的作品，避免「下一首」落到生成中的行。

**全屏歌词（点播放条封面打开）**
左侧黑胶唱片：封面嵌在盘面里，18 秒一圈匀速转，暂停时停住但**保持当前角度**（不回弹）；唱臂是内联 SVG，播放时绕转轴落针到盘面（0deg），暂停时抬起 34deg。

右侧行级滚动歌词：当前行高亮并自动居中，可点任意行跳转到那一句；用户手动滚动时暂停自动跟随 4 秒，避免「想往上翻被一直拽回去」。纯器乐（`lyrics == "[instrumental]"`）显示「没有歌词」而不是「算失败」。

LRC 解析只做展示需要的部分：支持一行多个时间标签、忽略 `[ar:]/[ti:]/[offset:]` 等元信息标签、忽略 `[Verse]` 这类结构标签行（滚起来突兀），相邻重复行去重。

---

## 9. 导出

`GET /api/tracks/{id}/export` 与 `GET /api/groups/{group_id}/export` 在桥接层**内存里**打一个 zip，前端只负责拼查询串并触发下载。

| 勾选项 | 查询参数 | 产物 | 默认 |
|---|---|---|---|
| 音频 | `audio=1` | `{歌名}.{mp3|flac|…}` | ✅ |
| 歌曲信息 | `info=1` | `{歌名}.info.json`：标题/描述/歌词/BPM/调性/拍号/时长/模型/种子/task_type/mode/stem_name/favorite/has_lrc/created_at | ✅ |
| 可复现参数 | `params=1` | `{歌名}.params.json`：提交给上游的 payload 原文 | ❌（给复现用，默认不勾） |
| 歌词时间轴 | `lrc=1` | `{歌名}.lrc` | ✅，但没算出时间轴时该文件不写入 |

边界与降级：

- **缺什么就少打什么，不报错**；但一项都没打出来时返回 400（说明音频可能已丢失）。
- 「至少选一项」在前后端都校验。
- 中文文件名用 RFC 5987 的 `filename*=UTF-8''…` 并配一个 ASCII `filename` 兜底，老下载器也能落盘。
- 分轨组导出时文件名带 `NN-音轨中文名` 前缀，顺序与音轨清单一致。
- 没有 LRC 的作品，勾选项禁用并写明原因（纯器乐 / 生成时未算出），不导出空文件。

---

## 10. 设置页

**做什么**
页面内的 `SettingsDialog`，只管两件外部服务：LLM（润色）与图片模型（封面生成）。保存即生效，不需要重启桥接服务。

**字段与生效方式**

| 分组 | 字段 | 生效方式 |
|---|---|---|
| LLM | `base_url` / `api_key` / `model` / `timeout`（5–120s） | 写入 `data/settings.json` → `reload_settings()` 清缓存；`routes_llm` 每次请求现取 `get_settings()` |
| 图片 | `base_url` / `api_key` / `model` / `path`（默认 `/images/generations`）/ `timeout`（5–600s） | 同上，`routes_cover` 每次请求现取 |

**边界与降级**

- 密钥只回显 `has_key` + 尾 4 位提示（如 `sk-…1b2`）；输入框留空 = 不修改，传 `null`；显式清空才写空串。
- 保存只提交**改动过**的字段，避免把没填的 `model` 当空值发过去被 400 拒掉。
- 「测试连接」测的是**当前输入框里的值**（不落盘）：`GET {base}/models`，返回中文结论「连接正常，可用模型 N 个，例如 xxx」或具体失败原因。
- 字段校验：URL 必须以 `http(s)://` 开头、超时必须在区间内、`image_path` 必须以 `/` 开头；非法即 400，不写下坏的配置。
- 未配置时 `health` 的 `llm.configured` / `image.configured` 为 `false`，创作区与菜单据此给出「未配置」提示，而不是等用户点了才报错。

---

## 11. 相关代码位置

- 模式清单与中文名：`studio/src/types/index.ts:15-31`、`studio/src/views/CreateView.vue:43-54`
- 创作状态机：`studio/src/composables/useCreateFlow.ts:65-517`
- payload 组装与能力校验：`webui/tasks.py:149-249`、`webui/schemas.py:58-98`
- 翻唱/重绘表单：`studio/src/components/create/EditForm.vue`、`WaveformSelect.vue`
- 分轨/加层/续写表单：`studio/src/components/create/ExtractForm.vue`、`StemToolForm.vue`
- 分轨组接口：`webui/routes_extract.py:39-108`
- 作品库与菜单：`studio/src/stores/library.ts`、`studio/src/components/library/TrackMenu.vue`
- 播放器与歌词：`studio/src/stores/player.ts`、`studio/src/components/layout/FullscreenLyrics.vue:133-180`、`studio/src/utils/lrc.ts`
- 导出：`studio/src/components/library/ExportDialog.vue`、`webui/routes_export.py:108-187`
- 设置：`studio/src/components/settings/SettingsDialog.vue`、`webui/routes_settings.py:103-181`
