/**
 * 页面设置接口：LLM（润色）与图片模型（封面）的配置，可热改、无需重启。
 *
 * 密钥不回传：后端只返回 `has_key` 与 `hint`（后 4 位）。
 * PUT 语义：`api_key: null` = 不修改，`""` = 清空，其它 = 覆盖。
 */

import { apiGet, apiPost, apiPut } from '@/api/client'
/** 单个服务（LLM / 图片）的脱敏视图 */
export interface ServiceConfig {
  base_url: string
  model: string
  timeout: number
  has_key: boolean
  /** 已保存密钥的尾部提示，如 `sk-…a1b2`；没有密钥时为空串 */
  hint: string
  /** 是否已具备调用条件 */
  ready: boolean
}

export interface SettingsView {
  llm: ServiceConfig
  image: ServiceConfig & { path: string }
}

/** 保存时可提交的字段（密码类字段用 null 表示「保持不变」） */
export interface ServicePatch {
  base_url?: string
  model?: string
  timeout?: number
  api_key?: string | null
  path?: string
}

export interface SettingsPatch {
  llm?: ServicePatch
  image?: ServicePatch
}

/** 连通性测试结果 */
export interface ProbeResult {
  ok: boolean
  message: string
}

export interface TestResult {
  llm: ProbeResult
  image: ProbeResult
}

/** 读取当前设置（密钥已脱敏） */
export function fetchSettings(): Promise<SettingsView> {
  return apiGet<SettingsView>('/api/settings')
}

/** 保存设置（后端会热生效并返回最新脱敏视图） */
export function saveSettings(patch: SettingsPatch): Promise<SettingsView> {
  return apiPut<SettingsView>('/api/settings', patch)
}

/** 探测两个服务连通性；传 override 时按「当前表单值」探测（不落盘） */
export function testConnections(override?: SettingsPatch): Promise<TestResult> {
  return apiPost<TestResult>('/api/settings/test', override ?? {})
}

/** 供其它模块判断是否需要提示用户去配置 */
export async function isLlmConfigured(): Promise<boolean> {
  try {
    const view = await fetchSettings()
    return view.llm.ready
  } catch {
    return false
  }
}
