# 流程设计

> **这篇讲什么**
> 七个关键链路的实际执行顺序与状态变化：生成任务全链路、模型按需切换与预热、LRC 时间轴与「换一版」、分轨多音轨折叠、上传入库、封面、导出。
> 图里每个节点都能在代码里找到对应函数，不画没有实现的路径。

相关文档：[架构设计](./01-architecture.md) · [功能设计](./02-features.md) · [思路与取舍](./04-design-notes.md)

---

## 1. 生成任务全链路

从点「生成」到作品库出卡片，跨越三个进程和 SQLite。

```mermaid
sequenceDiagram
    autonumber
    participant UI as 前端 (useCreateFlow)
    participant B as 桥接层 (routes/jobs)
    participant DB as SQLite
    participant UP as 上游 API
    participant FS as data/audio

    UI->>B: POST /api/generate（caption/lyrics/task_type/…）
    B->>B: build_payload() 校验能力 + 组装 + 镜像素材
    B->>DB: insert_track(status=queued)
    B->>UP: POST /release_task
    UP-->>B: {task_id}
    B->>DB: update_track(task_id, status=running)
    B-->>UI: 200 {id}；UI 订阅 GET /tracks/{id}/events
    B-->>UI: event snapshot {track}
    loop 每 STUDIO_POLL_INTERVAL（默认 1s）
        B->>UP: POST /query_result {task_id_list:[task_id]}
        UP-->>B: {status:0|1|2, result:"[...]"}
        B-->>UI: event progress（status=0 时）
    end
    B->>UP: GET 音频文件
    UP-->>B: bytes
    B->>FS: save_audio() → data/audio/YYYY-MM-DD/{id}.mp3
    B->>DB: update_track(status=succeeded, audio_path, lrc_text)
    B-->>UI: event done {track} → event close
```

### 1.1 前端状态机

```
idle ─点「生成」→ polishing ─成功→ preview ─点「开始生成」→ submitting
  │                 └失败(可降级)→ preview（用原话当 caption）
  ├─（自定义/翻唱/重绘/加层/续写）→ submitting → generating → done
  └─ 失败或断流 → failed ─「重试」→ submitting
```

`busy = polishing | submitting | generating` 期间主按钮禁用、切页签不打断任务；每次提交或润色都会 `++runId`，异步回调回来先比对，不等就丢弃——避免「点了取消，结果又把状态推回 generating」。`generating` 下的进度条是不定量动画 + 已用时秒数：上游只有「运行中 / 完成」两态，没有百分比。

### 1.2 轮询容错

| 情况 | 处理 |
|---|---|
| `query_result` 连续报错 1–2 次 | 打 warning 继续轮询（网络抖动不该毁掉一次几十秒的生成） |
| 连续报错 3 次（`MAX_POLL_ERRORS`） | 标记 `failed`，原因写进 `error`，推 `error` + `close` |
| 超过 `STUDIO_TASK_TIMEOUT`（默认 900s） | `failed`「生成超时，后端任务未在限定时间内完成」 |
| 上游 `status=2` | `failed`「后端报告生成失败」 |
| 完成但结果里没有文件 | `failed`「任务完成但后端未返回音频文件」 |
| 落盘时作品已被删除 | 丢弃结果、推 `close`，不写半条记录 |
| 批量中某个兄弟结果失败 | 只把那一行标 `failed`，其它行照常成功 |

### 1.3 SSE 事件协议

```
snapshot → {type:"snapshot", track}          ← 连上时的当前状态
progress → {type:"progress", status:"running"} ← 每个轮询周期一次
status   → {type:"status",   status:"running"} ← 提交成功后立刻一次
done     → {type:"done",     track}          ← 终态，随后 close
error    → {type:"error",    message}
close    → {type:"close"}                    ← 流结束（无论成败）
: ping                                       ← 15 秒无事件时的注释行，防代理超时
```

两个细节：**先订阅再读快照**（两步之间产生的事件留在队列里，不会丢）；连上后发现行还是 `queued/running` 但进程内没有对应任务（服务重启或任务丢失），立刻标 `failed` 推 `error`，不让前端对着僵死记录永等。

---

## 2. 模型按需切换与预热

6GB 显存只能常驻一个 DiT，turbo ↔ base 切换约 9 秒。目标是让用户**感觉不到**这 9 秒。

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Warming: 切页签/换模型（700ms 防抖）
    Warming --> QueueWait: 有生成任务在跑
    Warming --> Loading: 队列空闲
    QueueWait --> Loading: 任务结束（最多等 180s）
    QueueWait --> Idle: 等满 180s 放弃本次预热
    Loading --> Loaded: /v1/init 成功（约 9s）
    Loading --> Idle: 失败 → 记 last_error
    Loaded --> [*]
```

执行要点：

1. `CreateView` 监听「模式」「模型」变化，700ms 防抖后调 `models.ensure(targetModel)`；生成进行中先不发（桥接层也会拒绝，少发一次更干净），等任务结束 300ms 后补一次。
2. `POST /api/models/warm` 立刻返回 `{warming, started}`，真正加载在后台任务里跑；前端每 1.5 秒轮询 `GET /api/models`，直到 `warming` 变 `null`。
3. 已有别的切换在跑时不排队重复切换：前端用 `pending` 记下目标，等当前切换结束后自动补上（否则用户快速点几个页签，base 永远轮不到被提前加载）。
4. 有生成任务在跑时 `_wait_until_idle()` 每 0.5 秒检查一次，最多等 180 秒——`/v1/init` 与生成走同一个 handler，硬切会打断正在跑的任务。
5. 切换成功后 `models.invalidate()` 让能力缓存失效，下次能力校验重新读 `/v1/model_inventory`。
6. 高级三项在前端就固定 `targetModel=base`，避免「先切 turbo、提交时又切回 base」的两次切换。

兜底：预热失败只写 `last_error`（20 秒后自动从界面清掉），提交时仍带 `model` 字段由上游按需加载；真失败则由生成链路报错，不会因为预热失败就不让人生成。

---

## 3. LRC 歌词时间轴

上游的 `get_lyric_timestamp()`（DiT 交叉注意力对齐，不依赖 5Hz LM）只有 Gradio 用过，HTTP 响应里没有 LRC 字段；桥接层用进程内补丁把它接进结果。

```
/release_task → 生成完成
      ├─ patch select_generation_handler        记下 handler（对齐要用它）
      ├─ patch build_generation_success_response
      │     ├─ 歌词为空 / [instrumental] / extra_outputs 缺 5 个张量 → 不出 LRC
      │     └─ 逐条样本 _align_one()：试 3 个种子 (42, 7, 123)，打分 =（不同时间戳数, 是否递增, 覆盖跨度）
      │            ├─ 明显可用（≥3 个不同时间戳且不退化）→ 立刻采用，省 2–4 秒
      │            └─ 全都不像样 → 该条返回空串
      └─ payload["lrc_list"] = [...]
      │
      └─ patch query_result_service._build_store_result_payload：lrc_list[i] → result[i]["lrc"]
      │
      └─ jobs._finish → persist.save_result → tracks.lrc_text
```

任何一步失败都只是「没有 LRC」，绝不影响出歌（每层补丁都包了 try/except 并只打日志）。

**质量判定：退化就不出**

```python
# webui/lrc_support.py:looks_degenerate()
stamps = 解析出的所有时间戳（秒）
if len(stamps) < 2:                                return True   # 只有一句
if len(set(stamps)) <= max(1, len(stamps) // 2):  return True   # 大半压在同一时刻
if 存在 later < earlier:                          return True   # 时间倒流
```

模型没把歌词唱清楚时，对齐会把整首歌词压到同一个时刻（例如全 `[00:00.00]`），这种时间轴对用户没用。**宁可不给，也不把假时间轴写进导出文件**——所以 `lrc_text` 为空是一个合法结果。

**「换一版」流程**

命中率受「这一版人声有没有唱清楚」影响，实测约八成，调对齐参数救不回来；唯一有效的办法是换生成 seed 重来，但**歌会变**，所以必须由用户主动点。

```
结果卡没有歌词时间轴
   └─ 用户点「换一版」
        ├─ 第 1/3 版：seed=null 提交 → 订阅 SSE 等终态
        │     ├─ 有 lrc → 删掉之前那几版 → 展示新版 → 刷新作品库
        │     └─ 无 lrc → 记入待删列表 → 下一版
        ├─ 第 2/3 版、第 3/3 版：同上
        └─ 3 版都没算出 → 保留最后一版 + 提示「3 版都没算出歌词时间轴」
```

- 每次都是新的随机种子（`seed: null`），固定 seed 会一直得到同一首歌。
- 逐版串行等待终态，不能并发撒网（后端单队列，并发只会更慢）。
- **替换语义**：成功版进来后，之前没算出时间轴的几版会被删除，避免作品库里几份同名作品分不清。
- 中途取消 → `runId` 自增，循环里每一步比对后直接退出。

---

## 4. 分轨：多音轨 → 共享 `group_id` → 折叠

上游一次 `extract` 只能提一条音轨（`track_name`），「一次选 6 条」要在桥接层展开。

```
ExtractForm ──POST /api/extract {src_asset_id, stem_names[drums,bass,vocals]}──► routes_extract
      │   build_stem_payloads()：源音频只镜像一次 → 插入 3 行（queued, group_id=g, stem_name）
      │◄──────────────── {group_id, tracks:[...]} ───────────────────────────────┘
      ├─ JobManager 逐条 submit → 上游 /release_task（单条失败只标该行 failed）
      └─ 作品库每 4s 静默轮询 → TrackGroupRow 显示「N/M 完成」→ 全部完成后可展开
```

前端折叠是纯函数：遍历作品列表，没有 `group_id` 的出单曲条目；第一次遇到某个 `group_id` 就把所有成员收成一个 `stemGroup` 条目，后续同组跳过。顺序保持「哪条先在列表里出现，哪组就先出现」。

组内边界：部分音轨失败时卡片按「已成功数 / 总数」显示，失败音轨展开后单独标出；整组导出只打成功的那些，一条都没有时返回 400「没有可导出的内容（音频可能还没生成完）」。

---

## 5. 上传音频 → 落盘 → 分析 → 入库

```
浏览器选文件 → 校类型/40MB → base64 → POST /api/upload
   → decode_base64_audio（容忍 data URL 前缀）→ resolve_format（MIME 优先，扩展名兜底）
   → 写 data/audio/YYYY-MM-DD/{id}.ext
   → analyze_audio(raw)：soundfile 读时长；librosa 截前 60s 算 BPM（倍频折回 40–220）与调性
   → 拼 caption：「上传音频 · 95 BPM · D minor」/「上传音频 · 未识别出节拍/调性」
   → insert_track(status=succeeded, source=upload) → 返回 Track
```

关键顺序与降级：

1. **先落盘再分析**：分析失败绝不能让上传变 500（文件已经在盘上了）。
2. 分析结果为空就写「未识别」文案，`bpm`/`key_scale` 存 `null`/空串，不编造数字。
3. `librosa` 或 `soundfile` 缺失时只跳过对应项：缺 `librosa` 仍能读时长，缺 `soundfile` 仍能算节拍调性（只要 librosa 能解码）。
4. 时长只取前 60 秒解码：够判断节拍与调性，长曲子不必全量解码。
5. 写库失败要把已落盘文件回滚删掉，否则变成「没有记录也无法再删」的孤儿文件。

---

## 6. 封面上传与生成

```
上传：浏览器校类型(png/jpeg/webp)/8MB → POST /tracks/{id}/cover {data, mime}
        → MIME 白名单 → 扩展名 → 写 covers/{id}.ext（删同名旧扩展名）→ 更新 cover_path
生成：POST /tracks/{id}/cover/generate {prompt?}
        → image_ready()? 否 → 503「图片模型未配置」
        → 提示词：用户输入，否则由 caption 拼（no text, no watermark）
        → POST {IMG_BASE_URL}{IMG_PATH}（优先 response_format=b64_json）
             ├─ 400/422 → 退回默认参数重试一次    ├─ b64_json → 解码校验
             └─ url → 只允许 http(s)，拒绝回环/内网地址后下载
        → 按文件头识别真实扩展名 → 写 covers/ → 更新 cover_path
两者 → 返回新 Track，cover_url 带 ?v={updated_at}，浏览器当作新地址重新拉图
```

边界：返回的是外链且本机不可达时，给出可操作提示（换一个直接返回图片字节的服务）；删除封面只删文件并把 `cover_path` 置空，删文件失败只记 warning（封面可以重新生成）。

---

## 7. 导出打包

纯本地操作，不联网，缺什么就少打什么。

```
GET /api/tracks/{id}/export?audio=1&info=1&params=0&lrc=1
      ├─ 解析勾选项；全为 false → 400「至少选择一项要导出的内容」
      ├─ 读作品行（404 = 作品不存在）
      ├─ 内存里 ZipFile(ZIP_DEFLATED)
      │    ├─ audio : resolve_audio_path() 必须落在 data/audio 内 → 写入
      │    ├─ lrc   : lrc_text 非空才写
      │    ├─ info  : 固定字段的 info.json
      │    └─ params: params_json 原文（复现用）
      ├─ 一个文件都没写进去 → 400「没有可导出的内容（音频可能已丢失）」
      └─ 200 application/zip，文件名带 NN-音轨中文名前缀（分轨组时）
```

分轨组导出同一套逻辑，只是把 `list_by_group(db, group_id)` 的多行逐条写进同一个 zip。

---

## 8. 相关代码位置

- 提交与落库：`webui/routes.py:64-104`、`webui/jobs.py:89-217`、`webui/persist.py:42-101`
- 轮询容错与 SSE：`webui/jobs.py:138-216`、`webui/routes_events.py:24-94`、`studio/src/api/events.ts:37-113`
- 前端状态机：`studio/src/composables/useCreateFlow.ts:226-476`
- 预热与切换：`webui/routes_models.py:66-115`、`webui/models.py:149-176`、`studio/src/stores/models.ts:87-116`
- LRC：`webui/lrc_support.py:120-231`、`webui/persist.py:80-91`、`studio/src/composables/useCreateFlow.ts:371-447`
- 分轨：`webui/routes_extract.py:39-108`、`webui/tasks.py:206-249`、`studio/src/utils/groupTracks.ts:14-31`
- 上传分析：`webui/routes_upload.py:51-101`、`webui/analysis.py:29-99`、`webui/media.py:44-90`
- 封面：`webui/routes_cover.py:93-149`、`webui/cover.py:70-186`
- 导出：`webui/routes_export.py:81-187`
