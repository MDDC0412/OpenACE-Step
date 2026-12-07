/**
 * 作品库接口：列表 / 单曲 / 元数据编辑 / 删除。
 */

import { apiDelete, apiGet, apiPatch } from '@/api/client'
import { toTrack, type RawTrack } from '@/api/mappers'
import type { HealthInfo, Track } from '@/types'

/** 可编辑的作品元数据（PATCH /api/tracks/{id}） */
export interface TrackPatch {
  /** 歌曲名；空串表示恢复为自动派生（歌词首行 / 描述截断） */
  title?: string
  caption?: string
  lyrics?: string
  bpm?: number | null
  key_scale?: string
  time_signature?: string
  duration?: number | null
  favorite?: boolean
}

/** 拉取作品库（最新在前） */
export async function fetchLibrary(limit = 100): Promise<Track[]> {
  const data = await apiGet<{ items: RawTrack[] }>(`/api/library?limit=${limit}`)
  return (data.items ?? []).map(toTrack)
}

/** 拉取单曲（轮询兜底用） */
export async function fetchTrack(id: string): Promise<Track> {
  const data = await apiGet<RawTrack>(`/api/tracks/${id}`)
  return toTrack(data)
}

/** 修改作品元数据（风格/歌词/BPM/调性/拍号/时长），不重新生成音频 */
export async function updateTrack(id: string, patch: TrackPatch): Promise<Track> {
  const data = await apiPatch<RawTrack>(`/api/tracks/${id}`, patch)
  return toTrack(data)
}

/** 删除作品（音频、封面、记录一起清） */
export async function deleteTrack(id: string): Promise<void> {
  await apiDelete<{ deleted: string }>(`/api/tracks/${id}`)
}

/** 桥接层与推理后端健康状态 */
export function fetchHealth(): Promise<HealthInfo> {
  return apiGet<HealthInfo>('/api/health')
}
