/**
 * LLM 润色接口：把一句话灵感扩写成结构化音乐参数。
 *
 * 未配置 LLM 时桥接层返回 503（中文提示），调用方应当降级为「直接手填/直接生成」，
 * 不能阻塞出歌（P3 验收项）。
 */

import { apiPost, ApiError } from '@/api/client'
import type { PolishResult } from '@/types'

/** 请求润色；失败时抛出 ApiError（status=503 表示润色服务未配置） */
export function polishInspiration(text: string, durationHint?: number): Promise<PolishResult> {
  return apiPost<PolishResult>('/api/llm/polish', {
    text,
    duration_hint: durationHint ?? null,
  })
}

/** 判断错误是否是「润色服务不可用」（可降级继续出歌：未配置 503 / 桥接未启动 0 / 旧版桥接无此路由 404） */
export function isLlmUnavailable(error: unknown): boolean {
  return error instanceof ApiError && (error.status === 503 || error.status === 0 || error.status === 404)
}
