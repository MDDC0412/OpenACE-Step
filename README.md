# OpenACE-Step · 本地音乐创作台

把开源音乐生成模型 **ACE-Step 1.5** 跑成一个可以日常使用的本地创作工具：
写一句话或填参数生成音乐，管理作品库，翻唱、局部重绘、分轨、加层、续写，并像音乐软件一样播放、看滚动歌词、导出音频与歌词文件。

> 本项目不复制任何云端平台，只参考其版式与交互思路：**本机没有的能力不做入口，界面上的每个按钮都对应真实能力。**

---

## 目录

- [这是什么](#这是什么)
- [特性一览](#特性一览)
- [系统架构](#系统架构)
- [技术栈](#技术栈)
- [目录结构](#目录结构)
- [快速开始](#快速开始)
- [配置](#配置)
- [使用指南](#使用指南)
- [HTTP API 一览](#http-api-一览)
- [数据与存储](#数据与存储)
- [硬件与模型约束](#硬件与模型约束)
- [测试](#测试)
- [已知限制](#已知限制)
- [排错](#排错)
- [许可与致谢](#许可与致谢)

---

## 这是什么

ACE-Step 1.5 是一个开源的文本生成音乐模型（2B DiT + VAE + 文本编码器），官方只提供 Gradio 界面与 HTTP API。
本项目在它之上补了一层**面向单用户的完整应用**：

```
浏览器（Vue 3 前端 :5173）
        │  HTTP / SSE
        ▼
桥接层（FastAPI :8187）—— 作品库、任务队列、SSE 进度、素材、导出、页面配置
        │  HTTP
        ▼
推理后端（ACE-Step API :8001，INT8 量化）—— turbo / base 两个 2B 模型，运行时切换
        │
        ▼
SQLite（data/library.db）+ 本地音频/封面/素材（data/）
```

桥接层存在的理由：上游 API 没有 CORS、没有作品库、结果只存在内存、音频是服务器绝对路径，
直接给浏览器用不了。桥接层负责持久化、代理、错误中文化、以及把多个上游 task_type 组装成产品功能。

设计与实现的详细说明见 [`docs/design/`](docs/design/index.html)。

---

## 特性一览

### 创作

| 入口 | 能力 |
|---|---|
| **灵感** | 一句话 → 外部 LLM 扩写成风格（caption）、歌词、BPM、调性、拍号、时长（可编辑）→ 生成 |
| **自定义** | 风格（含候选标签）、歌词（段落标签）、高级设置（语言/时长/BPM/调性/拍号/步数/seed/批量）、可选**参考音频**；时长默认**按歌词自动估算**，也可勾掉「自动」手填 |
| **翻唱** | 上传源音频 → 目标风格/歌词 → 「还原强度」→ `task_type=cover` |
| **重绘** | 上传音频 → 波形上拖选区间 → 目标描述 → 「重绘强度」→ `task_type=repaint`（只改选中段） |
| **分轨**（高级） | 上传整首歌 → 一次选 1–6 条音轨（人声/鼓/贝斯/吉他…）→ `task_type=extract`，结果归组 |
| **加层**（高级） | 上传歌 + 选音轨 + 描述要加什么 → `task_type=lego` |
| **续写**（高级） | 上传没做完的音频 + 风格描述 → `task_type=complete` |

- 进度用 SSE 实时推送；上游只有「排队/运行/完成/失败」四态，所以**不伪造百分比**，显示已用时 + 不定量进度。
- 生成、翻唱、重绘可随时取消（断开 SSE + 删除该作品行）。
- 分轨/加层/续写需要 base 模型，切换由桥接层在后台完成。

### 作品库

- 上传音频入库（mp3/flac/wav/m4a/aac/ogg/opus ≤40MB），librosa 自动识别 BPM / 调性 / 时长；
- 搜索、已喜欢筛选、按「今天 / 更早」分组；
- 喜欢（收藏）服务端持久化；
- 行内「更多」菜单：生成/上传/移除封面、编辑歌曲信息（歌曲名/风格/歌词）、详情、下载、**导出**、删除（二次确认）；
- 分轨结果折叠为「分轨结果 · 贝斯 / 鼓」一行，展开逐条试听/下载。

### 播放与歌词

- 真实 `HTMLAudioElement` 播放：进度拖动、键盘 seek、上一首/下一首、音量、喜欢、作品菜单；
- **全屏实时歌词**：点播放条封面打开——左侧旋转唱片 + 唱臂（播放落针、暂停抬起），右侧行级滚动歌词
  （当前行高亮居中、点行跳转、手动滚动暂停跟随 4 秒）。

### 导出

作品行「更多 → 导出…」或分轨组右上角按钮，勾选后打成一个 zip：

- 音频文件（原始格式）
- 歌曲信息 `.info.json`（标题/描述/歌词/BPM/调性/时长/Seed…）
- 歌词时间轴 `.lrc`（模型对齐生成，没有时置灰并说明原因）
- 可复现参数 `.params.json`（完整提交参数）

### 设置

页面上直接改 **LLM 润色服务** 与 **图片模型（封面）** 的 Base URL / 模型 / API Key / 超时，
保存即生效（写入 `data/settings.json`，优先于 `.env`），密钥只显示后 4 位。

---

## 系统架构

### 三层与职责

| 层 | 位置 | 职责 |
|---|---|---|
| 前端 | `studio/`（Vue 3 + TS + Vite） | 界面、状态机、SSE 订阅、波形选区、全屏歌词、导出交互 |
| 桥接 | `webui/`（FastAPI） | 任务提交与轮询、作品库（SQLite）、音频/封面/素材存取、SSE、能力校验、模型切换、LRC、导出打包、页面配置 |
| 推理 | 上游 `acestep.api_server`（:8001） | 加载 2B DiT/VAE/文本编码器，执行 text2music/cover/repaint/extract/lego/complete |

### 关键设计

- **上游只读**：`acestep/` 一行不改；需要的行为通过启动器 monkeypatch 注入
  （INT8 量化、按需切模型、生成时顺带算 LRC）。
- **模型能力以模型为准**：从上游 `/v1/model_inventory` 读每个模型支持的 `supported_task_types`，
  请求不合法时返回可读中文，而不是让上游悄悄跑错模型。
- **素材与作品分离**：翻唱/重绘/分轨的输入音频存 `data/assets/`（不进作品库、7 天过期），
  提交前镜像一份到系统临时目录（上游只接受临时目录内的绝对路径）。
- **单一事实源**：颜色/圆角/字号只在 `styles/tokens.css`；模式清单只在 `types/index.ts`；
  能力清单来自上游。

---

## 技术栈

| 层 | 选型 |
|---|---|
| 前端 | Vue 3.5 + TypeScript + Vite + Pinia + Vue Router；波形选区 WaveSurfer.js；样式用 CSS 变量（无 UI 组件库） |
| 桥接 | Python 3.12 + FastAPI + uvicorn + httpx + sqlite3（标准库）+ python-dotenv；音频分析 librosa / soundfile |
| 推理 | 上游 ACE-Step 1.5（PyTorch，2B turbo / base，INT8 量化，CPU offload） |
| 测试 | Python `unittest`（127 个用例） |

端口：前端开发 `5173`，桥接 `8187`，推理后端 `8001`（仅本机）。

---

## 目录结构

```
OpenACE-Step/
├── acestep/                 # 上游 ACE-Step 1.5 源码（只读，不修改）
├── webui/                   # ★ 桥接层（FastAPI）
│   ├── server.py            #   app 工厂 + 生命周期 + 注册全部路由
│   ├── config.py            #   配置合并（.env ← data/settings.json）
│   ├── client.py            #   上游 API 客户端（提交/查询/下载/模型清单/切模型）
│   ├── jobs.py              #   任务提交、轮询、SSE 事件广播、取消
│   ├── models.py            #   模型能力缓存 + 运行时切换（/v1/init）
│   ├── tasks.py             #   task_type 能力校验 + 上游 payload 组装
│   ├── lrc_support.py       #   生成时产出 LRC 歌词时间戳（启动器补丁）
│   ├── assets.py            #   翻唱/重绘/分轨素材：落盘、临时镜像、过期清理
│   ├── audio.py             #   音频落盘、Range 响应、路径校验
│   ├── cover.py             #   封面上传/生成/移除
│   ├── llm.py               #   外部 OpenAI 兼容 LLM：提示词润色
│   ├── analysis.py          #   librosa 分析 BPM / 调性 / 时长
│   ├── persist.py           #   生成结果下载与入库
│   ├── store.py             #   SQLite 作品库（建表 + 幂等迁移）
│   ├── schemas.py           #   请求/响应模型
│   ├── routes*.py           #   HTTP 路由（library/generate/events/audio/upload/assets/cover/extract/models/export/settings/llm）
│   ├── backend_launch.py    #   推理后端启动器（注入 INT8、安装补丁）
│   └── *_test.py            #   单元测试
├── studio/                  # ★ 前端（Vue 3 + TS）
│   └── src/
│       ├── views/           #   CreateView（创作区）/ LibraryView（作品库）
│       ├── components/      #   create / library / layout / settings / ui
│       ├── composables/     #   useCreateFlow（状态机）/ usePreviewBus（试听互斥）
│       ├── stores/          #   player / library / lyrics / models / settings / ui
│       ├── api/             #   所有接口封装（组件不直接 fetch）
│       ├── utils/           #   LRC 解析、时长格式化、分轨分组
│       ├── types/           #   领域类型（唯一模式清单）
│       └── styles/          #   tokens.css（唯一色源）/ base.css / cover.css
├── docs/
│   ├── design/              # ★ 架构 / 功能 / 流程 / 思路 设计文档（见 index.html）
│   ├── upstream-README.md   #   上游 ACE-Step 原始 README（存档）
│   └── ...                  #   上游官方文档（勿动）
├── data/                    # 运行数据（不入库）：library.db、audio/、covers/、assets/
├── checkpoints/             # 模型权重（不入库，约 14GB）
├── tools/ffmpeg/bin/        # 便携 ffmpeg（不入库）
├── env/                     # conda 环境（不入库）
├── start_backend.cmd        # 启动推理后端 :8001
├── start_studio.cmd         # 启动桥接层 :8187
├── install_env.cmd          # 一键创建 conda 环境并安装依赖
├── .env.example.local       # 本地配置模板（不含 Key）
└── .gitignore
```

---

## 快速开始

### 1. 环境要求

| 项目 | 要求 |
|---|---|
| 系统 | Windows 10/11 |
| GPU | NVIDIA，**≥6GB 显存**（开发验证机型为 RTX 3060 Laptop 6GB；程序启动时读取本机真实显存，按档位自动选择量化与 offload，界面文案也显示实际显卡） |
| 内存 | ≥16GB |
| 磁盘 | 环境约 6GB + 模型约 14GB + ffmpeg 约 320MB |
| 软件 | Python 3.12（由 `install_env.cmd` 建 conda 环境到 `env/`）、Node.js ≥20 |
| 网络 | 首次装依赖与下载模型需要网络（可用本机代理 `127.0.0.1:7890`） |

### 2. 安装

```cmd
:: 创建 env\ 并安装 Python 依赖（会生成 requirements-headless.txt）
install_env.cmd

:: 下载模型权重（约 9.4GB，含 turbo / VAE / 文本编码器 / 1.7B LM）
env\python.exe -c "from acestep.model_downloader import download_main_model; print(download_main_model(prefer_source='modelscope'))"

:: 下载 base 模型（约 4.6GB，分轨/加层/续写需要）
env\python.exe -c "from acestep.model_downloader import download_submodel; print(download_submodel('acestep-v15-base', prefer_source='modelscope'))"

:: 前端依赖
cd studio && npm install && cd ..
```

### 3. 启动（三个服务，顺序 1 → 2 → 3）

```cmd
:: 1) 推理后端 :8001（首次请求才加载模型，约 10–20s）
start_backend.cmd

:: 2) 桥接层 :8187（改了后端代码必须重启，没有 --reload）
start_studio.cmd

:: 3) 前端开发服务器 :5173
cd studio && npm run dev
```

打开 **http://127.0.0.1:5173/**。

> 桥接层只提供 `/api`，不托管前端静态文件。若要「生产」方式运行：`cd studio && npm run build`，
> 用任意静态服务器（如 `npx vite preview`、Nginx）托管 `studio/dist`，并把 `/api` 反向代理到 `127.0.0.1:8187`。

### 4. 健康检查

```cmd
curl http://127.0.0.1:8187/api/health     :: bridge / backend / gpu / llm / image 五组状态（gpu 为真实读取的显卡与显存）
curl http://127.0.0.1:8187/api/models     :: 当前加载的模型与各自支持的任务类型
```

---

## 配置

### `.env`（复制 `.env.example.local` 后填写，含真实 Key，不入库）

| 变量 | 说明 |
|---|---|
| `ACESTEP_API_HOST` / `ACESTEP_API_PORT` | 推理后端地址，默认 `127.0.0.1:8001` |
| `ACESTEP_CONFIG_PATH` | 默认加载的模型（`acestep-v15-turbo`） |
| `ACESTEP_QUANTIZATION` | 量化方式；**留空 = 按本机显存档位自动**（低显存 INT8、大显存关闭），也可强制 `int8_weight_only` |
| `ACESTEP_OFFLOAD_TO_CPU` / `ACESTEP_OFFLOAD_DIT_TO_CPU` | CPU offload；留空时 offload 按显存自动（<20GB 自动开），DiT offload 默认关（部分机器打开会崩） |
| `ACESTEP_ON_DEMAND_MODEL_LOAD` | **必须 `true`**：让带 `model` 的请求自动切换常驻模型 |
| `ACESTEP_INIT_LLM` / `ACESTEP_LM_BACKEND` | 内置 5Hz LM，本机 `false` / `pt`（不加载） |
| `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY` / `LLM_TIMEOUT` | 外部润色 LLM（OpenAI 兼容） |
| `IMG_BASE_URL` / `IMG_MODEL` / `IMG_API_KEY` / `IMG_PATH` / `IMG_TIMEOUT` | 封面用的图片模型 |
| `STUDIO_HOST` / `STUDIO_PORT` | 桥接层监听地址与端口 |
| `STUDIO_MAX_DURATION` / `STUDIO_MAX_BATCH` | 单次时长与批量上限 |
| `STUDIO_TASK_TIMEOUT` / `STUDIO_POLL_INTERVAL` | 任务超时与轮询间隔 |

### 页面内配置

打开作品库右上角齿轮：LLM 与图片模型的 Base URL / 模型 / Key / 超时都能直接改，
保存后写 `data/settings.json`，**优先于 `.env` 且立即生效**，不需要重启服务。

---

## 使用指南

1. **生成一首歌**：选「灵感」写一句话 → 点生成 → 看润色结果（可改）→ 再点生成 → 进度 → 结果卡（播放/下载/封面/再来一次）。
   或选「自定义」直接填风格与参数。
2. **翻唱/重绘**：切到对应页签 → 上传源音频 → 填目标风格/歌词 →（重绘还要在波形上拖选一段）→ 开始。
3. **分轨**：页签右侧「高级 → 分轨」→ 上传整首歌 → 勾选要拆的音轨 → 开始提取；
   完成后在作品库「分轨结果」里展开逐条试听。
4. **加层/续写**：「高级 → 加层 / 续写」→ 上传音频 + 描述 → 开始。
5. **听歌与歌词**：点作品行播放；点底部播放条左侧封面 → 全屏歌词（旋转唱片 + 滚动歌词）。
6. **导出**：作品行「更多 → 导出…」→ 勾选音频 / 歌曲信息 / LRC / 可复现参数 → 下载 zip。
7. **想要歌词时间轴**：用 **Base** 模型生成（对齐更准）；如果这一版没算出来，结果卡上点
   「换一版要歌词时间轴」（最多换 3 版，成功即替换当前版）。

---

## HTTP API 一览

所有接口都在桥接层（`http://127.0.0.1:8187`），错误 `detail` 均为可读中文。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 桥接 / 后端 / 显卡（真实探测）/ LLM / 图片模型 五组状态 |
| GET | `/api/library?limit&offset` | 作品列表（最新在前） |
| POST | `/api/generate` | 提交生成（`task_type` 支持 text2music/cover/repaint/extract/lego/complete） |
| GET / PATCH / DELETE | `/api/tracks/{id}` | 单曲查询 / 改元数据（含喜欢）/ 删除（音频+封面+记录） |
| GET | `/api/tracks/{id}/events` | SSE：snapshot → progress → done / error → close |
| GET | `/api/audio/{id}?download=1` | 音频流（支持 Range 206） |
| POST | `/api/upload` | 上传音频入库（base64），自动分析 BPM/调性/时长 |
| POST / GET / DELETE | `/api/assets[/{id}]` | 翻唱/重绘/分轨的输入素材（不进作品库，支持 Range） |
| POST | `/api/extract` | 一次提取多条音轨，返回共享 `group_id` 的作品列表 |
| GET | `/api/models` | 模型清单、能力、当前加载状态 |
| POST | `/api/models/warm` | 后台预热切换模型（有生成任务时会等它结束） |
| GET | `/api/tracks/{id}/lrc` | 歌词时间轴纯文本 |
| GET | `/api/tracks/{id}/export` | 导出 zip（`audio/info/params/lrc` 勾选） |
| GET | `/api/groups/{group_id}/export` | 分轨组导出 zip |
| GET / POST / DELETE | `/api/tracks/{id}/cover` | 读 / 上传 / 删除封面 |
| POST | `/api/tracks/{id}/cover/generate` | 用图片模型按提示词生成封面 |
| POST | `/api/llm/polish` | 提示词润色（未配置 503，上游异常 502） |
| GET / PUT | `/api/settings` | 页面上读 / 改 LLM 与图片模型配置 |
| POST | `/api/settings/test` | 连通性探测（可带未保存的临时配置） |

---

## 数据与存储

| 位置 | 内容 | 入库 |
|---|---|---|
| `data/library.db` | 作品库（SQLite） | 否 |
| `data/audio/YYYY-MM-DD/` | 作品音频 | 否 |
| `data/covers/` | 封面图片 | 否 |
| `data/assets/` | 翻唱/重绘/分轨的输入素材（7 天过期，启动时清理） | 否 |
| `data/settings.json` | 页面内修改的配置 | 否 |
| `%TEMP%/acestep_bridge_assets/` | 提交给上游的素材临时副本（6 小时清理） | 否 |
| `checkpoints/` | 模型权重（约 14GB） | 否 |

**`tracks` 表字段**：`id, task_id, status, source, task_type, mode, title, caption, lyrics, bpm,
key_scale, time_signature, duration, model, seed, params_json, audio_path, audio_format,
cover_path, error, favorite, group_id, stem_name, lrc_text, created_at, updated_at`

> 表结构变更是幂等的：启动时检查缺列并自动补齐，老库可以直接沿用。

---

## 硬件与模型约束

本项目在 **RTX 3060 Laptop 6GB** 上开发验证，但硬件参数不是写死的：

- **显卡是运行时读取的**：后端用 `torch.cuda.get_device_properties` 读显存并选档位（`acestep/gpu_config.py`），
  桥接层用 `nvidia-smi` 读型号/显存并通过 `/api/health` 的 `gpu` 字段暴露给界面；
  界面上的「显卡 / 显存」文案跟着实际机器走，读不到时退回中性文案。
- **量化与 offload 自动**：`.env` 不写这两项时，启动器按本机显存档位选择（低显存 INT8 + CPU offload，大显存关闭量化）。

具体取舍（以小显存机型为例）：

- **只能用 2B 模型**（turbo / base）。XL（4B）权重 9GB，6GB 卡放不下，所以界面上不提供。
- **同时只能常驻一个模型**：生成/翻唱/重绘用 turbo，分轨/加层/续写用 base。
  切换通过上游 `POST /v1/init` 在**运行时**完成（约 9 秒，无需重启进程），并配合「提前预热」让用户基本感觉不到等待。
- **低显存必须 INT8 量化**：不量化时 2B DiT 占满显存，VAE 只能退回 CPU 解码，一首 15 秒要几分钟。
- **内置 5Hz LM 默认关闭**：小显存装不下它。因此 `thinking / sample_mode / use_format` 等依赖 LM 的路径不可用；
  BPM/调性等元数据来自用户或外部 LLM；上传音频的 BPM/调性由 librosa 在 CPU 上分析。
- **批量实际为 1**：即使请求 2，上游也会按本机档位钳制。
- **单次时长上限约 8 分钟**（界面 10–480 秒；自定义模式默认按歌词行数自动估算时长，可改手动）。

---

## 测试

后端单元测试（不联网、不占显存，全部用 mock 与小体积数据）：

```cmd
env\python.exe -m unittest discover -s webui -p "*_test.py"
:: 期望：Ran 133 tests ... OK
```

覆盖：LLM 润色、设置读写与脱敏、封面、上传分析、素材与任务能力校验、模型切换、
分轨路由、导出打包（含中文文件名）、素材清理等。

前端类型检查与构建：

```cmd
cd studio
npm run typecheck
npm run build
```

---

## 已知限制

- **歌词时间轴（LRC）不是每次都有**：由模型在生成时对齐得出，精度取决于这次人声是否唱清楚。
  实测 base 约 3/4 命中，turbo 更低；对不齐时**不会输出假时间轴**（界面会说明原因）。
  旧作品无法事后补 LRC（对齐需要的中间张量只在生成那一刻存在）。
- **翻唱/重绘/分轨的输入素材有格式与大小限制**（≤40MB，mp3/flac/wav/m4a/aac/ogg/opus）。
- **取消生成**只停止桥接层轮询并删除该行，上游 GPU 任务会在后台跑完（不入库）。
- **搜索是前端在已加载列表上过滤**（一次拉 100 条），作品很多时可再改为服务端查询。
- **封面用外部图片模型**，没有配置时只能用占位渐变。
- 不支持录音、MIDI/乐谱、云端发布、多用户与账号体系（本机单用户工具，刻意不做）。

---

## 排错

| 现象 | 原因与处理 |
|---|---|
| 生成「成功」但任务没有音频 | 后端缺 ffmpeg：必须用 `start_backend.cmd` 启动（它会加 `tools\ffmpeg\bin` 到 PATH） |
| 改了后端代码不生效 | 桥接层没有 `--reload`，重启 `start_studio.cmd` |
| 前端一直「正在提交…」 | 先看 `http://127.0.0.1:8001/health`，推理后端可能已退出，重启 `start_backend.cmd` |
| 带 base 的任务结果像 turbo 做的 | `.env` 没开 `ACESTEP_ON_DEMAND_MODEL_LOAD=true`，上游会静默回退到常驻模型 |
| 封面生成报「下载失败」 | 图片服务默认回外链地址，需让其返回 base64（请求里带 `response_format=b64_json`） |
| 页面文字变乱码 | 用编辑器/UTF-8 写文件，不要在 PowerShell 里用 `Set-Content` 改中文源码 |
| 服务之间互相访问被代理拦截 | 设置 `NO_PROXY=127.0.0.1,localhost,::1` |

---

## 许可与致谢

- 上游模型与代码：[ACE-Step 1.5](https://github.com/ACE-Step/ACE-Step-1.5)（MIT），本仓库 `acestep/` 为其源码，未做修改。
- 上游原始 README 存档在 [`docs/upstream-README.md`](docs/upstream-README.md)。
- 界面版式参考 [acemusic.ai](https://acemusic.ai) 的创作台，**仅作参考，非复刻**。
- 波形与选区：[WaveSurfer.js](https://wavesurfer.xyz)（BSD）。
- 本项目自有代码：`webui/`（桥接层）与 `studio/`（前端）。
