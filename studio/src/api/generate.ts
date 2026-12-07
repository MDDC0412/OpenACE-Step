/**
 * 生成接口：提交任务。
 *
 * 桥接层 `POST /api/generate` 会先落库再提交给推理后端，立即返回 `queued` 行；
 * 进度通过 SSE（`api/events.ts`）推送，不在这里轮询。
 *
 * 任务类型（task_type）决定上游怎么用音频：
 *   text2music —— 纯文本生成（可选参考音频）
 *   cover      —— 翻唱：源音频 + 还原强度
 *   repaint    —— 局部重绘：源音频 + 选区 + 重绘强度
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
    task_type: payload.task_type ?? 'text2music',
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
    // 高级编辑（P5）：素材与任务参数，桥接层会再做能力校验
    src_asset_id: payload.src_asset_id ?? null,
    reference_asset_id: payload.reference_asset_id ?? null,
    audio_cover_strength: payload.audio_cover_strength ?? 0.7,
    repainting_start: payload.repainting_start ?? null,
    repainting_end: payload.repainting_end ?? null,
    repaint_strength: payload.repaint_strength ?? 0.5,
  }
  const data = await apiPost<RawTrack>('/api/generate', body)
  return toTrack(data)
}
