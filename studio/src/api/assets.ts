/**
 * 翻唱 / 重绘的输入素材接口。
 *
 * 素材与「作品」不同：它只在创作时作为输入，不进作品库。
 * 上传后拿到 `id`，提交生成时把 id 传给 `/api/generate`，
 * 桥接层负责把它转换成上游能接受的临时路径。
 */

import { apiDelete, apiPost } from '@/api/client'
import { assertAudioFile, readAsBase64 } from '@/api/audioFile'
import type { AudioAsset } from '@/types'

const UPLOAD_TIMEOUT_MS = 180_000

/** 上传一段素材音频，返回素材记录（含可播放的 `url`） */
export async function uploadAsset(file: File): Promise<AudioAsset> {
  assertAudioFile(file)
  const data = await readAsBase64(file)
  return apiPost<AudioAsset>(
    '/api/assets',
    { data, filename: file.name, mime: (file.type || '').toLowerCase() },
    UPLOAD_TIMEOUT_MS,
    '上传超时：文件较大，请稍后重试',
  )
}

/** 删除素材；失败不抛错（素材过期时删不掉很正常） */
export async function deleteAsset(id: string): Promise<void> {
  try {
    await apiDelete(`/api/assets/${id}`)
  } catch {
    /* 已过期或已被清理，忽略 */
  }
}

/** 素材音频的流地址（WaveSurfer / <audio> 直接用） */
export function assetUrl(asset: AudioAsset | null): string | null {
  return asset ? asset.url : null
}
