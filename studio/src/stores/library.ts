/**
 * 作品库 store。
 *
 * 职责：持有作品列表、搜索关键字与筛选维度，产出「今天 / 更早」分组与空状态判定。
 * P2 数据来自 mock；P3 只需把 `refresh()` 换成 `src/api/library.ts` 的真实请求。
 */

import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { createMockLibrary } from '@/mocks/tracks'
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
  const tracks = ref<Track[]>(createMockLibrary())
  const query = ref('')
  const filter = ref<LibraryFilter>('all')

  /** 搜索 + 筛选后的列表（按创建时间倒序） */
  const visibleTracks = computed<Track[]>(() => {
    const keyword = query.value.trim().toLowerCase()
    return tracks.value
      .filter((track) => (filter.value === 'liked' ? track.favorite : true))
      .filter((track) => {
        if (!keyword) return true
        return (
          track.title.toLowerCase().includes(keyword) ||
          track.caption.toLowerCase().includes(keyword)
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
    if (!isEmpty.value) return 'empty'
    if (query.value.trim()) return 'search'
    if (filter.value === 'liked') return 'liked'
    return 'empty'
  })

  const likedCount = computed(() => tracks.value.filter((track) => track.favorite).length)

  /** 切换某首作品的喜欢状态 */
  function toggleFavorite(id: string): void {
    const target = tracks.value.find((track) => track.id === id)
    if (target) target.favorite = !target.favorite
  }

  /** 从列表移除（真实删除走桥接 DELETE /api/tracks/{id}，P4 接） */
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
    visibleTracks,
    groups,
    isEmpty,
    emptyReason,
    likedCount,
    toggleFavorite,
    removeTrack,
    setQuery,
    setFilter,
    toggleFilter,
  }
})
