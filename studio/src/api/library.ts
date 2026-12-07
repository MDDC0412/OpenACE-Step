/**
 * 作品库接口：列表 / 单曲。
 */

import { apiGet } from '@/api/client'
import { toTrack, type RawTrack } from '@/api/mappers'
import type { HealthInfo, Track } from '@/types'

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

/** 桥接层与推理后端健康状态 */
export function fetchHealth(): Promise<HealthInfo> {
  return apiGet<HealthInfo>('/api/health')
}
