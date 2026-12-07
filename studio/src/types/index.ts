/**
 * 领域类型定义。
 *
 * 字段与桥接层接口保持一致（`webui/schemas.py:serialize_track`）。
 * `title` / `cover` 是 UI 侧派生字段，在 `src/api/mappers.ts` 里由 caption / id 计算。
 */

/** 作品状态：与桥接层 store.STATUS_* 一致 */
export type TrackStatus = 'queued' | 'running' | 'succeeded' | 'failed'

/**
 * 创作模式的唯一清单：主分段四个 + 「高级」里的三个。
 * 分段控件只展示前四个，后三个从「高级」菜单进入（`PRIMARY_MODES`）。
 */
export const CREATE_MODES = [
  'inspiration',
  'custom',
  'cover',
  'repaint',
  'extract',
  'lego',
  'complete',
] as const

/** 创作模式：灵感 / 自定义 / 翻唱 / 重绘 / 分轨 / 加层 / 续写 */
export type CreateMode = (typeof CREATE_MODES)[number]

/** 主分段展示的四个模式（顺序即界面顺序）；类型约束保证不会漏进 CREATE_MODES */
export const PRIMARY_MODES: readonly CreateMode[] = ['inspiration', 'custom', 'cover', 'repaint']
/** 「高级」菜单里的三个模式（需要 base 模型） */
export const ADVANCED_MODES: readonly CreateMode[] = ['extract', 'lego', 'complete']

/** 生成任务类型：与桥接层 task_type 对齐 */
export type TaskType = 'text2music' | 'cover' | 'repaint' | 'extract' | 'lego' | 'complete'

/** 可提取 / 可加层的音名（上游固定词表，见 webui/stems.py） */
export type StemName =
  | 'woodwinds'
  | 'brass'
  | 'fx'
  | 'synth'
  | 'strings'
  | 'percussion'
  | 'keyboard'
  | 'guitar'
  | 'bass'
  | 'drums'
  | 'backing_vocals'
  | 'vocals'

/** 音轨名 → 中文名（与桥接层 stems.TRACK_LABELS 一致） */
export const STEM_LABELS: Record<StemName, string> = {
  woodwinds: '木管',
  brass: '铜管',
  fx: '音效',
  synth: '合成器',
  strings: '弦乐',
  percussion: '打击乐',
  keyboard: '键盘',
  guitar: '吉他',
  bass: '贝斯',
  drums: '鼓',
  backing_vocals: '和声',
  vocals: '主唱',
}

/** 音轨名清单（顺序与上游一致） */
export const STEM_NAMES = Object.keys(STEM_LABELS) as StemName[]

/** 一次最多提取几条（与桥接层 stems.MAX_STEMS_PER_REQUEST 一致） */
export const MAX_STEMS_PER_REQUEST = 6

/** 来源：模型生成 / 用户上传 */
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
  /** 缩略图占位编号 1..6（没有真实封面时的渐变占位） */
  cover: number
  /** 分轨结果：同一次提取的多条音轨共享 group_id，stem_name 是这条轨的音轨名 */
  group_id: string | null
  stem_name: StemName | null
  /** 是否有歌词时间轴（LRC） */
  has_lrc: boolean
  /** LRC 纯文本地址；没有时为 null */
  lrc_url: string | null
}

/** 导出内容勾选项 */
export interface ExportOptions {
  audio: boolean
  info: boolean
  params: boolean
  lrc: boolean
}

/** 一个模型的可用性与能力（桥接层 /api/models） */
export interface ModelInfo {
  name: string
  label: string
  loaded: boolean
  /** 上游声明的 supported_task_types */
  tasks: string[]
}

/** 模型状态：已加载哪个、是否正在切换、上次切换的错误 */
export interface ModelsState {
  loaded: string | null
  warming: string | null
  last_error: string | null
  models: ModelInfo[]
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
  /** 小显存机型只有 2B turbo 真正可用（XL 权重放不下） */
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
  /** 任务类型：默认 text2music */
  task_type?: TaskType
  /** 翻唱/重绘的源音频素材 id */
  src_asset_id?: string | null
  /** 参考音频素材 id（风格参考，可选） */
  reference_asset_id?: string | null
  /** 翻唱还原强度 0–1：越高越接近原曲 */
  audio_cover_strength?: number
  /** 重绘区间（秒） */
  repainting_start?: number | null
  repainting_end?: number | null
  /** 重绘强度 0–1：越高改动越大 */
  repaint_strength?: number
  /** 分轨 / 加层用的音轨名 */
  track_name?: StemName | null
}

/** 翻唱/重绘用的输入素材（POST /api/assets 返回） */
export interface AudioAsset {
  id: string
  filename: string
  format: string
  /** 秒；读不出来时为 null */
  duration: number | null
  size: number | null
  /** 素材音频流地址（带 Range，可直接喂给播放器/波形） */
  url: string
}

/** 本机显卡信息（桥接层用 nvidia-smi 探测，不初始化 CUDA） */
export interface GpuInfo {
  available: boolean
  name: string | null
  memory_gb: number | null
  source: string
}

/** 桥接服务健康信息 */
export interface HealthInfo {
  bridge: string
  backend_base: string
  max_duration: number
  max_batch: number
  gpu?: GpuInfo
  backend: { status?: string; error?: string; [key: string]: unknown }
  llm: { configured: boolean; model: string | null }
}
