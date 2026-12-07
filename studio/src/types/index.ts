/**
 * 领域类型定义。
 *
 * 字段与桥接层接口保持一致（`webui/schemas.py:serialize_track`）。
 * `title` / `cover` 是 UI 侧派生字段，在 `src/api/mappers.ts` 里由 caption / id 计算。
 */

/** 作品状态：与桥接层 store.STATUS_* 一致 */
export type TrackStatus = 'queued' | 'running' | 'succeeded' | 'failed'

/** 创作模式：灵感（LLM 扩写）/ 自定义（手填参数） */
export type CreateMode = 'inspiration' | 'custom'

/** 来源：模型生成 / 用户上传（P4） */
export type TrackSource = 'generate' | 'upload'

/** 一条作品记录 */
export interface Track {
  id: string
  status: TrackStatus
  mode: CreateMode
  task_type: string
  /** 短标题：优先生成歌词首行，其次 caption 截断 */
  title: string
  caption: string
  lyrics: string
  bpm: number | null
  key_scale: string
  time_signature: string
  /** 秒；未知时为 0 */
  duration: number
  model: string | null
  seed: number | null
  error: string | null
  favorite: boolean
  /** 毫秒时间戳 */
  created_at: number
  /** 音频流地址；未生成完成/失败时为 null */
  audio_url: string | null
  download_url: string | null
  /** 真实封面地址；null 表示用占位渐变 */
  cover_url: string | null
  source: TrackSource
  /** 缩略图占位编号 1..6（P4 换真实封面） */
  cover: number
}

/** 作品库筛选维度 */
export type LibraryFilter = 'all' | 'liked'

/** 作品库分组：今天 / 更早 */
export interface TrackGroup {
  key: 'today' | 'earlier'
  label: string
  tracks: Track[]
}

/** 模型下拉选项 */
export interface ModelOption {
  /** 上游模型 ID（/release_task 认的是 ID） */
  value: string
  label: string
  /** 本机 6GB 显存只有 2B turbo 真正可用 */
  available: boolean
  hint?: string
}

/** LLM 润色结果 */
export interface PolishResult {
  caption: string
  lyrics: string
  bpm: number | null
  key_scale: string
  time_signature: string
  duration: number
  language: string
  model: string
}

/** 提交生成的参数（POST /api/generate） */
export interface GeneratePayload {
  caption: string
  lyrics?: string
  mode: CreateMode
  bpm?: number | null
  key_scale?: string
  time_signature?: string
  duration?: number
  inference_steps?: number
  shift?: number
  seed?: number | null
  batch_size?: number
  model?: string
  /** 歌词语言（上游 vocal_language）：zh / en / ja …，留空用后端默认值 */
  vocal_language?: string
}

/** 桥接服务健康信息 */
export interface HealthInfo {
  bridge: string
  backend_base: string
  max_duration: number
  max_batch: number
  backend: { status?: string; error?: string; [key: string]: unknown }
  llm: { configured: boolean; model: string | null }
}
