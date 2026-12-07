# `src/api/` —— 桥接层接口封装

组件与 store **不允许直接 `fetch`**，一律通过这里访问 `/api/**`。
开发环境由 `vite.config.ts` 代理到 `http://127.0.0.1:8187`，生产由桥接层托管 `dist/`（同源）。

| 文件 | 职责 | 对应接口 |
|---|---|---|
| `client.ts` | fetch 封装：超时、非 JSON 兜底、错误统一翻译成中文（连不上 / 超时 / HTTP 错误） | — |
| `mappers.ts` | 桥接返回体 → `Track`：派生标题（歌词首行 / caption 截断）、模型展示名、封面占位编号 | — |
| `library.ts` | 作品库列表、单曲、健康检查 | `GET /api/library`、`GET /api/tracks/{id}`、`GET /api/health` |
| `generate.ts` | 提交生成任务 | `POST /api/generate` |
| `events.ts` | SSE 进度订阅（snapshot / progress / done / error / close），返回取消函数 | `GET /api/tracks/{id}/events` |
| `llm.ts` | 灵感润色；`isLlmUnavailable()` 用于「未配置就降级继续出歌」 | `POST /api/llm/polish` |

约定：

1. 错误类型统一是 `ApiError`（`status` 为 0 表示连不上/超时），UI 直接用 `message` 展示。
2. `Track.audio_url` 可能为 `null`（未生成完/失败），播放前必须判空。
3. 桥接层进度只有「运行中 / 完成」两态（上游没有百分比），不要伪造百分比。
4. 喜欢（favorite）目前是前端本地态，P4 接服务端 PATCH 后改这里。
