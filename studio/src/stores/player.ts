/**
 * 播放器 store：维护播放队列、当前曲目、播放状态、进度与音量。
 * P3 起接真实音频：懒创建一个全 store 复用的 HTMLAudioElement，播放桥接层
 * /api/audio/{track_id}（支持 Range）；进度/时长/播放态由 timeupdate /
 * loadedmetadata / ended / error / play / pause 事件驱动。
 * 对外接口与 P2 保持一致，仅新增 lastError 与 clearError。
 */

import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { stopOtherPreviews } from '@/composables/usePreviewBus'
import type { Track } from '@/types'

const ERR_NO_AUDIO = '该作品还没有可播放的音频'
const ERR_LOAD_FAILED = '音频加载失败，可能是文件已被删除'
const ERR_AUTOPLAY_BLOCKED = '浏览器拦截了自动播放，请手动点击播放'
const ERR_PLAY_FAILED = '音频播放失败，请稍后重试'

export const usePlayerStore = defineStore('player', () => {
  const queue = ref<Track[]>([])
  const currentId = ref<string | null>(null)
  const isPlaying = ref(false)
  const position = ref(0)
  /** 真实时长：loadedmetadata 后覆盖，加载前用 track.duration 占位 */
  const duration = ref(0)
  const volume = ref(0.75)
  const muted = ref(false)
  const lastError = ref<string | null>(null)

  /** 全 store 复用的音频元素，首次真正需要时才创建 */
  let audio: HTMLAudioElement | null = null

  const current = computed<Track | null>(() => queue.value.find((t) => t.id === currentId.value) ?? null)
  const progress = computed(() =>
    duration.value > 0 ? Math.min(1, position.value / duration.value) : 0,
  )
  const currentIndex = computed(() => queue.value.findIndex((t) => t.id === currentId.value))
  const hasQueue = computed(() => queue.value.length > 0)
  const volumePercent = computed(() => Math.round((muted.value ? 0 : volume.value) * 100))

  /** 创建音频元素并绑定事件；事件只绑一次，之后所有播放复用同一个元素 */
  function ensureAudio(): HTMLAudioElement {
    if (audio) return audio
    const el = new Audio()
    el.preload = 'metadata'
    el.volume = volume.value
    el.muted = muted.value
    el.addEventListener('timeupdate', () => { position.value = el.currentTime })
    el.addEventListener('loadedmetadata', () => {
      duration.value = Number.isFinite(el.duration) ? el.duration : (current.value?.duration ?? 0)
    })
    el.addEventListener('ended', () => next())
    el.addEventListener('error', () => {
      if (!el.getAttribute('src')) return // 空 src 不算失败（initialize 时可能还没有 audio_url）
      isPlaying.value = false
      lastError.value = ERR_LOAD_FAILED
    })
    el.addEventListener('play', () => { isPlaying.value = true })
    el.addEventListener('pause', () => { isPlaying.value = false })
    audio = el
    return el
  }

  /** 播放失败不抛未捕获的 Promise 错误：统一落到 lastError 供 UI 提示 */
  function playSafely(el: HTMLAudioElement): void {
    // 主播放器开始播，先把素材试听/波形试听停掉，避免两路声音叠加
    stopOtherPreviews()
    void el.play().catch((error: unknown) => {
      const name = (error as { name?: string } | null)?.name
      // 快速切歌时上一次 play() 会被 load() 以 AbortError 打断，属正常现象，不能算失败
      if (name === 'AbortError') return
      isPlaying.value = false
      lastError.value = name === 'NotAllowedError' ? ERR_AUTOPLAY_BLOCKED : ERR_PLAY_FAILED
    })
  }

  /** 换曲：设置 src 并 load；autoplay=false 时只预置不播放 */
  function load(track: Track, autoplay: boolean): void {
    lastError.value = null
    currentId.value = track.id
    position.value = 0
    duration.value = track.duration ?? 0
    if (!track.audio_url) {
      audio?.pause()
      isPlaying.value = false
      lastError.value = ERR_NO_AUDIO
      return
    }
    const el = ensureAudio()
    el.src = track.audio_url
    el.load()
    if (autoplay) playSafely(el)
    else isPlaying.value = false
  }

  /** 首次进入：队列选中最近一首（暂停态），只预置 audio.src，不播放 */
  function initialize(list: Track[]): void {
    if (queue.value.length > 0 || list.length === 0) return
    queue.value = list
    const first = list[0]
    if (!first) return
    currentId.value = first.id
    position.value = 0
    duration.value = first.duration ?? 0
    isPlaying.value = false
    if (!first.audio_url) return
    const el = ensureAudio()
    el.src = first.audio_url
    el.load()
  }

  /** 播放指定曲目；同曲再次点击等价于播放/暂停切换 */
  function playTrack(track: Track, list?: Track[]): void {
    if (list && list.length > 0) queue.value = list
    // 点进来的曲目未必在传入列表里（搜索过滤 / 跨筛选点击），补进队首，
    // 避免 current 为空但 isPlaying 为真导致立刻跳歌
    if (!queue.value.some((item) => item.id === track.id)) {
      queue.value = [track, ...queue.value]
    }
    if (currentId.value === track.id) {
      toggle()
      return
    }
    load(track, true)
  }

  /** 播放/暂停当前曲目；没有当前曲目时从队列首曲开始 */
  function toggle(): void {
    const track = current.value
    if (!track) {
      const first = queue.value[0]
      if (first) playTrack(first)
      return
    }
    if (!track.audio_url) {
      isPlaying.value = false
      lastError.value = ERR_NO_AUDIO
      return
    }
    const el = ensureAudio()
    // src 与当前曲目不一致（例如刚 initialize 只预置）时先加载再播；
    // 元素处于 error 状态时也必须重新 load —— 直接 play() 只会再次被拒绝
    if (el.getAttribute('src') !== track.audio_url || el.error) {
      load(track, true)
      return
    }
    lastError.value = null
    if (el.paused) playSafely(el)
    else el.pause()
  }

  /** 暂停当前播放（不改队列/当前曲目）：供素材试听等临时播放让路 */
  function pause(): void {
    audio?.pause()
    isPlaying.value = false
  }

  /** 切歌：step=1 下一首、-1 上一首，越界回绕，自动播放；队列只有一首时停在结尾 */
  function skip(step: 1 | -1): void {
    const len = queue.value.length
    if (len === 0) return
    if (len === 1) {
      // 单曲队列不要「播完→重载→再播」死循环
      isPlaying.value = false
      audio?.pause()
      position.value = 0
      if (audio) {
        try { audio.currentTime = 0 } catch { /* 元数据未就绪时忽略 */ }
      }
      return
    }
    const target = queue.value[(((currentIndex.value + step) % len) + len) % len]
    if (target) load(target, true)
  }
  function next(): void { skip(1) }
  function prev(): void { skip(-1) }

  /** 拖动进度条：入参为秒，写入 HTMLAudioElement.currentTime */
  function seek(seconds: number): void {
    const max = duration.value > 0 ? duration.value : (current.value?.duration ?? 0)
    const target = Math.max(0, Math.min(max, seconds))
    position.value = target
    if (!audio) return
    try { audio.currentTime = target } catch { /* 元数据未就绪时忽略，加载后 seek 仍有效 */ }
  }

  /** 音量 0..1；调大音量自动解除静音 */
  function setVolume(value: number): void {
    volume.value = Math.max(0, Math.min(1, value))
    if (volume.value > 0) muted.value = false
    syncAudioVolume()
  }

  function toggleMute(): void {
    muted.value = !muted.value
    syncAudioVolume()
  }

  /** 把 store 的音量/静音同步到真实音频元素（未创建时无需动作） */
  function syncAudioVolume(): void {
    if (!audio) return
    audio.volume = volume.value
    audio.muted = muted.value
  }

  /** 清掉上一次播放错误提示（点击播放 / 换曲后由 UI 调用） */
  function clearError(): void {
    lastError.value = null
  }

  /** 清空当前曲目（例如作品被删除） */
  function clearTrack(): void {
    if (audio) {
      audio.pause()
      audio.removeAttribute('src')
      audio.load()
    }
    queue.value = []
    currentId.value = null
    isPlaying.value = false
    position.value = 0
    duration.value = 0
    lastError.value = null
  }

  /** 判断某曲目是否为当前曲目 */
  function isCurrent(id: string): boolean {
    return currentId.value === id
  }

  /**
   * 用作品库里的最新对象刷新队列（保持当前曲目与播放进度）。
   * 生成完成后 Track 会被整体替换（例如 audio_url 由 null 变为真实地址），
   * 队列里的旧对象必须同步；已被删除的作品也要从队列里剔除，避免「下一首」加载到 404。
   */
  function syncQueue(list: Track[]): void {
    if (queue.value.length === 0 || list.length === 0) return
    const byId = new Map(list.map((item) => [item.id, item]))
    queue.value = queue.value
      .filter((item) => byId.has(item.id))
      .map((item) => byId.get(item.id) ?? item)
    const currentTrack = queue.value.find((item) => item.id === currentId.value)
    if (currentTrack && duration.value === 0) duration.value = currentTrack.duration
  }

  /** 从播放队列移除某作品；若是当前曲目就连播放器一起清空 */
  function removeFromQueue(id: string): void {
    if (currentId.value === id) {
      clearTrack()
      return
    }
    queue.value = queue.value.filter((item) => item.id !== id)
  }

  return {
    queue, currentId, isPlaying, position, duration, volume, muted, lastError,
    current, progress, currentIndex, hasQueue, volumePercent,
    initialize, playTrack, toggle, pause, next, prev, seek, setVolume, toggleMute,
    isCurrent, clearError, syncQueue, clearTrack, removeFromQueue,
  }
})
