# studio —— ACE Music 本地音乐创作台前端

Vue 3 + Vite + TypeScript + Pinia + Vue Router 的深色两栏界面。
**P3 起接真实桥接层**：真实作品库、真实音频播放、真实生成任务（SSE 进度）、外部 LLM 润色（未配置时自动降级）；
**P5 起支持翻唱 / 局部重绘 / 参考音频，以及分轨 / 加层 / 续写**（波形选区用 WaveSurfer.js）。

## 运行

```cmd
:: 1) 推理后端（:8001，首次请求会加载模型，约 18s）
cd /d D:\OpenACE-Step && start_backend.cmd

:: 2) 桥接层（:8187）
cd /d D:\OpenACE-Step && start_studio.cmd

:: 3) 前端
cd /d D:\OpenACE-Step\studio
npm install        :: 首次
npm run dev        :: http://127.0.0.1:5173（/api 代理到 8187）
npm run build      :: 产物 dist/，交给桥接层托管
npm run typecheck  :: vue-tsc --noEmit
```

> 前端单独跑起来只会显示「作品库加载失败」——它需要桥接层；桥接层需要推理后端。

## LLM / 图片模型配置（页面上就能改）

打开页面 → 作品库标题右侧齿轮 → 「设置」：

- **LLM 润色**：Base URL / 模型 / API Key / 超时（OpenAI 兼容）
- **图片模型（封面）**：Base URL / 模型 / 请求路径 / API Key / 超时

保存即生效（写到 `data/settings.json`，优先于 `.env`，不用重启）。密钥只显示后 4 位，
「测试连接」会真的探测两个服务。`.env` 里的 `LLM_*` / `IMG_*` 只是初始默认值。

## 作品库

- **上传音频**：作品库头部「上传音频」→ 后端落盘并自动分析 **BPM / 调性 / 时长**（librosa），
  描述自动写成「上传音频 · 112 BPM · F major」，标题取文件名，行内带「上传」标签
  - 支持 mp3 / flac / wav / m4a / aac / ogg / opus，≤40MB
  - `librosa` 是可选依赖：`env\python.exe -m pip install librosa`；没装也能上传，只是显示「未识别出节拍/调性」
- **喜欢**：服务端持久化（`PATCH /api/tracks/{id}`），刷新/重启都不丢
- **搜索 / 已喜欢筛选 / 今天·更早分组**：前端在已加载列表上过滤（一次拉 100 条）

## 作品封面

- **上传**：作品行右侧「更多」→ 上传封面图片（PNG/JPEG/WebP，≤8MB）
- **生成**：作品行右侧「更多」→ 用提示词生成封面（后端用作品描述拼 `album cover art for a song. Style/mood: …` 模板）
- 没有封面时回退到 token 渐变占位；换图后 URL 带版本号，缓存自动失效

## 作品行「更多」菜单

| 菜单项 | 说明 |
|---|---|
| 用提示词生成封面 / 上传封面图片 / 移除封面 | 见上 |
| 风格和歌词 | 弹窗编辑 caption / lyrics（也可改 BPM、调性、拍号、时长），只改元数据不重新生成 |
| 详情 | 只读查看状态、模型、时长、BPM、调性、拍号、Seed、创建时间、作品 ID、失败原因 |
| 下载 | 直接下载音频（`/api/audio/{id}?download=1`） |
| 删除 | 二次确认后删除作品（音频 + 封面 + 记录） |

## 翻唱 / 重绘 / 参考音频（P5-a）

创作区顶部四段：**灵感 / 自定义 / 翻唱 / 重绘**。后两个用的是本机已有的 turbo 模型，**不需要额外下载**。

| 页签 | 怎么用 | 上游字段 |
|---|---|---|
| 翻唱 | 上传源音频 → 写目标风格/歌词 → 拖「还原强度」→ 开始翻唱 | `task_type=cover`、`src_audio_path`、`audio_cover_strength` |
| 重绘 | 上传音频 → **在波形上拖选一段** → 写目标描述 → 拖「重绘强度」→ 开始重绘 | `task_type=repaint`、`repainting_start/end`、`chunk_mask_mode=explicit` |
| 参考音频 | 自定义页里的可选卡片：给模型一个风格参考，只学气质不复制旋律 | `reference_audio_path` |

- 素材走 `/api/assets`，**不进作品库**（存在 `data/assets/`，7 天过期清理；换素材不自动删旧的，避免误删仍在用的）
- 输出时长自动跟随源音频（上游锁定），结果卡照常播放/下载/封面/再来一次
- 「还原强度」越高越接近原曲；「重绘强度」越高改动越大（0 = 尽量保留原曲）
- 选不到 0.5 秒就地提示；重绘只改选区这一段，选区外保留原曲（实测选区外逐秒相关 0.987）
- 波形试听 / 素材试听 / 底部播放器三处会互相停掉，不会叠着响
- 分轨 / 加层 / 续写需要另下 2B base 模型（P5-b），本版本不提供入口

> 与官方菜单的差距见仓库文档 `docs/studio/HANDOFF-P5.md` §10：
> 官方「混搭（Mashup）」在 ACE-Step 1.5 里没有对应 task_type，所以只做 lego 并如实叫「加层」；
> 发布、查看乐谱是云端能力，本机不做。

## 高级：分轨 / 加层 / 续写（P5-b）

创作区页签右侧的「高级」菜单里，三项都需要 **base 模型**（本机已有）：

| 功能 | 怎么做 | 上游 |
|---|---|---|
| **分轨** | 上传整首歌 → 选 1–6 条音轨 → 「开始提取」 | `task_type=extract` + `track_name`（12 种） |
| **加层** | 上传歌 → 选要加的那一层 → 描述要加什么 | `task_type=lego` + `track_name` |
| **续写** | 上传没做完的音频 → 写风格描述 | `task_type=complete` |

- 一次分轨会产出多条音轨，它们共享一个 `group_id`，在作品库里折叠成一条
  **「分轨结果 · 贝斯 / 鼓」**，展开后逐条试听 / 下载。
- 分轨默认 32 步（base 质量优先），每条轨约 10–20 秒，选得多就等得久。

## 模型切换（turbo / base）

6GB 显存只能常驻一个 DiT：**turbo** 做生成 / 翻唱 / 重绘，**base** 做分轨 / 加层 / 续写。
切换是运行时完成的（上游 `POST /v1/init`，本机实测约 9 秒，不重启进程）。

- 顶部下拉：`自动（按任务）` / `Turbo` / `Base`；选高级功能会自动用 base。
- **提前切换**：切到需要 base 的页签时就开始在后台换模型（700ms 防抖），顶部只显示一行
  「正在准备 base 模型…」；等点提交时通常已经换好。
- 6GB 物理上无法两个模型同时常驻，那 ~9 秒消不掉，只能提前掉。

> 分轨/加层/续写需要 `.env` 里开着 `ACESTEP_ON_DEMAND_MODEL_LOAD=true`，
> 否则带 base 的任务会被上游静默用 turbo 跑（见 `docs/studio/PITFALLS.md` N2）。

## 全屏歌词

点底部播放条左侧的**歌曲封面**即可打开全屏歌词：

- 左侧是**旋转唱片 + 唱臂**（封面嵌在黑胶盘里，播放时转、暂停时停在当前角度；唱臂播放时落针、暂停时抬起）；
- 右侧是**行级滚动歌词**：当前行放大加粗高亮并自动居中，点某一行跳到那一句；
- 手动滚动会暂停自动跟随 4 秒（右下角出现「回到当前歌词」）；
- 背景用封面模糊铺底，底部是一条精简播放控制；Esc 关闭，切歌自动换词。

> 没有时间轴歌词的歌（纯器乐、或这次没算出）会显示说明，而不是空着。

## 导出（音频 / 信息 / LRC / 参数）

作品行「更多」→「导出…」，分轨组则是右上角的下载图标 → 弹窗里勾选：

| 勾选项 | 内容 |
|---|---|
| 音频文件 | 原始格式（mp3 / flac…） |
| 歌曲信息 | 标题 / 描述 / 歌词 / BPM / 调性 / 时长 / Seed 等（`.info.json`） |
| 歌词时间轴（LRC） | 模型在**生成时**算出的时间戳歌词（`.lrc`）；没有时该项置灰并说明原因 |
| 可复现参数 | 完整提交参数（`.params.json`），可用于复现同一首歌 |

一次打成一个 zip 下载；分轨组会把每条音轨单独放进去（`01-鼓.mp3`、`02-贝斯.mp3`…）。

> LRC 是 ACE-Step 自带的歌词对齐能力（不依赖 5Hz LM），本机实测 base 模型上约 3/4 命中，
> turbo 上明显更差；对不齐时宁可不给，也不会输出假时间轴。详见 `docs/studio/LRC.md`。
>
> 结果卡上若「有歌词但没算出时间轴」，会出现 **「换一版要歌词时间轴」**：最多换 3 版随机重生成，
> 拿到时间轴就停下，并替换掉当前这版（这是唯一被实测证明有效的提命中率办法；调对齐参数没用）。

## 目录

```
src/
├── main.ts                 # 装配 Pinia/Router/全局样式
├── App.vue                 # 两栏外壳（创作 550 + 作品库自适应 + 底部播放条 113）
├── router/index.ts         # / → /create
├── views/
│   ├── CreateView.vue      # 左侧创作区（四页签 + 高级菜单 + 模型下拉）
│   └── LibraryView.vue     # 右侧作品库（加载/错误/空状态/分轨结果分组）
├── composables/
│   ├── useCreateFlow.ts    # 创作状态机：润色 → 提交 → SSE 进度 → 结果
│   └── usePreviewBus.ts    # 三处发声源互斥（播放器 / 素材试听 / 波形试听）
├── components/
│   ├── layout/             # PlayerBar（真实 HTMLAudioElement + 真实封面）
│   ├── create/             # SegmentedTabs（主四段）/ AdvancedMenu（分轨/加层/续写）
│   │                       # ModelSelect（自动 / turbo / base）
│   │                       # PromptBox / GenerateButton / PolishPanel / ProgressPanel / ResultPanel
│   │                       # CustomForm + StyleTagPicker（对齐官方 Custom 结构）
│   │                       # SourceAudioPicker（素材上传+试听）/ WaveformSelect（波形选区）
│   │                       # EditForm（翻唱/重绘）/ StemToolForm（加层/续写）/ ExtractForm（分轨）
│   ├── library/            # SearchBar / TrackRow / TrackGroupRow（分轨结果）/ TrackMenu /
│   │                       # TrackInfoDialog / EmptyState
│   ├── settings/           # SettingsDialog（LLM / 图片模型，保存即生效）
│   └── ui/                 # AppIcon（统一图标）、AppToast（轻提示）、ConfirmDialog
├── api/                    # client / library / generate / events / llm / settings / cover / upload
│                           # audioFile（上传共用校验）/ assets（素材）/ models（模型状态）/ extract（分轨）
├── stores/                 # player / library / settings / ui / models（模型状态与预热）
├── types/index.ts          # Track / CreateMode / AudioAsset / ModelInfo / GeneratePayload / StemName …
├── utils/                  # format.ts（时长）/ groupTracks.ts（分轨折叠成组）
└── styles/                 # tokens.css（唯一色源）/ base.css / cover.css
```

## 约定

- **颜色 / 圆角 / 字号只允许来自 `src/styles/tokens.css`**，组件里禁止出现十六进制色值。
- 所有请求走 `src/api/`，组件里不出现 `fetch`；错误用 `ApiError.message` 直接展示。
- 交互必须有 loading / empty / error 三态；文案仅简体中文。
- 单个 `.vue` ≤ 200 行，超了就拆子组件或抽 composable。

## 与官方平台的差异（有意为之）

本项目是**参考** acemusic.ai 的版式与交互，不是复刻：官方云端才有的能力一律不做。

| 官方有、本机没有 | 处理 |
|---|---|
| 左侧导航栏（创作/探索切换） | **整栏移除**：本机只有「创作」一个入口，作品库同屏可见，导航没有内容可放 |
| MCP / 开发者中心 / ACE Studio / 探索 / 社交 | 已移除，不做占位入口 |
| 账号体系 / 升级 | 已移除（单用户本机工具，没有账号） |
| 上传音频（P4）、翻唱 / 重绘 / 参考音频（P5-a）、分轨 / 加层 / 续写（P5-b） | ✅ 已实现 |
| 录音 | 不做：本机没有录音相关需求 |
| 混搭（Mashup） | 不做：ACE-Step 1.5 没有对应 task_type；lego 如实叫「加层」 |
| 模型下拉（官方 XL / ACE Music v1 / v1.1） | 本机 6GB 只能跑 2B turbo：连 XL 的 9GB 权重都放不下，所以**不提供 XL 选项**（不留占位） |
| 作品缩略图（官方是封面图） | 支持上传 / 用图片模型生成；没有封面时用 token 渐变占位 |

### 自定义页与官方 Custom 的对齐情况

官方 Custom = `Style`（可点建议标签）+ `Lyrics`（支持 `[Verse - 表演提示]`）+ `Advanced`（Duration / Tempo / Time signature / Key / Negative styles / Thinking）。本项目的对应关系：

| 官方能力 | 本项目 | 说明 |
|---|---|---|
| Style + 建议标签 | ✅ 风格输入框 + 候选标签 | 标签点击追加英文关键词（模型对英文描述更敏感） |
| Lyrics + 段落表演提示 | ✅ 歌词框 + 快捷插入 `[Verse]/[Chorus]` | |
| Duration / Tempo / Time signature / Key | ✅ 收进「高级设置」 | 留空 = 自动（本机无 LM，不会真的推断，用后端默认值） |
| 歌词语言 | ✅「高级设置 → 歌词语言」 | 通过上游 `vocal_language` 传给后端（zh/en/ja/ko/es） |
| Negative styles | ❌ 不提供 | 依赖内置 5Hz LM 的 CFG 路径，本机 6GB 关闭 LM，传了也无效 |
| Thinking | ❌ 不提供 | 同上，`thinking=true` 会直接报错 |
| Style / Audio influence | 🟡 部分提供 | 风格走 caption（英文描述更稳）；音频影响走 P5-a 的「参考音频」与「翻唱还原强度」 |

## P3 已知限制

- 上游没有生成进度百分比 → 进度面板用「已用时 + 不定量进度条」，不伪造百分比。
- 取消生成 = 断开 SSE 并删除该作品行（`DELETE /api/tracks/{id}` 会同时取消轮询）；上游 GPU 任务不会被强制中断，会在后台跑完但不入库。
- 喜欢（收藏）是前端本地态，刷新后丢失，P4 接服务端。
- LLM 未配置时（`.env` 里 `LLM_BASE_URL` 是 example.com 占位）：点击「生成」直接用原话作为描述，界面会明确提示。
