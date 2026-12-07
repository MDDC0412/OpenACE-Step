/**
 * 分轨接口：一次请求提取多条音轨，结果归到同一个「分轨组」。
 *
 * 上游一次只能提一条（`track_name`），桥接层会为每条音轨建一条作品行并共享 `group_id`，
 * 前端把同组折叠成一张卡片展示（`TrackGroupRow`）。
 */

import { apiPost } from '@/api/client'
import { toTrack, type RawTrack } from '@/api/mappers'
import type { StemName, Track } from '@/types'

const SUBMIT_TIMEOUT_MS = 120_000

export interface ExtractPayload {
  caption: string
  lyrics?: string
  src_asset_id: string
  stem_names: StemName[]
  model?: string
  inference_steps?: number
}

export interface ExtractResult {
  group_id: string
  tracks: Track[]
}

/** 提交一次多音轨提取 */
export async function submitExtract(payload: ExtractPayload): Promise<ExtractResult> {
  const data = await apiPost<{ group_id: string; tracks: RawTrack[] }>(
    '/api/extract',
    {
      caption: payload.caption,
      lyrics: payload.lyrics ?? '',
      src_asset_id: payload.src_asset_id,
      stem_names: payload.stem_names,
      model: payload.model || null,
      inference_steps: payload.inference_steps ?? 32,
    },
    SUBMIT_TIMEOUT_MS,
    '提交分轨超时：请确认推理后端仍在运行',
  )
  return { group_id: data.group_id, tracks: data.tracks.map(toTrack) }
}
