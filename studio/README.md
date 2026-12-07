# studio —— ACE Music 本地音乐创作台前端

Vue 3 + Vite + TypeScript + Pinia + Vue Router 的深色三栏界面，1:1 还原 acemusic.ai 的创作平台版式。
**P2 阶段：纯前端 mock，不接后端**（`/api/**` 代理已配好，P3 直接接桥接层）。

## 运行

```cmd
cd /d D:\OpenACE-Step\studio
npm install        :: 首次
npm run dev        :: http://127.0.0.1:5173  （/api 代理到 127.0.0.1:8187）
npm run build      :: 产物 dist/，后续交给桥接层托管
npm run typecheck  :: vue-tsc --noEmit
```

Node 版本：本机 v24.1.0 / npm 11.21.3（`vite ^8` + `vue ^3.5` + `pinia ^4` + `vue-router ^5`）。

## 目录

```
src/
├── main.ts                 # 装配 Pinia/Router/全局样式
├── App.vue                 # 三栏外壳（左导航 300 / 中 550 / 右自适应 + 底部播放条 113）
├── router/index.ts         # / → /create
├── views/
│   ├── CreateView.vue      # 中间创作区（灵感 / 自定义）
│   └── LibraryView.vue     # 右栏作品库
├── components/
│   ├── layout/             # Sidebar.vue、PlayerBar.vue
│   ├── create/             # SegmentedTabs / ModelSelect / PromptBox / GenerateButton / QuickActions / CustomForm
│   ├── library/            # SearchBar / TrackRow / EmptyState
│   └── ui/                 # AppIcon（统一图标）、AppToast（轻提示）
├── stores/                 # player（播放状态）/ library（作品库）/ ui（轻提示）
├── data/mockTracks.ts      # mock 作品（字段对齐桥接 /api/library）
├── types/index.ts          # Track / TrackGroup / ModelOption
├── utils/format.ts         # 时长与日期格式化
├── styles/                 # tokens.css（唯一色源）/ base.css / cover.css
└── api/                    # P3 才接入，见 api/README.md
```

## 约定

- **颜色 / 圆角 / 字号只允许来自 `src/styles/tokens.css`**，组件里禁止出现十六进制色值。
- 所有请求走 `src/api/`（P3 补齐），组件里不出现 `fetch`。
- 交互必须有 loading / empty / error 三态；文案仅简体中文。
- 单个 `.vue` ≤ 200 行，超了就拆子组件。

## P2 已知偏差（相对 `docs/studio/reference/acemusic-create.png`）

| 项 | 说明 |
|---|---|
| 作品缩略图 | 参考图是真实封面图；本项目无素材，用 `cover.css` 的 token 渐变占位，P3/P4 换真实封面 |
| 中间创作区高度 | 参考图在 1911×871 下内容溢出面板约 8–10px（快捷卡被裁）；本项目改为自适应，整体比参考图紧约 11px |
| 页面外距 | 参考图实测 13px，本项目按 AGENT.md 规范用 12px，整版左移 1px |
| 模型下拉默认值 | 默认显示 `ACE-Step v1.5 XL`（与参考图一致），但下拉里标注本机 6GB 只可用 `Turbo (2B)`；P3 会把默认值切到 Turbo |
| 第三方浮标 | 参考图右侧边缘的圆形浮标是第三方挂件，不复刻 |
