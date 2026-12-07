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

/** 翻唱还原强度默认值：明显是同一首歌，但风格已换成描述里的样子 */
export const COVER_STRENGTH_DEFAULT = 0.7
/** 重绘强度默认值：介于「尽量保留」与「放开重画」之间 */
export const REPAINT_STRENGTH_DEFAULT = 0.5
/** 重绘选区的最小长度（秒），与桥接层 tasks.MIN_REGION_SECONDS 保持一致 */
export const MIN_REPAINT_SECONDS = 0.5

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
    model: payload.model || null,
    vocal_language: payload.vocal_language ?? '',
    // 高级编辑（P5）：素材与任务参数，桥接层会再做能力校验
    src_asset_id: payload.src_asset_id ?? null,
    reference_asset_id: payload.reference_asset_id ?? null,
    audio_cover_strength: payload.audio_cover_strength ?? COVER_STRENGTH_DEFAULT,
    repainting_start: payload.repainting_start ?? null,
    repainting_end: payload.repainting_end ?? null,
    repaint_strength: payload.repaint_strength ?? REPAINT_STRENGTH_DEFAULT,
    track_name: payload.track_name ?? null,
  }
  const data = await apiPost<RawTrack>('/api/generate', body)
  return toTrack(data)
}
