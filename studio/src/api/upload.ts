/**
 * 上传音频：浏览器读文件 → base64 → `POST /api/upload`。
 *
 * 后端会落盘并自动分析 BPM / 调性 / 时长，返回一条已入库的作品记录。
 */

import { apiPost } from '@/api/client'
import { toTrack, type RawTrack } from '@/api/mappers'
import type { Track } from '@/types'

/** 与后端上限一致（40MB） */
export const MAX_UPLOAD_BYTES = 40 * 1024 * 1024
const UPLOAD_TIMEOUT_MS = 180_000

const ALLOWED_MIME = new Set([
  'audio/mpeg',
  'audio/mp3',
  'audio/flac',
  'audio/x-flac',
  'audio/wav',
  'audio/x-wav',
  'audio/aac',
  'audio/mp4',
  'audio/x-m4a',
  'audio/ogg',
  'audio/opus',
])

/** 读取文件为 base64（不含 data URL 前缀） */
function readAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const result = String(reader.result ?? '')
      const comma = result.indexOf(',')
      resolve(comma >= 0 ? result.slice(comma + 1) : result)
    }
    reader.onerror = () => reject(new Error('读取文件失败，请重试'))
    reader.readAsDataURL(file)
  })
}

/** 后端也认扩展名，所以「MIME 不在白名单但扩展名合法」时放行，交给后端判定 */
const ALLOWED_SUFFIX = /\.(mp3|flac|wav|m4a|aac|ogg|opus)$/i

/** 上传一个音频文件并入库；格式/大小不合规时直接抛中文错误（不发请求） */
export async function uploadAudio(file: File): Promise<Track> {
  if (file.size > MAX_UPLOAD_BYTES) {
    throw new Error(`音频不能超过 ${MAX_UPLOAD_BYTES / (1024 * 1024)}MB`)
  }
  const mime = (file.type || '').toLowerCase()
  if (mime && !ALLOWED_MIME.has(mime) && !ALLOWED_SUFFIX.test(file.name)) {
    throw new Error('只支持 mp3 / flac / wav / m4a / aac / ogg / opus 格式')
  }
  const data = await readAsBase64(file)
  const track = await apiPost<RawTrack>(
    '/api/upload',
    { data, filename: file.name, mime },
    UPLOAD_TIMEOUT_MS,
    '上传超时：文件较大或分析耗时较长，请稍后重试',
  )
  return toTrack(track)
}
