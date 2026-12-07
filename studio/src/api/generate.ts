/**
 * 生成接口：提交任务。
 *
 * 桥接层 `POST /api/generate` 会先落库再提交给推理后端，立即返回 `queued` 行；
 * 进度通过 SSE（`api/events.ts`）推送，不在这里轮询。
 */

import { apiPost } from '@/api/client'
import { toTrack, type RawTrack } from '@/api/mappers'
import type { GeneratePayload, Track } from '@/types'

/** 提交生成任务，返回刚落库的作品记录 */
export async function submitGenerate(payload: GeneratePayload): Promise<Track> {
  const body = {
    caption: payload.caption,
    lyrics: payload.lyrics ?? '',
    mode: payload.mode,
    task_type: 'text2music',
    bpm: payload.bpm ?? null,
    key_scale: payload.key_scale ?? '',
    time_signature: payload.time_signature ?? '',
    duration: payload.duration ?? null,
    inference_steps: payload.inference_steps ?? 8,
    shift: payload.shift ?? 3.0,
    seed: payload.seed ?? null,
    batch_size: payload.batch_size ?? 1,
    model: payload.model ?? null,
    vocal_language: payload.vocal_language ?? '',
  }
  const data = await apiPost<RawTrack>('/api/generate', body)
  return toTrack(data)
}
