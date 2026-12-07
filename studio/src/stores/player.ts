/**
 * 播放器 store。
 *
 * 职责：维护播放队列、当前曲目、播放状态、进度与音量。
 * P2 没有真实音频（不接 /api/audio），用 250ms 的定时器模拟进度推进，
 * 保证「时间跳动 / 拖动进度 / 切歌」这些交互可演示；P5 接入 WaveSurfer 后
 * 把 tick 换成音频 timeupdate 事件即可，对外接口保持不变。
 */

import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import type { Track } from '@/types'

/** 模拟进度推进的心跳间隔（毫秒） */
const TICK_MS = 250

export const usePlayerStore = defineStore('player', () => {
  const queue = ref<Track[]>([])
  const currentId = ref<string | null>(null)
  const isPlaying = ref(false)
  const position = ref(0)
  const volume = ref(0.75)
  const muted = ref(false)

  let timer: ReturnType<typeof setInterval> | null = null

  const current = computed<Track | null>(
    () => queue.value.find((track) => track.id === currentId.value) ?? null,
  )
  const duration = computed(() => current.value?.duration ?? 0)
  const progress = computed(() =>
    duration.value > 0 ? Math.min(1, position.value / duration.value) : 0,
  )
  const currentIndex = computed(() =>
    queue.value.findIndex((track) => track.id === currentId.value),
  )
  const hasQueue = computed(() => queue.value.length > 0)
  const volumePercent = computed(() => Math.round((muted.value ? 0 : volume.value) * 100))

  function stopTimer(): void {
    if (timer !== null) {
      clearInterval(timer)
      timer = null
    }
  }

  function startTimer(): void {
    stopTimer()
    timer = setInterval(() => {
      if (!isPlaying.value) return
      // 时长未知（失败/刚上传的作品）时不要空转，否则每 250ms 切一首
      if (duration.value <= 0) {
        isPlaying.value = false
        stopTimer()
        return
      }
      if (position.value >= duration.value) {
        next()
        return
      }
      position.value = Math.min(duration.value, position.value + TICK_MS / 1000)
    }, TICK_MS)
  }

  /**
   * 首次进入时把作品库塞进队列并选中最近一首（暂停态）。
   * 只为了让播放条在空载时也有内容可展示；点任意作品即切换为真正播放。
   */
  function initialize(list: Track[]): void {
    if (queue.value.length > 0 || list.length === 0) return
    queue.value = list
    currentId.value = list[0]?.id ?? null
    position.value = 0
    isPlaying.value = false
  }

  /** 播放指定曲目；同曲再次点击等价于播放/暂停切换 */
  function playTrack(track: Track, list?: Track[]): void {
    if (list && list.length > 0) queue.value = list
    // 点进来的曲目未必在传入列表里（例如搜索过滤后的列表、跨筛选点击），
    // 补进队首，避免 current 为空但 isPlaying 为真导致立刻跳歌
    if (!queue.value.some((item) => item.id === track.id)) {
      queue.value = [track, ...queue.value]
    }
    if (currentId.value === track.id) {
      toggle()
      return
    }
    currentId.value = track.id
    position.value = 0
    isPlaying.value = true
    startTimer()
  }

  /** 播放/暂停当前曲目；没有当前曲目时从队列首曲开始 */
  function toggle(): void {
    if (!currentId.value) {
      const first = queue.value[0]
      if (first) playTrack(first)
      return
    }
    isPlaying.value = !isPlaying.value
    // 暂停时把心跳也停掉，别留一个每 250ms 空转的定时器
    if (isPlaying.value) startTimer()
    else stopTimer()
  }

  /** 切到下一首（到末尾回到第一首） */
  function next(): void {
    if (queue.value.length === 0) return
    const index = currentIndex.value
    const target = queue.value[(index + 1) % queue.value.length]
    if (!target) return
    currentId.value = target.id
    position.value = 0
    isPlaying.value = true
    startTimer()
  }

  /** 切到上一首（到开头回绕到最后一首） */
  function prev(): void {
    if (queue.value.length === 0) return
    const index = currentIndex.value
    const target = queue.value[(index - 1 + queue.value.length) % queue.value.length]
    if (!target) return
    currentId.value = target.id
    position.value = 0
    isPlaying.value = true
    startTimer()
  }

  /** 拖动进度条：入参为秒 */
  function seek(seconds: number): void {
    position.value = Math.max(0, Math.min(duration.value, seconds))
  }

  function setVolume(value: number): void {
    volume.value = Math.max(0, Math.min(1, value))
    if (volume.value > 0) muted.value = false
  }

  function toggleMute(): void {
    muted.value = !muted.value
  }

  /** 判断某曲目是否为当前曲目 */
  function isCurrent(id: string): boolean {
    return currentId.value === id
  }

  return {
    queue,
    currentId,
    isPlaying,
    position,
    volume,
    muted,
    current,
    duration,
    progress,
    currentIndex,
    hasQueue,
    volumePercent,
    initialize,
    playTrack,
    toggle,
    next,
    prev,
    seek,
    setVolume,
    toggleMute,
    isCurrent,
  }
})
