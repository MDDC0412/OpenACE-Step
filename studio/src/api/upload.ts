/**
 * 上传音频：浏览器读文件 → base64 → `POST /api/upload`。
 *
 * 后端会落盘并自动分析 BPM / 调性 / 时长，返回一条已入库的作品记录。
 */

import { assertAudioFile, readAsBase64 } from '@/api/audioFile'
import { apiPost } from '@/api/client'
import { toTrack, type RawTrack } from '@/api/mappers'
import type { Track } from '@/types'

const UPLOAD_TIMEOUT_MS = 180_000

/** 上传一个音频文件并入库；格式/大小不合规时直接抛中文错误（不发请求） */
export async function uploadAudio(file: File): Promise<Track> {
  assertAudioFile(file)
  const data = await readAsBase64(file)
  const track = await apiPost<RawTrack>(
    '/api/upload',
    { data, filename: file.name, mime: (file.type || '').toLowerCase() },
    UPLOAD_TIMEOUT_MS,
    '上传超时：文件较大或分析耗时较长，请稍后重试',
  )
  return toTrack(track)
}
