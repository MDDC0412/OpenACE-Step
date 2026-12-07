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

/**
 * 判断是否是「润色不可用，但可以直接手填/直接出歌」的失败。
 *
 * 桥接层语义：503 = 未配置；502 = LLM 不可达/内容无法解析；0 = 桥接没启动；
 * 404 = 旧版桥接没有该路由。这些都是「换个方式也能干活」，应当降级而不是卡住。
 * 400（文本为空）属于用户输入问题，不降级。
 */
export function isLlmUnavailable(error: unknown): boolean {
  if (!(error instanceof ApiError)) return false
  return error.status === 0 || error.status === 404 || error.status >= 500
}
