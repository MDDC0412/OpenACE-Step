# 代码审查记录（aliocr）

> 工具：`ocr`（alibaba/open-code-review，本机已安装 v1.14.9）
> 流程：每个阶段实现完成 → `ocr review --format json --output .ocr/review-<阶段>.json` → 修复 blocker/high/medium → 复跑 → 提交。
> 说明：`.ocr/` 目录不入库（含原始 JSON 报告），本文件只记录结论与豁免理由。

---

## P0 · 环境与无头后端

| 轮次 | 结论 | 处理 |
|---|---|---|
| 1 | 4 findings（全 low） | 修复 `assert` 校验、异常覆盖、`.gitignore` 编码损坏 |
| 2 | 3 findings（1 medium） | 修复量化参数大小写/位置参数判断、`.gitignore` 末尾换行 |
| 3 | 5 findings（2 medium） | 加入 `functools.wraps`、启动期校验量化值、`inspect.signature` 判断参数是否已提供 |
| 4 | 3 findings（1 medium） | 修复 `.env` 读取时机（先加载再读 `ACESTEP_QUANTIZATION`） |
| 5 | 1 finding（low） | 修复 `query_result` 返回结构校验 |

**结果：0 high / 0 medium。**

---

## P1 · 桥接层

| 轮次 | 结论 | 处理 |
|---|---|---|
| 1 | 20 findings（**2 high** / 11 medium / 7 low） | 修复：任务异常未被取回、后端结果无 `format` 字段、SSE 订阅时序、`parse_result_files` 结构校验、下载空路径、音频后缀校验（防路径穿越）、`resolve()` 统一、轮询容错、同步写盘阻塞事件循环、删除运行中任务、批量多文件、task_type 未实现 |
| 2 | 17 findings（8 medium / 9 low） | 修复：JobManager 无 shutdown、数值配置未做范围校验、`done` 非终止事件、SSE 无总超时、删除不取消轮询、`_poll` 未捕获非 `BackendError`、删除顺序与占用、兄弟作品先置 succeeded |
| 3 | 10 findings（**1 high** / 4 medium / 5 low） | 修复：兄弟文件保存失败错误归因到主作品、`unlink` 仅捕获 `PermissionError`、同步 SQLite 调用、外部 URL 会带 API Key、孤儿任务 SSE 永久 ping |
| 4 | 13 findings（8 medium / 5 low） | 修复：音频路由阻塞调用、`sqlite3.Error` 未捕获、后端地址从 HOST/PORT 推导、提交后本地写入失败、`cancel()` 不通知订阅者、删除时文件占用保留记录、SSE 先订阅后读快照、日志未配置 |
| 5 | （复跑验证） | 见下方豁免清单 |

**结果：0 high。medium 已全部修复。以下 low 级建议按理由豁免：**

| 位置 | 建议 | 豁免理由 |
|---|---|---|
| `webui/audio.py` 读取循环 | 文件在 `stat()` 与 `open()` 之间被替换时可能短读 | 单机本地服务，音频文件只由本服务写入且写完才入库；无法通过 HTTP 触发该竞态 |
| `webui/store.py` 每连接执行 `PRAGMA journal_mode=WAL` | 只需设置一次 | 该 PRAGMA 幂等且开销极小（<1ms），换来连接独立性；改成全局单例会引入并发与生命周期管理复杂度 |
| `webui/routes_audio.py` `stat()` 后文件可能被删 | TOCTOU | 已用 `resolve_audio_path` 限制在音频目录内；删除路径已改为先删文件再删记录，最坏情况是 404 |
| `webui/routes_events.py` 只检测 `running` 孤儿行 | `queued` 也可能成为孤儿 | `/api/generate` 先入库再提交，若进程在两步之间崩溃会留下 `queued` 行；属于极端窗口，P4 会在作品库做「一键修复孤儿任务」 |
| `webui/jobs.py` 兄弟作品事件只发给兄弟 id | 主作品订阅者收不到兄弟事件 | 属预期设计：每个作品独立 SSE；主作品的 `close` 已正常推送，P3 前端按 `library` 刷新即可 |

> 以上豁免均为「真实但影响可忽略或已由其他机制兜底」，非忽略缺陷。若后续出现相关问题，按行号回溯修复。
