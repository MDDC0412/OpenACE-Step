# PLAN.md — 分级开发计划

> 配合 [AGENT.md](AGENT.md) 使用。**每个阶段独立可交付、可运行、可验收**；
> 阶段结束后必须走完「自测 → aliocr 代码审查 → 修复 → git commit」才算完成。
> 不允许跨阶段并行开发（避免半成品堆积）。

---

## 总览

| 阶段 | 主题 | 预估 | 依赖 | 交付物 |
|---|---|---|---|---|
| **P0** | 环境与仓库 | ✅ 完成 | — | conda 环境、后端能出歌、git 仓库、ocr 可用 |
| **P1** | 桥接层核心 | ✅ 完成 | P0 | `webui/` 可提交任务并落盘音频 |
| **P2** | 前端骨架 + 视觉 | 1.5 天 | P0 | 三栏 UI 静态还原 + 播放器壳 |
| **P3** | 创作主流程 | 2 天 | P1,P2 | 灵感/自定义 → 出歌 → 播放（完整闭环） |
| **P4** | 作品库 | 1 天 | P3 | 收藏/搜索/上传/分组 |
| **P5** | 高级编辑 | 2 天 | P3 | 翻唱/重绘/混搭/分轨 |
| **P6** | 打磨 | 1 天 | P4,P5 | 设置页、错误态、性能、README |

**每一阶段结束后系统都必须处于「可启动、可出歌」状态**，不允许留下不能跑的中间态。

---

## P0 · 环境与仓库（0.5 天）

### 目标
把「官方模型能出歌」这件事在 conda 环境下跑通，并把工程底座（git / 审查工具 / 配置）建好。

### 任务
1. `conda create -p .\env python=3.12`，生成 `requirements-headless.txt`（删 gradio 行）并安装
2. `pip install -e acestep\third_parts\nano-vllm`（可选但建议）
3. 写 `.env`：`ACESTEP_INIT_LLM=false`、`ACESTEP_OFFLOAD_TO_CPU=true`、`ACESTEP_OFFLOAD_DIT_TO_CPU=true`、`ACESTEP_DOWNLOAD_SOURCE=modelscope`、`ACESTEP_API_PORT=8001`
4. 起后端 → 用脚本出一首 30 秒的纯音乐，确认 mp3 落盘
5. `npm install -g @alibaba-group/open-code-review` + `ocr config provider/model`
6. 生成 `install_env.cmd` / `start_backend.cmd` / `selftest.py` 雏形
7. 删除 `.venv`（conda 环境验证通过之后）并清理 uv 缓存

### 验收
- [x] `python webui/backend_launch.py ...` 启动，`curl :8001/health` 返回 ok
- [x] `curl :8001/v1/models` 能列出已加载的 `acestep/acestep-v15-turbo`
- [x] 脚本调用 `release_task` → 轮询 → 下载得到一个可播放 mp3（实测 20s 音频 / 6.3s 出歌）
- [x] `ocr` 可用；对 P0 改动跑出 review 报告（4 条 low，已修复）
- [x] `git log` 有上游快照提交 + 基础设施提交 + P0 提交
- [x] 磁盘：`checkpoints/` 9.4GB，`.venv` 已删除（释放 9.2GB）

### 实施记录（P0 实测）
| 项 | 结果 |
|---|---|
| conda 环境 | `env/`（Python 3.12.16），torch 2.7.1+cu128，CUDA 可用，RTX 3060 识别正常 |
| gradio | **未安装**，`acestep.api_server` 仍可导入（42 路由）→ 无头方案成立 |
| 模型 | ModelScope 下载 9.4GB（含未使用的 1.7B LM） |
| 后端 | `webui/backend_launch.py` 注入 `int8_weight_only`；显存 4.4GB/6GB |
| 性能 | 20s 音频约 6.2–6.3s；连续 4 次生成稳定 |
| 阻塞问题 | ① `OFFLOAD_DIT_TO_CPU=true` 第二次生成崩溃（c10.dll 0xC0000005）→ 关闭；② 无 INT8 时 VAE 只能 CPU 解码（500s+）→ 启动器注入量化；③ 缺 ffmpeg 导致 mp3 导出失败 → 便携版放进 `tools/` |

### 风险
- torch cu128 下载慢（约 2.7GB）→ 失败就重试或换镜像
- 模型下载 ~10GB → 用 modelscope 源；可先只下 turbo + vae
- 首次推理 OOM → 确认 offload/INT8 生效，batch=1、时长 ≤60s 先验证

---

## P1 · 桥接层核心（1 天）

### 目标
把上游那套「提交-轮询-取文件」的异步 API 包装成前端友好的接口，并把音频真正落到自己的作品库。

### 任务
1. `webui/config.py`：读 `.env`，集中管理端口/路径/超时
2. `webui/client.py`：封装 `release_task`、`query_result`、`/v1/models`、`/v1/audio`、`/v1/stats`
3. `webui/jobs.py`：提交任务 → 后台轮询（1s 间隔，指数退避）→ 状态机 `queued/running/succeeded/failed`
4. `webui/store.py`：SQLite 建表 `tracks`，生成完成即入库
5. `webui/audio.py`：把上游临时文件复制进 `data/audio/YYYY-MM-DD/`，提供 `/api/audio/{id}` 代理（支持 `Range`，播放器拖进度必需）
6. `webui/routes/`：`POST /api/generate`、`GET /api/tasks/{id}`、`GET /api/tasks/{id}/events`(SSE)、`GET /api/health`
7. `selftest.py`：一条命令跑通「提交→轮询→落盘→HTTP 取回」

### 验收
- [x] `POST /api/generate {"mode":"custom","caption":"lofi piano","duration":30}` 返回 track id 与状态
- [x] SSE 依次推送 `snapshot` / `progress` / `done` / `close`
- [x] `GET /api/audio/{id}` 全量 200，Range 请求返回 206 且带 `Content-Range`
- [x] 任务成功后 `data/audio/<日期>/<track>.mp3` 存在，`library.db` 有记录
- [x] 上游 8001 挂掉时返回可读中文错误（`/api/health` 显示 unreachable，`/api/generate` 返回 502 + 中文 detail）
- [x] `python -m webui.selftest_bridge` 全绿（含 Range 校验与清理）

### 实施记录（P1 实测）
| 项 | 结果 |
|---|---|
| 模块 | config / client / jobs / persist / store / audio / schemas / routes / routes_events / routes_audio / server |
| 接口 | `GET /api/health`、`GET /api/library`、`POST /api/generate`、`GET /api/tracks/{id}`、`DELETE /api/tracks/{id}`、`GET /api/tracks/{id}/events`(SSE)、`GET /api/audio/{id}` |
| 存储 | SQLite `data/library.db`（WAL），音频落 `data/audio/YYYY-MM-DD/{track_id}.mp3` |
| 实测 | 提交 → 9s 出歌 → 音频 160KB → Range 206（`bytes 0-1023/160941`）→ 越界 Range 416 → 作品库可见 → 删除清理 |
| SSE | 依次收到 `snapshot` → `done`（带 audio_url）→ `close` |
| 审查 | aliocr 5 轮：首轮 2 high + 11 medium，逐轮修复到 0 high；剩余 low 级建议的豁免理由记录在 `.ocr/NOTES.md` |
| 加固 | 提交失败回滚、轮询容错（连续 3 次才判失败）、删除时取消轮询、SSE 先订阅后读快照、孤儿任务自愈、批量兄弟作品独立落盘、外部 URL 不带 API Key、SQLite 不阻塞事件循环 |

### 风险
- SSE 在 Windows + uvicorn 下的缓冲问题 → 显式 `X-Accel-Buffering: no` 与 `flush`
- 上游任务可能长时间 running → 轮询要设超时并暴露进度百分比

---

## P2 · 前端骨架与视觉还原（1.5 天）

### 目标
把 acemusic.ai 的骨架 1:1 搭出来，先不接真数据（用 mock），视觉先过关。

### 任务
1. `studio/` 初始化：Vue3 + Vite + TS + Pinia + Router + Tailwind v4
2. `styles/tokens.css` 落 AGENT.md 里的全部 token；`tailwind.config` 映射
3. 布局：左导航（290px）/ 中间创作区（558px）/ 右作品库（自适应）/ 底部播放条（64px）
4. 组件：导航项、模型下拉、大输入框（含 + 与 🎤 按钮）、主按钮、快捷卡、作品卡、搜索栏、播放器
5. 路由：`/create`、`/library`、`/settings`；`/create` 内含「灵感 / 自定义」分段切换
6. mock 数据跑通列表与播放器交互（音量、进度、切歌）

### 验收
- [ ] `npm run dev` 打开后与截图逐项对照：底色、圆角、蓝按钮、栏宽、播放条位置一致
- [ ] 1280 / 1600 / 1920 三个宽度下不溢出、不塌陷
- [ ] 播放器可拖动进度、切歌不串音
- [ ] 无硬编码色值（全站 grep `#` 只允许出现在 tokens.css）
- [ ] Lighthouse 视觉稳定性无明显布局抖动

### 风险
- 字体差异导致观感偏差 → 用 Inter + 系统中文字体回退，必要时本地打包 Inter
- Tailwind v4 与 Vite 版本兼容 → 锁定版本，先跑通再扩展

---

## P3 · 创作主流程（2 天）

### 目标
打通「一句话 / 一组参数 → 出歌 → 能听」的完整闭环，这是项目的核心价值。

### 任务
1. `webui/llm.py`：外部 OpenAI 兼容 LLM 客户端；`POST /api/llm/polish` 返回 `caption/lyrics/bpm/key/ts/duration/language` JSON
   - 严格 JSON schema 输出，失败重试 1 次，超时 30s
   - 提示词内置：音乐制作人角色 + 结构标签要求（`[Verse]`/`[Chorus]`）
2. 前端「灵感」页：输入一句话 → 点「生成」→ 先显示润色结果（可编辑）→ 再提交出歌
3. 前端「自定义」页：完整参数表单（caption/lyrics/BPM/调性/拍号/时长/步数/shift/seed/batch）
4. 任务进度：SSE 显示「排队中 / 生成中 xx% / 完成」，支持取消（前端断开 + 后端标记）
5. 结果区：多首结果卡片（播放、加入库、下载、再来一次）
6. 参数「应用到表单」：从历史结果回填参数，方便迭代

### 验收
- [ ] 「一首公路旅行合唱曲，彻底迷路了」→ 30~60 秒内出 1 首歌，歌词结构完整
- [ ] 自定义模式指定 BPM=95、Dm、4/4、120 秒，生成结果的元数据与请求一致
- [ ] 生成过程中关闭页面再回来，任务仍能在作品库找到
- [ ] LLM 不可用时，明确提示「润色服务不可用，可直接手填」，不阻塞出歌
- [ ] 网络/上游异常时前端不白屏

### 风险
- LLM 输出不是合法 JSON → 用「先 JSON 后正则兜底」解析，并记录原始响应
- 6GB 单首 60 秒可能需要 1–3 分钟 → 进度提示要诚实，避免用户以为卡死

---

## P4 · 作品库（1 天）

### 目标
把「听过的东西找得到、管得住」。

### 任务
1. `store.py` 扩展：收藏、搜索（title/caption/lyrics LIKE）、按日期分组、软删除
2. `POST /api/upload`：上传音频入库，librosa 检测 BPM/调性，写元数据
3. 前端作品库页：搜索框、筛选（全部/已喜欢/上传）、今天/更早分组、卡片操作（播放/收藏/下载/删除/更多）
4. 播放器与列表联动（当前播放高亮）
5. 删除确认弹窗 + 回收提示

### 验收
- [ ] 重启服务后作品仍在，且能正常播放
- [ ] 搜索「公路」能命中对应作品；收藏后筛选「已喜欢」可见
- [ ] 上传一个 mp3，自动识别 BPM/调性并展示
- [ ] 删除后文件与记录一并清理（不残留孤儿文件）

### 风险
- 音频文件体积增长 → 提供「清理 30 天前」入口，默认不自动删

---

## P5 · 高级编辑（2 天）

### 目标
补齐官方平台的四个进阶入口：翻唱、重绘、混搭、分轨。

### 任务
1. `webui/tasks.py`：`task_type` 参数组装 + 能力校验（base 模型才允许 extract/lego/complete）
2. 前端：模型切换器（turbo / sft / base），切到 base 才出现对应 tab
3. 翻唱：上传源音频 + 强度滑块（`audio_cover_strength` 0–1）
4. 重绘：WaveSurfer 选区 → 起止秒数 → `repainting_start/end` + `chunk_mask_mode=explicit`
5. 混搭/加层：选音轨 + caption → `lego/complete`
6. 分轨：选音轨 → `extract`，结果作为新作品入库
7. 上传改为分片/大文件保护（≤100MB）

### 验收
- [ ] 翻唱 30 秒源音频能产出风格化的新版本
- [ ] 重绘 10–20 秒区间后，其余段落与源音频基本一致
- [ ] 非 base 模型时，extract/lego/complete 入口置灰并给出原因
- [ ] 五个 task_type 各跑通一次，均可入库播放

### 风险
- repaint 边界对齐在低显存下可能失败 → 提供「保守模式」（区间前后各留 0.5s）
- base 模型 50 步在 6GB 上很慢 → 明确提示耗时，允许降步数

---

## P6 · 打磨（1 天）

### 目标
从「能用」到「顺手」。

### 任务
1. 设置页：后端地址、模型选择、LLM 配置（脱敏展示）、数据目录、清理缓存
2. 全局错误处理：Toast 组件、请求重试、离线提示
3. 性能：图片懒加载、音频预加载策略、列表虚拟滚动（>100 条时）
4. 快捷键：空格播放/暂停、Ctrl+Enter 生成
5. 文档：更新 `AGENT.md` 与新增 `README.md`（安装/启动/排错）
6. `start_all.cmd` 完整化：检测端口占用、依赖缺失、一键开浏览器

### 验收
- [ ] 全新机器按 README 从零到出歌，步骤 ≤ 6 步
- [ ] 关掉 LLM / 关掉后端，前端都有明确中文提示
- [ ] 连续生成 10 首后内存与磁盘无异常增长
- [ ] `start_all.cmd` 双击即可用

---

## 每阶段固定动作（DoD）

一个阶段算「完成」必须同时满足：

1. 该阶段验收清单**全部勾选**
2. 服务能启动、能出歌（回归不被破坏）
3. `ocr review --format json --output .ocr/review-<阶段>.json` 无 blocker
4. 修复后重新验证通过
5. `git commit`（Conventional Commits，一次提交只做一件事）
6. 更新本文件对应阶段的勾选状态

---

## 里程碑状态

- [x] P0 环境与仓库
- [x] P1 桥接层核心
- [ ] P2 前端骨架与视觉
- [ ] P3 创作主流程
- [ ] P4 作品库
- [ ] P5 高级编辑
- [ ] P6 打磨
