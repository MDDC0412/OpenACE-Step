/**
 * 模型状态接口。
 *
 * 6GB 显存只能常驻一个 DiT：turbo 做生成/翻唱/重绘，base 做分轨/加层/续写。
 * 切换由上游 `/v1/init` 完成（约 9 秒），桥接层负责串行化；前端在用户「要切换时」
 * 先把切换放后台，等提交时模型通常已就绪——这就是「无感切换」的实现方式。
 */

import { apiGet, apiPost } from '@/api/client'
import type { ModelsState } from '@/types'

/** 读模型清单与当前加载状态（桥接层每次都会去问上游，不走缓存） */
export function fetchModels(): Promise<ModelsState> {
  return apiGet<ModelsState>('/api/models')
}

/** 让桥接层在后台开始加载 `model`；立即返回，用 fetchModels 轮询进度 */
export function warmModel(model: string): Promise<{ warming: string | null; started: boolean }> {
  return apiPost('/api/models/warm', { model })
}
