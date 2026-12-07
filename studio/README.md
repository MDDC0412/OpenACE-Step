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

## 目录

```
src/
├── main.ts                 # 装配 Pinia/Router/全局样式
├── App.vue                 # 三栏外壳（左 300 / 中 550 / 右自适应 + 底部播放条 113）
├── router/index.ts         # / → /create
├── views/
│   ├── CreateView.vue      # 中间创作区（排版）
│   └── LibraryView.vue     # 右栏作品库（加载/错误/空状态）
├── composables/
│   └── useCreateFlow.ts    # 创作状态机：润色 → 提交 → SSE 进度 → 结果
├── components/
│   ├── layout/             # Sidebar、PlayerBar（真实 HTMLAudioElement）
│   ├── create/             # SegmentedTabs / ModelSelect / PromptBox / GenerateButton
│   │                       # PolishPanel（润色预览可编辑）/ ProgressPanel / ResultPanel / CustomForm
│   ├── library/            # SearchBar / TrackRow / EmptyState
│   └── ui/                 # AppIcon（统一图标）、AppToast（轻提示）
├── api/                    # 桥接层接口封装（见 api/README.md）
├── stores/                 # player（真实音频）/ library（真实作品库）/ ui（轻提示）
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
| MCP / 开发者中心 / ACE Studio / 探索 / 社交 | 已移除，不做占位入口 |
| 账号体系 / 升级 | 只显示本机使用者名称，没有账号入口 |
| 上传音频（P4）、录音、快捷卡（翻唱/混搭/配歌，P5） | 未实现前不放入口；P4/P5 落地时再加回 |
| 模型下拉默认 XL | 本机 6GB 只能跑 2B turbo，默认 Turbo，XL 标注不可用 |
| 作品缩略图（官方是封面图） | 用 token 渐变占位，P4 接入真实封面 |

## P3 已知限制

- 上游没有生成进度百分比 → 进度面板用「已用时 + 不定量进度条」，不伪造百分比。
- 取消生成 = 断开 SSE 并删除该作品行（`DELETE /api/tracks/{id}` 会同时取消轮询）；上游 GPU 任务不会被强制中断，会在后台跑完但不入库。
- 喜欢（收藏）是前端本地态，刷新后丢失，P4 接服务端。
- LLM 未配置时（`.env` 里 `LLM_BASE_URL` 是 example.com 占位）：点击「生成」直接用原话作为描述，界面会明确提示。
