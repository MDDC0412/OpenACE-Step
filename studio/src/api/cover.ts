/**
 * 作品封面接口：上传 / 提示词生成 / 移除。
 *
 * 三个接口都返回最新 Track，调用方拿到后用 `library.upsert(track)` 立即刷新：
 * `cover_url` 自带 `?v=版本号`，浏览器会当作新地址重新拉图，不需要手动清缓存。
 *
 * 上传前在浏览器侧先做一道类型/大小校验（后端也会校验）：不合规则直接抛中文错误，
 * 不发请求，省一次往返。
 */

import { apiDelete, apiPost } from '@/api/client'
import { toTrack, type RawTrack } from '@/api/mappers'
import type { Track } from '@/types'

/** 与后端白名单一致 */
const ALLOWED_TYPES: readonly string[] = ['image/png', 'image/jpeg', 'image/webp']
/** 上限 8MB（base64 后会膨胀 ~33%，仍在桥接层可接受范围内） */
const MAX_BYTES = 8 * 1024 * 1024
/** 生成封面要等图片模型，实测可能 10–120s，给足 3 分钟 */
/** 生成可能很慢：后端 image_timeout 可配到 600s，这里留足余量 */
const GENERATE_TIMEOUT_MS = 600_000

/** File → 裸 base64（去掉 `data:image/png;base64,` 前缀，mime 单独传） */
function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const result = typeof reader.result === 'string' ? reader.result : ''
      // 只截第一个逗号：base64 里不会出现逗号，但前缀里可能有
      const comma = result.indexOf(',')
      resolve(comma >= 0 ? result.slice(comma + 1) : result)
    }
    reader.onerror = () => reject(new Error('读取图片失败，请重新选择'))
    reader.readAsDataURL(file)
  })
}

/** 上传本地图片作为封面 */
export async function uploadCover(trackId: string, file: File): Promise<Track> {
  if (!ALLOWED_TYPES.includes(file.type)) {
    throw new Error('只支持 PNG / JPEG / WebP 格式的图片')
  }
  if (file.size > MAX_BYTES) {
    throw new Error('图片不能超过 8MB，请压缩后再试')
  }
  const data = await fileToBase64(file)
  const raw = await apiPost<RawTrack>(`/api/tracks/${trackId}/cover`, { data, mime: file.type })
  return toTrack(raw)
}

/**
 * 用提示词让图片模型生成封面。
 *
 * prompt 留空时后端会按作品 caption 拼「album cover art for a song…」模板，
 * 一般不要传（传了会覆盖模板）；留给后续「自定义提示词」入口复用。
 */
export async function generateCover(trackId: string, prompt?: string): Promise<Track> {
  const text = prompt?.trim()
  const body = text ? { prompt: text } : {}
  const raw = await apiPost<RawTrack>(
    `/api/tracks/${trackId}/cover/generate`,
    body,
    GENERATE_TIMEOUT_MS,
  )
  return toTrack(raw)
}

/** 移除封面，缩略图回落到占位渐变 */
export async function deleteCover(trackId: string): Promise<Track> {
  const raw = await apiDelete<RawTrack>(`/api/tracks/${trackId}/cover`)
  return toTrack(raw)
}
