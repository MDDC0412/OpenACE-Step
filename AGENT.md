# AGENT.md — ACE-Step 1.5 本地音乐创作台

> 本文件是给 AI 编码代理（以及人类协作者）的项目说明书。**动手前先读完本文件**。
> 上游仓库自带的 `AGENTS.md` 只约束「修改 `acestep/` 上游代码」的场景；本项目默认**不修改上游代码**，因此以本文件为准。

---

## 0. 协作原则（优先级最高）

1. **不清楚就问，禁止擅自开工。** 需求有歧义、信息缺失、或存在多种合理解法时，先提方案/选项让用户选择，得到确认后再动手。
2. **鼓励提问，也鼓励质疑。** 用户的专业度不是前提，代理有义务指出不合理之处：
   - 如果需求自相矛盾（例如「左右脑互博」）、技术上不可行、或与既有约束冲突，**必须明确提出反对**，说明原因，并给出替代方案；
   - 不要为了顺从用户而写出明知有问题的实现；也不要在没有得到确认时「替用户做决定」。
3. **任何「猜测」都要显式声明。** 例如「我假设配色取截图像素值」，并给出验证途径。
4. 交付前自查：这个决定是用户要求的，还是我自己假设的？如果是假设，是否已经得到确认？
5. 遇到需要用户提供的东西（API Key、账号、外部服务、审美偏好），**直接问**，不要编造或拿近似的配置凑数。

---

## 1. 项目是什么

把 **ACE-Step 1.5**（开源音乐生成模型，MIT）在本地 6GB 显存的 Windows 机器上跑起来，
并自建一套**模仿 acemusic.ai 官方创作平台**的深色三栏 Web UI，额外融合一个**外部 LLM** 做提示词润色。

一句话架构：

```
Vue3 前端  ──HTTP/SSE──▶  webui 桥接层(FastAPI)  ──HTTP──▶  ACE-Step API :8001  ──▶  2B DiT / VAE
   :8187                       │
                               ├─▶ 外部 OpenAI 兼容 LLM（润色「灵感」→ caption/lyrics/metas）
                               └─▶ SQLite 作品库 + data/audio 音频落盘
```

**两条铁律**：

1. **不使用、不启动、不安装 Gradio 前端**（上游自带的那个 `uv run acestep` 页面）。已实测：`acestep-api` 在 gradio 包缺失时仍可正常导入并注册 43 条路由。
2. **不修改 `acestep/` 上游源码**（`webui/`、`studio/` 是我们自己的代码）。

---

## 2. 硬件与硬约束（决定了 UI 必须诚实地体现限制）

| 项目 | 本机实际情况 | 对产品的约束 |
|---|---|---|
| GPU | RTX 3060 Laptop **6GB**（Tier 3） | 只能用 **2B** DiT（turbo/sft/base）；**XL 4B 不可用** |
| 内存 | 15.7GB | 全 CPU offload 时避免同时开大程序 |
| 后端 | 必须 `pt`（PyTorch） | **vLLM / nano-vllm 不可用**，UI 不暴露该选项 |
| 内置 5Hz LM | 默认关闭（≤6GB 官方即关） | `thinking=true` / `sample_query` / `use_format` / CoT **全部会报错**（`RuntimeError: 5Hz LM init failed`） |
| 单次时长 | ≈ **8 分钟**上限 | 时长滑块 10–480s |
| 批量 | **1–2** | batch 选择器只给 1/2 |
| Python | 3.12（conda 环境在 `env/`） | 不要用 Miniconda base 的 3.14 |
| 磁盘 | 模型约 10GB | 装完预计占 10–15GB |

**所有 metadata（BPM/调性/拍号/时长/歌词语言）一律由外部 LLM 或用户提供**，不得依赖内置 LM。

---

## 3. 目录结构与职责

```
D:\OpenACE-Step\
├── acestep\                     # ★上游源码：只读，永不修改
├── env\                         # conda 环境（conda create -p .\env python=3.12）
├── checkpoints\                 # 模型权重（自动下载，不入库）
├── data\                        # 运行数据（不入库）
│   ├── library.db               #   SQLite 作品库
│   └── audio\                   #   生成/上传音频，按 YYYY-MM-DD 分目录
├── webui\                       # ★我们的桥接服务（FastAPI）
│   ├── backend_launch.py        #   ★无头后端启动器：注入 INT8 量化后启动上游 API（P0 ✅）
│   ├── server.py                #   app 工厂 + lifespan + CORS（P1 ✅）
│   ├── config.py                #   .env 读取与 Settings（P1 ✅）
│   ├── client.py                #   ACE-Step :8001 客户端（提交/查询/下载）（P1 ✅）
│   ├── jobs.py                  #   任务提交、轮询、SSE 事件广播（P1 ✅）
│   ├── store.py                 #   SQLite tracks 表 CRUD（P1 ✅）
│   ├── audio.py                 #   音频落盘 + HTTP Range 解析（P1 ✅）
│   ├── routes.py                #   /api/health|library|generate|tracks|events（P1 ✅）
│   ├── routes_audio.py          #   /api/audio/{id} 流式播放（P1 ✅）
│   ├── schemas.py               #   请求模型 + 上游 payload 组装（P1 ✅）
│   ├── selftest_bridge.py       #   桥接层端到端自检（P1 ✅）
│   ├── tasks.py                 #   task_type 参数组装（P5）
│   └── llm.py                   #   外部 OpenAI 兼容 LLM：润色/扩写（P3）
├── studio\                      # ★Vue 3 + Vite 前端
│   ├── src\
│   │   ├── views\               #   创作页 / 作品库 / 设置
│   │   ├── components\          #   左导航、播放器、波形选区、参数抽屉、作品卡
│   │   ├── stores\              #   Pinia：player / tasks / library
│   │   ├── api\                 #   接口封装
│   │   └── styles\tokens.css    #   设计 token（唯一配色来源）
│   └── dist\                    #   构建产物（生产由 webui 托管，不入库）
├── logs\                        # 运行日志（不入库）
├── .env                         # 本地配置（不入库）；示例见 .env.example.local
├── AGENT.md                     # 本文件
├── PLAN.md                      # 分级开发计划与验收标准
├── install_env.cmd              # 一键建 conda 环境 + 装依赖
├── start_all.cmd                # 后端 + 桥接 + 打开浏览器
├── start_backend.cmd            # 只起 ACE-Step API :8001
├── start_studio.cmd             # 只起桥接 :8187
├── selftest.py                  # 端到端自检（起服务→出一首→验文件）
└── requirements-headless.txt    # 由 requirements.txt 去掉 gradio 生成
```

命名沿用 `D:\OpenTTS`、`D:\OpenMOSS` 的习惯：`env/` 放环境、`webui/` 放 Python 服务、前端独立目录、`start_*.cmd` 一键启动、`selftest.py` 自检。

---

## 4. 技术栈与端口

| 层 | 选型 |
|---|---|
| 前端 | Vue 3 + Vite + TypeScript + Pinia + Vue Router + Tailwind CSS v4（配色用 CSS 变量） |
| 波形/选区 | WaveSurfer.js |
| 桥接 | Python 3.12 + FastAPI + uvicorn + httpx + sqlite3（标准库）+ python-dotenv |
| 推理 | 上游 `acestep.api_server`（端口 8001，`workers=1`，内存队列） |
| 审查 | `ocr`（alibaba/open-code-review） |

| 端口 | 用途 | 对外 |
|---|---|---|
| **8001** | ACE-Step API | 只允许本机桥接调用 |
| **8187** | 桥接 + 托管前端 dist | 浏览器访问入口 |
| 5173 | Vite 开发服务器 | 仅开发时 |

不要占用：`8188`/`3000`（OpenMOSS）、`8189`/`3100`（OpenTTS）。

---

## 5. 视觉规范（取自 acemusic.ai/create 截图实采样）

深色、纯黑底、大圆角、单色强调蓝。**所有色值只写在 `studio/src/styles/tokens.css`**，组件里禁止硬编码颜色。

> 色值来源：对用户提供的 acemusic.ai/create 截图做**逐像素采样**得出（官方 `/create/` 未登录会跳 `/signup/`）。
> 如需核对官方最新样式：用 computer-use 工具在已登录的浏览器里打开该页面取计算样式；**拿不到或存在歧义时直接问用户**，不要自行发挥。

| Token | 值 | 用途 |
|---|---|---|
| `--bg` | `#000000` | 页面底色（面板之间的间隙） |
| `--surface` | `#101010` | 面板/卡片底 |
| `--surface-2` | `#1d1d1d` | 输入框、搜索框、hover、选中导航 |
| `--border` | `rgba(255,255,255,.06)` | 分隔线、卡片描边 |
| `--accent` | `#2950ff` | 主按钮、选中态、进度 |
| `--accent-hover` | `#3d5fff` | hover |
| `--accent-soft` | `rgba(41,80,255,.14)` | 选中背景、标签底 |
| `--text-1` | `#ffffff` | 标题/主文案 |
| `--text-2` | `#bababa` | 次级文案、导航 |
| `--text-3` | `#8a8a8a` | 说明文字 |
| `--text-4` | `#6a6a6a` | 占位符、弱化信息 |
| `--danger` | `#ff4d4f` | 错误 |
| `--success` | `#22c55e` | 成功 |

- 圆角：面板 `28px`、卡片 `16px`、输入框 `16px`、按钮 `999px`（胶囊）
- 间距：页面外距 `16px`，面板间 `16px`，面板内 `20–24px`
- 栏宽：左导航 `290px`｜中间创作区 `558px`｜右作品库自适应；底部播放条高 `64px`
- 字体：`Inter, system-ui, "PingFang SC", "Microsoft YaHei", sans-serif`；标题 600，正文 400/500
- 动效：`150–220ms ease-out`，只做透明度/位移，不做花哨特效
- 语言：**仅简体中文**（不接 i18n 框架，文案直接写死中文）

---

## 6. 功能范围（做 / 不做）

### 要做（一次做全，分阶段交付）

1. **灵感**：一句话 → LLM 扩写 caption/lyrics/BPM/调性/时长 → 出歌
2. **自定义**：caption、lyrics、BPM、调性、拍号、时长、步数、Shift、seed、batch
3. **翻唱**：上传源音频 → `task_type=cover` + `audio_cover_strength`
4. **局部重绘**：波形拖选区 → `task_type=repaint` + `repainting_start/end` + `chunk_mask_mode=explicit`
5. **混搭/加层**：`task_type=lego` / `complete`（切 base 模型）
6. **分轨提取**：`task_type=extract`（12 种音轨）
7. **上传音频**：入库、BPM/调性检测（librosa）、元数据编辑
8. **作品库**：收藏、搜索、按「今天/更早」分组、删除、下载
9. **播放器**：进度、音量、循环、上一首/下一首、当前曲目信息
10. **LLM 润色**：任意文本一键润色/扩写/翻译，参数可预览再应用

### 明确不做

- ❌ Gradio 自带 UI
- ❌ MCP、ACE Studio、开发者中心、探索页、升级/账号体系（官方平台才有的东西）
- ❌ 云端服务、多人协作、支付
- ❌ LoRA 训练界面（6GB 跑不动训练，只在文档里说明）
- ❌ LRC 时间戳 / 质量评分（依赖已关闭的 5Hz LM，二期再议）
- ❌ 图/视频配歌（需要视觉模型，二期再议）

---

## 7. 环境与常用命令

```cmd
:: 环境
conda activate D:\OpenACE-Step\env

:: 后端（无头推理服务，带 INT8 量化；也可直接双击 start_backend.cmd）
cd /d D:\OpenACE-Step
set "PATH=D:\OpenACE-Step\tools\ffmpeg\bin;%PATH%"
python webui\backend_launch.py --host 127.0.0.1 --port 8001

:: 桥接服务（:8187；开发时加 --reload）
cd /d D:\OpenACE-Step
python -m webui.server
:: 桥接自检
python -m webui.selftest_bridge

:: 前端开发
cd /d D:\OpenACE-Step\studio
npm run dev          :: http://127.0.0.1:5173 ，代理 /api 到 :8187
npm run build        :: 产物 dist/ 交给桥接托管

:: 自检
python selftest.py
```

后端启动后可先验证：

```cmd
curl http://127.0.0.1:8001/health
curl http://127.0.0.1:8001/v1/models
```

### 网络与代理（重要）

本机代理端口 **7890**（HTTP/HTTPS）。**直连失败时一律走代理**，不要在没有网络的情况下反复重试或改用其他镜像。

```cmd
:: 命令行临时启用（当前窗口有效）
set HTTP_PROXY=http://127.0.0.1:7890
set HTTPS_PROXY=http://127.0.0.1:7890
set NO_PROXY=127.0.0.1,localhost,::1

:: pip
pip install --proxy http://127.0.0.1:7890 -r requirements-headless.txt

:: git
git -c http.proxy=http://127.0.0.1:7890 clone <url>

:: 下载模型（huggingface / modelscope 都认这两个变量）
set HTTP_PROXY=http://127.0.0.1:7890
set HTTPS_PROXY=http://127.0.0.1:7890
```

注意事项：
- **必须同时设 `NO_PROXY=127.0.0.1,localhost`**，否则桥接层访问本机 `:8001` 会被代理拦掉。
- 上游 `acestep_v15_pipeline.py`（Gradio 入口）会主动清空 proxy 变量；我们走的是 `acestep.api_server`，**不受影响**，但排查网络问题时不要被该行为误导。
- 代理只解决「访问外网」；本机服务之间永远直连。

---

## 8. 编码规范

### Python（`webui/`）
- 每个模块、类、公开函数**必须有中文 docstring**（说明用途 + 参数 + 返回 + 抛错）
- 类型注解齐全；函数 ≤ 50 行、模块 ≤ 150 行（超过就拆）
- 只用标准库 + fastapi/uvicorn/httpx/python-dotenv/librosa；**不引入 ORM**，sqlite3 手写
- 错误处理：自定义异常类 + `HTTPException`；**禁止裸 `except:`**
- 日志用 `logging`（不要 `print`），`logs/` 下按天滚动
- 对外 JSON 一律 `{code, message, data}` 信封；时间戳毫秒
- 上游 API 的错误必须翻译成可读中文再返回给前端

### Vue / TypeScript（`studio/`）
- `<script setup lang="ts">`；组合式 API
- 组件 ≤ 200 行，超过就拆子组件；`views/` 只做编排，逻辑进 `stores/`
- 所有请求走 `src/api/`，组件里**不许出现 `fetch`**
- 颜色/圆角/间距一律用 token 变量；禁止魔法数字色值
- 交互必须有 loading / empty / error 三态

### Git 提交信息（Conventional Commits，中文正文）
```
feat(webui): 新增任务提交与 SSE 进度推送
fix(studio): 修复播放器切歌后进度条不重置
docs(agent): 补充 aliocr 审查流程
chore(env): 生成 requirements-headless.txt
```
- 一个提交只做一件事；提交前必须 `git status` 确认没有把 `data/`、`checkpoints/`、`.env`、`node_modules/` 加进来

---

## 9. 代码审查流程（每完成一个功能必须执行）

审查工具：**aliocr** = `alibaba/open-code-review`，CLI 名为 `ocr`。

> 本机现状：`ocr v1.14.9` **已安装并已配置 provider**（配置在 `%USERPROFILE%\.opencodereview\config.json`），直接可用，无需重装。
> ⚠️ 该配置**只服务于代码审查**；其中的 Base URL / API Key **禁止**被当作本项目业务 LLM 的配置复用。

1. **一次性准备**（阶段 0 完成，本机已完成）
   ```cmd
   npm install -g @alibaba-group/open-code-review
   ocr config provider      :: 选 OpenAI 兼容 provider，填 Base URL / API Key / 模型
   ocr config model
   ```
2. **每个功能实现完成后**，在 `D:\OpenACE-Step` 根目录执行：
   ```cmd
   ocr review --format json --output .ocr\review-<阶段>-<功能>.json
   ```
   （默认审查 workspace 中 staged/unstaged/untracked 的改动，正好对应「未提交的功能」）
3. **逐条处理**：blocker / 高危必须修；中低危要么修，要么在提交信息或 `.ocr/NOTES.md` 里写明理由
4. **复跑**，直到没有 blocker
5. **提交**到本地 git
6. 需要回看某次提交：`ocr review --commit <sha>`

> `.ocr/` 目录加入 `.gitignore`；`review-*.json` 只作本地留档。
> 提交前**不许**跳过审查步骤；审查未通过不许 `git commit`。

---

## 10. 安全与隐私

- `.env` 永不入库；`.env.example.local` 只放占位符
- **业务 LLM 的 Base URL / Key / 模型名由用户提供**，只写入 `.env`；代理不得自行猜测、拼接或从其他工具（如 `ocr` 的 `config.json`）复制凭据
- LLM API Key 只在桥接层使用，**不下发给前端**
- 用户上传的音频只存本机 `data/`，不外传任何第三方（除用户自己配置的 LLM 文本请求）
- 桥接默认只监听 `127.0.0.1`；如需局域网访问显式改配置并提示风险
- 上游 API 的音频路径是服务器绝对路径，前端只能通过 `/api/audio/{id}` 访问，禁止直接透出

---

## 11. 已知坑（踩过的，别再踩）

| 坑 | 结论 |
|---|---|
| `pip install -r requirements.txt` 会拉 gradio | 用 `requirements-headless.txt`（删掉 gradio 行） |
| **torch cu128 直连下载会在 ~2GB 处断流** | 别硬等：`curl -L -C -` 断点续传 + 7890 代理，再 `pip install <本地whl>`；PyPI 其余包走清华镜像（25MB/s） |
| PyPI 元数据解析卡住（CPU 极低、临时目录不涨） | 换 `-i https://pypi.tuna.tsinghua.edu.cn/simple`，别走代理 |
| **`ACESTEP_OFFLOAD_DIT_TO_CPU=true` 第二次生成必崩** | `c10.dll` 访问冲突（0xC0000005）；保持 `false` |
| **上游 API 不传 `quantization`** | 6GB 卡必须 INT8，否则 DiT 占满显存、VAE 只能 CPU 解码（一首 15s 卡 500s+）；用 `webui/backend_launch.py` 注入 `int8_weight_only` |
| **没有 ffmpeg 就导不出 mp3/aac/opus** | 用便携版放进 `tools/ffmpeg/bin`（`start_backend.cmd` 已自动加 PATH），约 318MB，已 gitignore |
| `nano-vllm` 是本地包 | pip 需手动 `pip install -e acestep/third_parts/nano-vllm`；本机走 pt 后端，可不装 |
| Python 3.12 无 flash-attn（仅 cp311 轮子） | 关掉 Flash Attention，接受速度损失 |
| `torchao 0.16` 与 `torch 2.7.1` 版本告警 | 无害（只是跳过 cpp 扩展）；不要随意升级 torchao |
| `thinking=true` / `sample_query` 在无 LM 时报错 | 前端永远传 `thinking=false`，灵感由外部 LLM 完成 |
| 上游 `release_task` 是内存队列 | 桥接必须 `workers=1`，且自己的作品库要落 SQLite |
| `git clone github.com` 本机会卡死 | 用镜像/代理（`gh-proxy.com`），或直接下载 tarball |
| base 模型才支持 extract/lego/complete | UI 要按当前 DiT 能力灰掉不支持的 tab |

---

## 12. 分阶段计划

详细验收标准见 **[PLAN.md](PLAN.md)**。总原则：**一次只推进一个阶段，每阶段结束都要能运行 + 通过 aliocr + 提交**。

| 阶段 | 主题 | 状态 |
|---|---|---|
| P0 | 环境、conda、后端跑通、git/aliocr 就绪 | ✅ |
| P1 | 桥接层核心（提交任务/轮询/落盘/音频代理） | ⬜ |
| P2 | 前端骨架与视觉还原（三栏 + 播放器壳） | ⬜ |
| P3 | 创作主流程（灵感 + 自定义 + 进度 + 结果） | ⬜ |
| P4 | 作品库 / 收藏 / 搜索 / 上传 | ⬜ |
| P5 | 高级编辑（翻唱 / 重绘 / 混搭 / 分轨） | ⬜ |
| P6 | 打磨（设置页、错误处理、性能、文档） | ⬜ |
