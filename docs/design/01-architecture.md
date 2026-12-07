# 架构设计

> **这篇讲什么**
> 本地音乐创作台由三个进程组成：Vue 前端（:5173）、FastAPI 桥接层（:8187）、上游 ACE-Step 推理 API（:8001）。
> 本文说明这三层各自负责什么、为什么必须在中间加一层桥接、桥接层后端每个模块的职责与规模、数据落在哪里、以及 6GB 显存带来的模型能力边界。

相关文档：[功能设计](./02-features.md) · [流程设计](./03-flows.md) · [思路与取舍](./04-design-notes.md)

---

## 1. 总体分层

```
┌──────────────────────────────────────────────────────────────────────┐
│  浏览器                                                              │
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │  Vue 3 + Pinia + Vue Router + WaveSurfer    http://127.0.0.1:5173│
│  │  studio/src：创作区 / 作品库 / 播放条 / 全屏歌词 / 设置弹窗      │  │
│  └───────────────────────────┬────────────────────────────────────┘  │
└──────────────────────────────┼───────────────────────────────────────┘
                               │ 相对路径 /api/**（开发期由 Vite 代理）
┌──────────────────────────────▼───────────────────────────────────────┐
│  FastAPI 桥接层   webui/    http://127.0.0.1:8187                     │
│  ┌─────────────┬──────────────┬──────────────┬─────────────────────┐ │
│  │ 作品库 CRUD │ 任务编排/轮询│ SSE 进度推送 │ 素材·封面·导出·设置 │ │
│  └──────┬──────┴──────┬───────┴──────┬───────┴──────────┬──────────┘ │
│         │             │              │                  │            │
│   data/library.db   %TEMP% 镜像   data/audio       data/covers       │
│   （SQLite, WAL）   （素材上传）  （音频落盘）    （封面落盘）       │
└──────────────────────────────┬───────────────────────────────────────┘
                               │ httpx（Bearer Key，NO_PROXY 直连）
┌──────────────────────────────▼───────────────────────────────────────┐
│  上游 ACE-Step 1.5 API   acestep/api_server.py   http://127.0.0.1:8001│
│  POST /release_task · POST /query_result · GET /v1/models            │
│  GET /v1/model_inventory · POST /v1/init · GET /health                │
│  DiT（turbo 2B / base 2B，INT8 量化）+ VAE，6GB 显存单模型常驻        │
└──────────────────────────────────────────────────────────────────────┘
```

进程启动方式（两个 cmd 脚本，互不感知）：

| 脚本 | 启动对象 | 端口 | 关键点 |
|---|---|---|---|
| `start_backend.cmd` | `webui/backend_launch.py` → `acestep.api_server` | 8001 | 注入 INT8 量化默认值，安装 LRC 补丁，`ACESTEP_INIT_LLM=false` |
| `start_studio.cmd` | `python -m webui.server` | 8187 | 纯 API 服务，不托管前端静态资源 |

前端开发期由 `studio/vite.config.ts` 把 `/api` 代理到 `STUDIO_BRIDGE_URL`（默认 `http://127.0.0.1:8187`），组件里只写相对路径，不出现端口。

---

## 2. 为什么必须有一层桥接

上游是「给脚本和 Gradio 用的推理 API」，直接拿浏览器对接会撞上五个硬问题（另外还有进度推送与外部服务热配置两个产品级需求）。桥接层逐条补：

| 问题 | 上游现状 | 桥接层做法 |
|---|---|---|
| 跨域 | 只对同源/Gradio 场景设计，不放行 `http://127.0.0.1:5173` | `CORSMiddleware` 只放行 `127.0.0.1:5173` 与 `localhost:5173` |
| 没有作品库 | 任务结果只在内存里，进程重启即丢 | SQLite `data/library.db` 持久化每条作品与参数快照 |
| 结果不落地 | `/query_result` 返回服务器本地绝对路径，浏览器无法直接播放 | 下载字节 → `data/audio/YYYY-MM-DD/{id}.{ext}` → 提供 `GET /api/audio/{id}` 并自实现 `Range` |
| 输入素材路径受限 | `src_audio_path` 只接受**系统临时目录内**的路径，`D:\...` 直接 400 | `assets.mirror_for_backend()` 把素材复制到 `%TEMP%/acestep_bridge_assets/` 再上送 |
| 没有歌词时间轴 | 成功响应与 `/query_result` 都不含 LRC 字段 | `lrc_support.py` 在推理进程内打补丁，把 `lrc` 透到结果项上，桥接层随音频一起落库 |

---

## 3. 桥接层模块职责

后端共 31 个非测试模块（另有 10 个 `*_test.py`）。行数为当前实际行数。

### 3.1 入口与基础设施

| 文件 | 行 | 职责 |
|---|---:|---|
| `server.py` | 106 | 应用工厂：装 CORS、挂 11 个路由、生命周期里初始化数据库、清理过期素材/镜像、创建 `AceStepClient` 与 `JobManager` |
| `config.py` | 206 | `Settings` 冻结数据类：默认值 ← `.env` ← `data/settings.json` 三层合并；提供 `llm_ready()` / `image_ready()` 判活；`get_settings()` 缓存 + `reload_settings()` 热加载 |
| `settings_store.py` | 123 | 页面可编辑配置的读写：字段白名单、密钥脱敏（`has_key` + 尾 4 位 hint）、`.tmp` 原子写入并 `chmod 600` |
| `client.py` | 143 | 上游 HTTP 客户端：把 httpx 异常统一翻译成中文 `BackendError`；`init_model()` 单独把超时抬到 300s；外链下载用一次性 client，不外发上游 Key |

### 3.2 业务与编排

| 文件 | 行 | 职责 |
|---|---:|---|
| `routes.py` | 154 | `/api/health`、`/api/library`、`/api/generate`、`/api/tracks/{id}`（GET/PATCH/DELETE） |
| `jobs.py` | 217 | `JobManager`：提交任务、每 task 一条轮询协程、状态变更写库、向 SSE 订阅者扇出事件；`cancel()` / `shutdown()` |
| `persist.py` | 101 | 单个结果文件落库：批量生成的兄弟行插入、下载、写盘、回填 `lrc_text`；一份结果失败不连坐其他结果 |
| `tasks.py` | 249 | 能力校验 + 上游 payload 组装：模型选择、素材镜像、翻唱/重绘/分轨/加层/续写的专属字段与取值钳制 |
| `models.py` | 176 | 模型能力与切换：缓存 `/v1/model_inventory`（60s TTL）、静态兜底能力表、`asyncio.Lock` 串行化切换、`warming` / `last_error` 状态 |
| `store.py` | 162 | SQLite 持久化：建表脚本、幂等补列迁移、`insert/update/get/list/list_by_group/delete`；每次连接自开自关以适配线程池 |
| `schemas.py` | 165 | Pydantic 请求模型（`GenerateRequest` / `TrackPatchRequest`）与 `serialize_track()` 出参整形 |

### 3.3 媒体、素材与文件

| 文件 | 行 | 职责 |
|---|---:|---|
| `audio.py` | 155 | 音频落盘（按日期分目录）、格式归一化白名单、`Range` 解析与 `206/416` 响应、路径越界校验 |
| `media.py` | 90 | 上传共用逻辑：base64 解码（容忍 data URL 前缀）、40MB 上限、MIME/扩展名 → 归一化格式 |
| `assets.py` | 253 | 输入素材：`data/assets/{id}.{ext}` + 同名 `.json` 边车；`%TEMP%` 镜像；镜像 6 小时、素材 7 天过期清理 |
| `cover.py` | 186 | 封面：文件名只由 `track_id` + 白名单扩展名拼；8MB/格式校验；图片模型调用（优先 `b64_json`，退回 URL 下载并做 SSRF 防护） |
| `analysis.py` | 99 | 上传音频分析：`soundfile` 读时长，`librosa` 截前 60 秒算 BPM 与调性（Krumhansl 轮廓相关） |

### 3.4 外部模型与补丁

| 文件 | 行 | 职责 |
|---|---:|---|
| `llm.py` | 149 | OpenAI 兼容 chat：一句话灵感 → `caption/lyrics/bpm/key_scale/time_signature/duration/language`；抽 JSON 三级容错、参数清洗、可重试错误重试一次 |
| `lrc_support.py` | 231 | 推理进程内的 LRC 补丁：包 `select_generation_handler` 拿到 handler、包成功响应算时间轴、包 `/query_result` 透传 `lrc`；退化结果直接丢弃 |
| `backend_launch.py` | 118 | 无头启动器：校验 `ACESTEP_QUANTIZATION`，给 `initialize_service` 注入默认量化（显式 `None` 保留），再装 LRC 补丁，最后交给上游 `main()` |
| `stems.py` | 53 | 上游 12 个音轨名的中文对照与一次请求的音轨上限（6） |
| `selftest_bridge.py` | 144 | 开发者本地排查链路的辅助脚本，不参与运行时 |

### 3.5 路由拆分

| 文件 | 行 | 接口 |
|---|---:|---|
| `routes_audio.py` | 37 | `GET /api/audio/{id}`（带 `Range`，`?download=1` 走附件下载） |
| `routes_events.py` | 94 | `GET /api/tracks/{id}/events`（SSE） |
| `routes_assets.py` | 92 | `POST/GET/DELETE /api/assets`、`GET /api/assets/{id}`、`/api/assets/{id}/meta` |
| `routes_upload.py` | 101 | `POST /api/upload`（上传入库 + 自动分析） |
| `routes_cover.py` | 149 | `GET/POST/DELETE /api/tracks/{id}/cover`、`POST .../cover/generate` |
| `routes_extract.py` | 108 | `POST /api/extract`（一次多条音轨 → 一个 `group_id`） |
| `routes_export.py` | 187 | `GET /api/tracks/{id}/lrc`、`.../export`、`/api/groups/{id}/export` |
| `routes_models.py` | 115 | `GET /api/models`（强制刷新）、`POST /api/models/warm`（后台预热） |
| `routes_settings.py` | 181 | `GET/PUT /api/settings`、`POST /api/settings/test` |
| `routes_llm.py` | 45 | `POST /api/llm/polish` |

---

## 4. 前端模块结构

```
studio/src
├── api/          15 个文件：13 个接口封装 + client.ts 统一封装 + mappers.ts 映射
│   ├── client.ts    fetch 封装：超时、非 JSON 兜底、错误翻译成中文
│   ├── events.ts    SSE 订阅（snapshot/progress/status/done/error/close）
│   ├── mappers.ts   桥接返回体 → Track（派生标题、模型展示名、占位封面 1..6）
│   └── …            generate / library / extract / assets / cover / upload / export / settings / models / lyrics / llm
├── stores/       Pinia：library(180) / player(262) / models(122) / lyrics(86) / settings(83) / ui(40)
├── composables/  useCreateFlow(517) 创作状态机 · usePreviewBus(44) 试听互斥
├── components/
│   ├── create/   15 个创作区组件（表单、波形选区、进度、结果卡、模型下拉…）
│   ├── library/  7 个作品库组件（行、分组行、更多菜单、导出、详情、搜索、空状态）
│   ├── layout/   PlayerBar(297) 播放条 · FullscreenLyrics(678) 全屏歌词
│   ├── settings/ SettingsDialog(395)
│   └── ui/       AppIcon / AppToast / ConfirmDialog
├── views/        CreateView(514) · LibraryView(341)
├── styles/       tokens.css(127) 唯一设计来源 · base.css(158) · cover.css(29)
├── types/        index.ts(224) 领域类型与模式清单
├── utils/        lrc.ts(67) LRC 解析 · groupTracks.ts(32) 分轨折叠 · format.ts(13)
└── router/       只有 /create 一条路由，外壳（创作/作品库/播放条）常驻 App.vue
```

三条前端约定写死在代码里：组件不出现 `fetch`（只走 `api/`）、组件不出现十六进制色值（只引 `tokens.css`）、错误统一是带中文 `message` 的 `ApiError`。

---

## 5. 数据与存储

```
D:\OpenACE-Step
├── data
│   ├── library.db          作品库（SQLite，WAL）
│   ├── settings.json       页面保存的 LLM / 图片模型配置（原子写，0600）
│   ├── audio/YYYY-MM-DD/   生成音频与上传音频，文件名 {track_id}.{ext}
│   ├── covers/             封面 {track_id}.{png|jpg|webp}
│   └── assets/             输入素材 {asset_id}.{ext} + {asset_id}.json
└── checkpoints/            模型权重（turbo / base，各约 2B）
```

### 5.1 `tracks` 表

```sql
CREATE TABLE tracks (
    id             TEXT PRIMARY KEY,   -- uuid4().hex
    task_id        TEXT,               -- 上游 /release_task 返回的 id
    status         TEXT NOT NULL,      -- queued | running | succeeded | failed
    source         TEXT NOT NULL,      -- generate | upload
    task_type      TEXT NOT NULL,      -- text2music | cover | repaint | extract | lego | complete | upload
    mode           TEXT,               -- 界面模式（inspiration/custom/cover/repaint/extract/lego/complete）
    title          TEXT,               -- 短标题（上传时取文件名）
    caption        TEXT,               -- 风格描述，同时是上游 prompt
    lyrics         TEXT,               -- 歌词，[instrumental] 表示纯器乐
    bpm            INTEGER,
    key_scale      TEXT,               -- 形如 "D minor"
    time_signature TEXT,               -- 4/4 / 3/4 / 6/8 / 2/4
    duration       REAL,               -- 秒
    model          TEXT,               -- acestep-v15-turbo / acestep-v15-base
    seed           TEXT,               -- 批量兄弟行写成 "{seed}#{index}"
    params_json    TEXT,               -- 提交给上游的完整 payload 快照（可复现）
    audio_path     TEXT,               -- 绝对路径，读取时校验必须落在 data/audio 内
    audio_format   TEXT,               -- mp3/flac/wav/wav32/aac/opus
    cover_path     TEXT,               -- 相对 data_dir 的路径
    error          TEXT,               -- 失败原因（中文）
    favorite       INTEGER DEFAULT 0,  -- 喜欢
    group_id       TEXT,               -- 同一次分轨的多条音轨共享
    stem_name      TEXT,               -- drums / bass / vocals …（12 个上游词表之一）
    lrc_text       TEXT,               -- 歌词时间轴全文；为空表示没有
    created_at     INTEGER NOT NULL,   -- 毫秒
    updated_at     INTEGER NOT NULL
);
CREATE INDEX idx_tracks_created ON tracks(created_at DESC);
CREATE INDEX idx_tracks_status  ON tracks(status);
```

设计要点：

- **一条记录 = 一份可播放作品**。批量生成（`batch_size>1`）会生成多条兄弟行；分轨一次请求生成 N 条音轨 → N 条行共享 `group_id`，前端折叠成一张卡。**`params_json` 是提交时的上游 payload 原文**，导出 `*.params.json` 时直接吐出，用于复现同一份参数。
- `init_db()` 幂等：先 `CREATE TABLE IF NOT EXISTS`，再 `PRAGMA table_info` 比对，缺列则 `ALTER TABLE ADD COLUMN`，老库可直接升级。
- 连接粒度是「每次操作开一个连接」，配合 `journal_mode=WAL` 与 10s 超时，在 uvicorn 线程池里并发读写不会互相锁死。

### 5.2 出参整形

`serialize_track()` 不直接吐数据库行，而是补上前端要用的派生字段：

| 字段 | 规则 |
|---|---|
| `audio_url` / `download_url` | 仅当 `status=succeeded` 且 `audio_path` 非空才给，否则 `null` |
| `cover_url` | `/api/tracks/{id}/cover?v={updated_at 或 created_at}`，换封面后自动失效缓存 |
| `lrc_url` / `has_lrc` | 仅当 `lrc_text` 非空才给；前端据此决定「导出 LRC」「换一版」是否可用 |
| `favorite` / `group_id` / `stem_name` | SQLite 的 0/1 → 布尔；后两个是分轨折叠的唯一依据 |

---

## 6. 模型能力与 6GB 约束

本机显存 6GB，只能**常驻一个** DiT。上游支持运行时切换（`POST /v1/init`，实测约 9 秒），不需要重启进程。

| 能力 | turbo（`acestep-v15-turbo`） | base（`acestep-v15-base`） |
|---|---|---|
| 文生音乐 `text2music` | ✅ | ✅ |
| 翻唱 `cover` / 局部重绘 `repaint` | ✅ | ✅ |
| 分轨 `extract` | ❌ | ✅ |
| 加层 `lego` | ❌ | ✅ |
| 续写 `complete` | ❌ | ✅ |

约束链条（都在代码里，不是约定俗成）：

1. **必须量化**。上游 API 服务从不把 `quantization` 传给 `initialize_service`，而在 6GB 上不量化时 DiT 与 VAE 无法共存：DiT 逐步 offload 会在 `c10.dll` 崩，常驻又没有显存给 VAE 解码。`backend_launch.py` 注入 `int8_weight_only` 默认值解决。
2. **必须关掉内置 5Hz LM**。`ACESTEP_INIT_LLM=false`，`to_backend_payload()` 里 `thinking`/`use_cot_*` 一律 `False`——显存不够，也没必要。
3. **能力判定以 `/v1/model_inventory` 为准**。`tasks.resolve_model()` 按 `task_type` 选模型，`_check_capability()` 用上游声明的 `supported_task_types` 校验；接口不可用时退回与 `acestep/constants.py` 一致的静态表。
4. **高级三项固定用 base**。前端 `targetModel` 对分轨/加层/续写强制 base，避免先白切一次 turbo 再切回来。
5. **切换必须串行且不能打断生成**。`models._lock` 保证同一时刻只有一个切换；`routes_models._wait_until_idle()` 最多等 180 秒让生成任务结束再切。

配置入口（`.env`，模板见 `.env.example.local`）：`STUDIO_PORT` 桥接层端口（8187）；`ACESTEP_API_BASE` 或 `ACESTEP_API_HOST`+`PORT` 指向上游（默认 `127.0.0.1:8001`）；`ACESTEP_QUANTIZATION` 量化模式（默认 `int8_weight_only`，非法值启动即退出）；`STUDIO_MAX_DURATION` / `STUDIO_MAX_BATCH` 时长与批量上限（480 / 2，请求还会再被钳一次）；`STUDIO_POLL_INTERVAL` / `STUDIO_TASK_TIMEOUT` 轮询间隔与单任务超时（1.0 / 900）；`LLM_*` / `IMG_*` 外部服务，页面设置可覆盖。

---

## 7. 与上游 `acestep/` 的关系

`acestep/` 是只读依赖，桥接层**不改它一行源码**，只用两种方式扩展：**HTTP 调用**（`client.py` 只包住需要的那几个端点：健康、模型清单、提交任务、轮询结果、下载音频）与**进程内补丁**（`backend_launch.py` 在 import 上游之前补上 `initialize_service` 的量化默认值、以及 LRC 的三处 monkeypatch；补丁都带幂等标记，失败只降级不掉功能）。只要 `/release_task`、`/query_result`、`/v1/init`、`/v1/model_inventory` 的语义不变，升级上游不需要改桥接层。

---

## 8. 相关代码位置

- 入口与生命周期：`webui/server.py:43-89`；配置合并：`webui/config.py:111-159`、`webui/settings_store.py:39-100`
- 上游客户端：`webui/client.py:22-131`；表结构与迁移：`webui/store.py:18-85`；出参整形：`webui/schemas.py:131-165`
- 任务编排与结果落库：`webui/jobs.py:30-217`、`webui/persist.py:42-101`
- 能力与切换：`webui/tasks.py:39-68`、`webui/models.py:45-176`、`webui/routes_models.py:66-115`
- 启动器与补丁：`webui/backend_launch.py:101-114`、`webui/lrc_support.py:43-117`
- 前端入口与外框：`studio/src/main.ts`、`studio/src/App.vue:100-130`；代理与端口：`studio/vite.config.ts:6-28`
