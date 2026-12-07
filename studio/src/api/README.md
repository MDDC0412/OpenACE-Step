# `src/api/` —— 接口层（P3 才接入）

P2 阶段前端**不发起任何真实请求**，作品数据来自 `src/mocks/tracks.ts`，播放进度由
`src/stores/player.ts` 的定时器模拟。

P3 落地时按下面的约定补齐本目录，组件与 store 不需要改：

| 文件 | 职责 | 对应桥接接口 |
|---|---|---|
| `client.ts` | 统一 fetch 封装（相对路径 `/api/**`，错误转中文） | — |
| `library.ts` | 作品库列表 / 单曲详情 | `GET /api/library`、`GET /api/tracks/{id}` |
| `generate.ts` | 提交生成任务 | `POST /api/generate` |
| `events.ts` | SSE 订阅（snapshot → progress → done → close） | `GET /api/tracks/{id}/events` |
| `audio.ts` | 音频地址与下载地址拼装 | `GET /api/audio/{id}` |

约定：

1. 组件里**不允许出现 `fetch`**，一律通过 store 调 api 层。
2. 开发环境 `/api` 由 `vite.config.ts` 代理到 `http://127.0.0.1:8187`，生产环境由桥接服务托管 `dist/`。
3. `Track` 类型（`src/types/index.ts`）已与桥接返回体对齐；`title` / `cover` / `source` 是 UI 补充字段，
   需要在 api 层做映射（例如 `title` 由 `caption` 截断派生）。
