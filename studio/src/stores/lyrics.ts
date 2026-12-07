/**
 * 歌词 store：按作品 id 缓存 LRC 行，供全屏歌词视图使用。
 *
 * 一首歌的歌词不会变（生成时算好就固定），所以缓存 10 分钟足够；
 * 切歌时重新拉，拉不到（404 = 纯器乐 / 没算出）就标记为「没有歌词时间轴」。
 */

import { ref } from 'vue'
import { defineStore } from 'pinia'

import { ApiError } from '@/api/client'
import { fetchLyrics } from '@/api/lyrics'
import type { LyricLine } from '@/utils/lrc'
import { parseLrc } from '@/utils/lrc'

const CACHE_MS = 10 * 60 * 1000

interface CacheEntry {
  lines: LyricLine[]
  at: number
}

export const useLyricsStore = defineStore('lyrics', () => {
  const trackId = ref<string | null>(null)
  const lines = ref<LyricLine[]>([])
  const loading = ref(false)
  /** 这首歌没有时间轴歌词（纯器乐 / 生成时没算出） */
  const missing = ref(false)
  const error = ref<string | null>(null)

  const cache = new Map<string, CacheEntry>()
  /** 请求序号：切歌时丢弃旧响应 */
  let seq = 0

  /** 载入某首歌的歌词（已缓存则直接用） */
  async function load(id: string): Promise<void> {
    if (trackId.value === id && (lines.value.length > 0 || missing.value)) return
    trackId.value = id
    error.value = null
    const mySeq = ++seq

    const cached = cache.get(id)
    if (cached && Date.now() - cached.at < CACHE_MS) {
      lines.value = cached.lines
      missing.value = false
      return
    }

    loading.value = true
    lines.value = []
    missing.value = false
    try {
      const text = await fetchLyrics(id)
      if (mySeq !== seq) return
      const parsed = parseLrc(text)
      if (parsed.length === 0) {
        missing.value = true
        return
      }
      lines.value = parsed
      cache.set(id, { lines: parsed, at: Date.now() })
    } catch (err) {
      if (mySeq !== seq) return
      // 404 = 这首歌本来就没有时间轴歌词，不算错误
      if (err instanceof ApiError && err.status === 404) {
        missing.value = true
        return
      }
      error.value = err instanceof Error ? err.message : '读取歌词失败'
    } finally {
      if (mySeq === seq) loading.value = false
    }
  }

  /** 清空当前歌词（关闭视图或切歌时） */
  function reset(): void {
    seq += 1
    trackId.value = null
    lines.value = []
    missing.value = false
    error.value = null
    loading.value = false
  }

  return { trackId, lines, loading, missing, error, load, reset }
})
