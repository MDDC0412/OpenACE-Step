# studio —— ACE Music 本地音乐创作台前端

Vue 3 + Vite + TypeScript + Pinia + Vue Router 的深色三栏界面。
**P3 起接真实桥接层**：真实作品库、真实音频播放、真实生成任务（SSE 进度）、外部 LLM 润色（未配置时自动降级）。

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

> 与官方菜单的差距见仓库文档 `docs/studio/HANDOFF-P3.md` §8：
> 翻唱 / 重绘 / 提取分轨 / 作为参考 / 加层属于 P5（提取分轨和加层还需要另下 2B base 模型）；
> 发布、查看乐谱是云端能力，本机不做。

## 目录

```
src/
├── main.ts                 # 装配 Pinia/Router/全局样式
├── App.vue                 # 两栏外壳（创作 550 + 作品库自适应 + 底部播放条 113）
├── router/index.ts         # / → /create
├── views/
│   ├── CreateView.vue      # 左侧创作区（风格/歌词/高级设置、灵感和自定义）
│   └── LibraryView.vue     # 右侧作品库（加载/错误/空状态）
├── composables/
│   └── useCreateFlow.ts    # 创作状态机：润色 → 提交 → SSE 进度 → 结果
├── components/
│   ├── layout/             # PlayerBar（真实 HTMLAudioElement）
│   ├── create/             # SegmentedTabs / ModelSelect / PromptBox / GenerateButton
│   │                       # PolishPanel（润色预览可编辑）/ ProgressPanel / ResultPanel
│   │                       # CustomForm + StyleTagPicker（对齐官方 Custom 结构）
│   ├── library/            # SearchBar / TrackRow / CoverMenu（封面生成·上传）/ EmptyState
│   ├── settings/           # SettingsDialog（LLM / 图片模型，保存即生效）
│   └── ui/                 # AppIcon（统一图标）、AppToast（轻提示）
├── api/                    # 桥接层接口封装（client / library / generate / events / llm / settings / cover）
├── stores/                 # player（真实音频）/ library（真实作品库）/ settings / ui
├── types/index.ts          # Track / PolishResult / GeneratePayload / HealthInfo …
├── utils/format.ts         # 时长格式化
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
| 上传音频（P4）、录音、快捷卡（翻唱/混搭/配歌，P5） | 未实现前不放入口；P4/P5 落地时再加回 |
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
| Style / Audio influence | ❌ 不提供 | 属于 CFG/参考音频工作流；turbo 是蒸馏无 CFG 模型，cover 属 P5 |

## P3 已知限制

- 上游没有生成进度百分比 → 进度面板用「已用时 + 不定量进度条」，不伪造百分比。
- 取消生成 = 断开 SSE 并删除该作品行（`DELETE /api/tracks/{id}` 会同时取消轮询）；上游 GPU 任务不会被强制中断，会在后台跑完但不入库。
- 喜欢（收藏）是前端本地态，刷新后丢失，P4 接服务端。
- LLM 未配置时（`.env` 里 `LLM_BASE_URL` 是 example.com 占位）：点击「生成」直接用原话作为描述，界面会明确提示。
