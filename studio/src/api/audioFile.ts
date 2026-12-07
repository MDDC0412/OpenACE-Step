/**
 * 浏览器端音频文件处理：大小/格式校验 + 读成 base64 + 上传。
 *
 * `/api/upload`（进作品库）和 `/api/assets`（翻唱/重绘素材）规则一致，
 * 所以放这里共用，避免两处阈值/格式列表写岔。
 */

import { apiPost } from '@/api/client'

/** 与后端上限一致（40MB） */
export const MAX_UPLOAD_BYTES = 40 * 1024 * 1024

/** 音频上传的默认超时（文件大 + 后端要分析/落盘） */
export const AUDIO_UPLOAD_TIMEOUT_MS = 180_000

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

/** 后端也认扩展名，所以「MIME 不在白名单但扩展名合法」时放行 */
const ALLOWED_SUFFIX = /\.(mp3|flac|wav|m4a|aac|ogg|opus)$/i

/** 大小与格式不合规时抛中文错误；合规则什么都不做 */
export function assertAudioFile(file: File): void {
  if (file.size > MAX_UPLOAD_BYTES) {
    throw new Error(`音频不能超过 ${MAX_UPLOAD_BYTES / (1024 * 1024)}MB`)
  }
  const mime = (file.type || '').toLowerCase()
  if (mime && !ALLOWED_MIME.has(mime) && !ALLOWED_SUFFIX.test(file.name)) {
    throw new Error('只支持 mp3 / flac / wav / m4a / aac / ogg / opus 格式')
  }
}

/** 读取文件为 base64（不含 data URL 前缀） */
export function readAsBase64(file: File): Promise<string> {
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

/**
 * 把音频文件读成 base64 并 POST 到指定接口。
 *
 * @param path 接口路径，例如 `/api/upload`、`/api/assets`
 * @param file 浏览器选中的文件
 * @param timeoutHint 超时提示语（上传类接口可以给更贴切的文案）
 * @returns 接口返回的 JSON
 */
export async function postAudioFile<T>(
  path: string,
  file: File,
  timeoutHint: string,
): Promise<T> {
  assertAudioFile(file)
  const data = await readAsBase64(file)
  return apiPost<T>(
    path,
    { data, filename: file.name, mime: (file.type || '').toLowerCase() },
    AUDIO_UPLOAD_TIMEOUT_MS,
    timeoutHint,
  )
}
