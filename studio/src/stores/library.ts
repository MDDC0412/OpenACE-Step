/**
 * 作品库 store。
 *
 * 数据来自桥接层 `GET /api/library`（P3 起真实接口）；本模块负责：
 * 加载/错误状态、搜索与筛选、「今天 / 更早」分组、生成过程中增量插入。
 */

import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { ApiError } from '@/api/client'
import { fetchLibrary, updateTrack } from '@/api/library'
import { useUiStore } from '@/stores/ui'
import type { LibraryFilter, Track, TrackGroup } from '@/types'

const isSameDay = (a: number, b: number): boolean => {
  const da = new Date(a)
  const db = new Date(b)
  return (
    da.getFullYear() === db.getFullYear() &&
    da.getMonth() === db.getMonth() &&
    da.getDate() === db.getDate()
  )
}

export const useLibraryStore = defineStore('library', () => {
  const tracks = ref<Track[]>([])
  const query = ref('')
  const filter = ref<LibraryFilter>('all')
  const loading = ref(false)
  const loaded = ref(false)
  const error = ref<string | null>(null)

  /** 搜索 + 筛选后的列表（按创建时间倒序） */
  const visibleTracks = computed<Track[]>(() => {
    const keyword = query.value.trim().toLowerCase()
    return tracks.value
      .filter((track) => (filter.value === 'liked' ? track.favorite : true))
      .filter((track) => {
        if (!keyword) return true
        return (
          track.title.toLowerCase().includes(keyword) ||
          track.caption.toLowerCase().includes(keyword) ||
          track.lyrics.toLowerCase().includes(keyword)
        )
      })
      .slice()
      .sort((a, b) => b.created_at - a.created_at)
  })

  /** 按「今天 / 更早」分组，空组不下发 */
  const groups = computed<TrackGroup[]>(() => {
    const now = Date.now()
    const today: Track[] = []
    const earlier: Track[] = []
    for (const track of visibleTracks.value) {
      if (isSameDay(track.created_at, now)) today.push(track)
      else earlier.push(track)
    }
    const result: TrackGroup[] = [
      { key: 'today', label: '今天', tracks: today },
      { key: 'earlier', label: '更早', tracks: earlier },
    ]
    return result.filter((group) => group.tracks.length > 0)
  })

  /** 是否处于空状态（无作品 / 无搜索结果） */
  const isEmpty = computed(() => visibleTracks.value.length === 0)

  /** 空状态原因：便于展示不同文案 */
  const emptyReason = computed<'empty' | 'search' | 'liked'>(() => {
    if (query.value.trim()) return 'search'
    if (filter.value === 'liked') return 'liked'
    return 'empty'
  })

  const likedCount = computed(() => tracks.value.filter((track) => track.favorite).length)

  const runningCount = computed(
    () => tracks.value.filter((track) => track.status === 'queued' || track.status === 'running').length,
  )

  /** 正在提交「喜欢」请求的作品 id（防止连点导致响应乱序覆盖状态） */
  const pendingFavorites = ref<Set<string>>(new Set())

  /** 从桥接层重新拉取作品库；silent=true 用于后台轮询（不闪 loading、失败不清列表） */
  async function refresh(options: { silent?: boolean } = {}): Promise<void> {
    const silent = options.silent ?? false
    if (!silent) loading.value = true
    try {
      tracks.value = await fetchLibrary()
      error.value = null
      loaded.value = true
    } catch (err) {
      // 已有数据时不做整页错误（轮询期间的瞬时失败不该清空列表）
      if (!loaded.value) error.value = err instanceof ApiError ? err.message : '加载作品库失败'
    } finally {
      loading.value = false
    }
  }

  /** 插入或替换一条作品（生成中/完成后即时反映到列表） */
  function upsert(track: Track): void {
    const index = tracks.value.findIndex((item) => item.id === track.id)
    if (index >= 0) {
      // 用新数组替换，让「监听 tracks 引用」的地方（播放队列同步）能感知到变化
      const next = tracks.value.slice()
      next[index] = track
      tracks.value = next
    } else {
      tracks.value = [track, ...tracks.value]
    }
  }

  /** 切换喜欢（服务端持久化；乐观更新，失败只回滚 favorite 字段） */
  async function toggleFavorite(id: string): Promise<void> {
    const target = tracks.value.find((track) => track.id === id)
    // 同一作品同时只允许一个请求：连点会连发 PATCH，响应乱序时最终状态可能反了
    if (!target || pendingFavorites.value.has(id)) return
    const next = !target.favorite
    const ui = useUiStore()
    pendingFavorites.value.add(id)
    upsert({ ...target, favorite: next })
    try {
      upsert(await updateTrack(id, { favorite: next }))
    } catch (error) {
      // 只回滚 favorite，不要用旧快照覆盖这期间别人（封面/元数据）改过的字段
      const current = tracks.value.find((track) => track.id === id)
      if (current) upsert({ ...current, favorite: !next })
      ui.notify(error instanceof ApiError ? error.message : '喜欢状态保存失败')
    } finally {
      pendingFavorites.value.delete(id)
    }
  }

  /** 某作品的喜欢状态是否正在提交 */
  function isFavoritePending(id: string): boolean {
    return pendingFavorites.value.has(id)
  }

  /** 从列表移除（P4 接 DELETE /api/tracks/{id}） */
  function removeTrack(id: string): void {
    tracks.value = tracks.value.filter((track) => track.id !== id)
  }

  function setQuery(value: string): void {
    query.value = value
  }

  function setFilter(value: LibraryFilter): void {
    filter.value = value
  }

  function toggleFilter(value: LibraryFilter): void {
    filter.value = filter.value === value ? 'all' : value
  }

  return {
    tracks,
    query,
    filter,
    loading,
    loaded,
    error,
    visibleTracks,
    groups,
    isEmpty,
    emptyReason,
    likedCount,
    runningCount,
    refresh,
    upsert,
    toggleFavorite,
    isFavoritePending,
    removeTrack,
    setQuery,
    setFilter,
    toggleFilter,
  }
})
