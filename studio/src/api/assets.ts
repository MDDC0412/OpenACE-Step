/**
 * 翻唱 / 重绘的输入素材接口。
 *
 * 素材与「作品」不同：它只在创作时作为输入，不进作品库。
 * 上传后拿到 `id`，提交生成时把 id 传给 `/api/generate`，
 * 桥接层负责把它转换成上游能接受的临时路径。
 */

import { apiDelete } from '@/api/client'
import { postAudioFile } from '@/api/audioFile'
import type { AudioAsset } from '@/types'

/** 上传一段素材音频，返回素材记录（含可播放的 `url`） */
export function uploadAsset(file: File): Promise<AudioAsset> {
  return postAudioFile<AudioAsset>('/api/assets', file, '上传超时：文件较大，请稍后重试')
}

/** 删除素材；失败不抛错（素材过期时删不掉很正常） */
export async function deleteAsset(id: string): Promise<void> {
  try {
    await apiDelete(`/api/assets/${id}`)
  } catch {
    /* 已过期或已被清理，忽略 */
  }
}
