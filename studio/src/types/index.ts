/**
 * 领域类型定义。
 * 字段与桥接层接口约定保持一致（见 docs/studio/HANDOFF-P2.md §2），
 * P3 接真实 /api 时只替换数据来源，组件不需要改。
 */

/** 作品状态：桥接层 /api/library 与 /api/tracks/{id} 的状态枚举 */
export type TrackStatus = 'queued' | 'running' | 'succeeded' | 'failed'

/** 创作模式：灵感（LLM 扩写）/ 自定义（手填参数） */
export type CreateMode = 'inspiration' | 'custom'

/** 一条作品记录（mock 阶段由 src/mocks/tracks.ts 提供） */
export interface Track {
  id: string
  status: TrackStatus
  mode: CreateMode
  task_type: string
  /** 短标题：接口未提供时由 caption 派生（P3 在 api 层做映射） */
  title: string
  caption: string
  lyrics: string
  bpm: number | null
  key_scale: string
  time_signature: string
  duration: number
  model: string | null
  seed: number | null
  error: string | null
  favorite: boolean
  /** 毫秒时间戳，与桥接层一致 */
  created_at: number
  audio_url: string
  download_url: string
  /** 来源：模型生成 / 用户上传 */
  source: 'generated' | 'uploaded'
  /** 缩略图占位编号 1..6（P3 换成真实封面 URL） */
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
  value: string
  label: string
  /** 本机 6GB 显存只有 2B turbo 真正可用，其余仅占位 */
  available: boolean
  hint?: string
}
