/**
 * 桥接层返回体 → 前端 Track 的映射。
 *
 * 桥接层只给「事实字段」（caption/lyrics/状态/地址），标题与封面留给 UI 派生：
 * - title：有结构化歌词时取首行歌词，否则截断 caption
 * - cover：按 id 稳定散列到 1..6 的占位渐变（有真实封面时用图片）
 */

import { CREATE_MODES, type CreateMode, type StemName, type Track, type TrackSource, type TrackStatus } from '@/types'

/** `GET /api/library` 里单条记录的原始形状 */
export interface RawTrack {
  id: string
  status: TrackStatus
  mode?: string | null
  task_type?: string | null
  /** 上传接口会给文件名派生的标题；其它来源没有，由前端从歌词/描述派生 */
  title?: string | null
  caption?: string | null
  lyrics?: string | null
  bpm?: number | null
  key_scale?: string | null
  time_signature?: string | null
  duration?: number | null
  model?: string | null
  seed?: string | number | null
  error?: string | null
  favorite?: boolean | number | null
  created_at?: number | null
  audio_url?: string | null
  download_url?: string | null
  /** 真实封面地址（带 ?v=版本号）；后端尚未出封面时缺省/为 null */
  cover_url?: string | null
  source?: string | null
  /** 分轨结果的分组 id 与音轨名 */
  group_id?: string | null
  stem_name?: string | null
  /** 歌词时间轴 */
  has_lrc?: boolean | null
  lrc_url?: string | null
}

const MAX_TITLE = 24

/** 上游模型 ID → 展示名（未知 ID 原样显示） */
const MODEL_LABELS: Record<string, string> = {
  'acestep-v15-turbo': 'ACE-Step v1.5 Turbo',
  'acestep-v15-sft': 'ACE-Step v1.5 SFT',
  'acestep-v15-base': 'ACE-Step v1.5 Base',
  'acestep-v15-xl': 'ACE-Step v1.5 XL',
}

function modelLabel(model: string | null | undefined): string | null {
  if (!model) return null
  return MODEL_LABELS[model] ?? model
}

/** 从歌词里取第一行「唱词」（跳过 [Verse] 这类结构标签） */
function firstLyricLine(lyrics: string): string {
  const line = lyrics
    .split('\n')
    .map((item) => item.trim())
    .find((item) => item.length > 0 && !item.startsWith('['))
  return line ?? ''
}

/** 派生短标题 */
function deriveTitle(raw: RawTrack): string {
  // 上传接口会显式给标题（文件名），优先用它
  const explicit = (raw.title ?? '').trim()
  if (explicit) return explicit.length > MAX_TITLE ? `${explicit.slice(0, MAX_TITLE)}…` : explicit
  const lyricLine = firstLyricLine(raw.lyrics ?? '')
  const source = lyricLine || (raw.caption ?? '').trim()
  if (!source) {
    if (raw.status === 'failed') return '生成失败'
    if (raw.status === 'queued' || raw.status === 'running') return '生成中…'
    return '未命名作品'
  }
  return source.length > MAX_TITLE ? `${source.slice(0, MAX_TITLE)}…` : source
}

/** 按 id 稳定散列到 1..6 */
function coverIndex(id: string): number {
  let hash = 0
  for (let index = 0; index < id.length; index += 1) {
    hash = (hash * 31 + id.charCodeAt(index)) % 6
  }
  return hash + 1
}

/** 归一化一条记录 */
export function toTrack(raw: RawTrack): Track {
  const seed = raw.seed
  // seed 可能是空串或非数字（老数据/脏数据）：转不出有限数字就当没有，避免 UI 显示 NaN
  const seedNumber = seed === null || seed === undefined || seed === '' ? null : Number(seed)
  const seedValue = seedNumber !== null && Number.isFinite(seedNumber) ? seedNumber : null
  const rawMode = (raw.mode ?? '').trim()
  return {
    id: raw.id,
    status: raw.status,
    // 桥接层现在会落 cover/repaint/extract/lego/complete，别再一律塌成 custom
    mode: (CREATE_MODES as readonly string[]).includes(rawMode) ? (rawMode as CreateMode) : 'custom',
    task_type: raw.task_type ?? 'text2music',
    title: deriveTitle(raw),
    caption: (raw.caption ?? '').trim(),
    lyrics: raw.lyrics ?? '',
    bpm: raw.bpm ?? null,
    key_scale: raw.key_scale ?? '',
    time_signature: raw.time_signature ?? '',
    duration: raw.duration ?? 0,
    model: modelLabel(raw.model),
    seed: seedValue,
    error: raw.error ?? null,
    favorite: Boolean(raw.favorite),
    created_at: raw.created_at ?? Date.now(),
    audio_url: raw.audio_url ?? null,
    download_url: raw.download_url ?? null,
    cover_url: raw.cover_url ?? null,
    source: (raw.source === 'upload' ? 'upload' : 'generate') as TrackSource,
    cover: coverIndex(raw.id),
    group_id: raw.group_id ?? null,
    stem_name: (raw.stem_name as StemName | null | undefined) ?? null,
    has_lrc: Boolean(raw.has_lrc),
    lrc_url: raw.lrc_url ?? null,
  }
}
