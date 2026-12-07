/**
 * 统一 HTTP 封装：前端只允许通过这里访问 `/api/**`（组件里不出现 fetch）。
 *
 * 错误一律翻译成可读中文，并按「连不上桥接 / 超时 / HTTP 错误」区分，
 * 供 UI 展示可操作的提示（例如「先运行 start_studio.cmd」）。
 */

const DEFAULT_TIMEOUT_MS = 30_000
/** 提交生成是同步返回的（提交即返回 task_id），但后端排队时可能慢一点 */
const SUBMIT_TIMEOUT_MS = 60_000

export class ApiError extends Error {
  /** HTTP 状态码；0 表示连不上 / 超时 */
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  timeoutMs?: number
  /** 超时时的提示语（上传/生成这类耗时接口可以给更贴切的文案） */
  timeoutHint?: string
}

/** 把 FastAPI 的 detail 转成一行中文（pydantic 422 时 detail 是对象数组） */
function formatDetail(detail: unknown, status: number): string {
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (item as { msg?: string } | null)?.msg)
      .filter((item): item is string => Boolean(item))
    if (messages.length > 0) return `请求参数不合法：${messages.join('；')}`
  }
  return `请求失败（HTTP ${status}）`
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, timeoutMs = DEFAULT_TIMEOUT_MS, timeoutHint } = options
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetch(path, {
      method,
      signal: controller.signal,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
    const text = await response.text()
    let parsed: unknown = null
    try {
      parsed = text ? JSON.parse(text) : null
    } catch {
      parsed = null
    }
    if (!response.ok) {
      const detail = (parsed as { detail?: unknown } | null)?.detail
      throw new ApiError(formatDetail(detail, response.status), response.status)
    }
    if (parsed === null) {
      throw new ApiError('桥接服务返回了非 JSON 内容', response.status)
    }
    return parsed as T
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new ApiError(timeoutHint ?? '请求超时：推理后端可能正在预热，稍后再试', 0)
    }
    throw new ApiError('无法连接桥接服务（127.0.0.1:8187），请先运行 start_studio.cmd', 0)
  } finally {
    clearTimeout(timer)
  }
}

/** GET 一个 JSON 接口 */
export function apiGet<T>(path: string): Promise<T> {
  return request<T>(path)
}

/** POST 一个 JSON 接口 */
/** POST 一个 JSON 接口；timeoutHint 用于覆盖默认的超时文案 */
export function apiPost<T>(
  path: string,
  body: unknown,
  timeoutMs?: number,
  timeoutHint?: string,
): Promise<T> {
  return request<T>(path, {
    method: 'POST',
    body,
    timeoutMs: timeoutMs ?? SUBMIT_TIMEOUT_MS,
    timeoutHint,
  })
}

/** GET 一个纯文本接口（例如 LRC 歌词），错误仍翻译成中文 */
export async function apiGetText(path: string): Promise<string> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), DEFAULT_TIMEOUT_MS)
  try {
    const response = await fetch(path, { signal: controller.signal })
    const text = await response.text()
    if (!response.ok) {
      let detail: unknown = null
      try {
        detail = (JSON.parse(text) as { detail?: unknown }).detail
      } catch {
        detail = null
      }
      throw new ApiError(formatDetail(detail, response.status), response.status)
    }
    return text
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new ApiError('读取歌词超时，稍后再试', 0)
    }
    throw new ApiError('无法连接桥接服务（127.0.0.1:8187），请先运行 start_studio.cmd', 0)
  } finally {
    clearTimeout(timer)
  }
}

/** PUT 一个 JSON 接口（设置类，立即生效） */
export function apiPut<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: 'PUT', body })
}

/** PATCH 一个 JSON 接口（部分更新，例如作品元数据） */
export function apiPatch<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: 'PATCH', body })
}

/** DELETE 一个接口 */
export function apiDelete<T>(path: string): Promise<T> {
  return request<T>(path, { method: 'DELETE' })
}
