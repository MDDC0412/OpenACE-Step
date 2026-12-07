<script setup lang="ts">
/**
 * PlayerBar —— 底部播放条。
 * 左：当前曲目；中：上一首 / 播放暂停 / 下一首 + 可拖动进度；右：喜欢 / 更多（作品菜单）/ 音量。
 * 真实音频播放：进度由 player store 的 timeupdate 驱动，本组件只负责交互与展示。
 */

import { computed, ref } from 'vue'

import TrackMenu from '@/components/library/TrackMenu.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useLibraryStore } from '@/stores/library'
import { usePlayerStore } from '@/stores/player'
import { useUiStore } from '@/stores/ui'
import { formatDuration } from '@/utils/format'
import type { Track } from '@/types'

const player = usePlayerStore()
const library = useLibraryStore()
const ui = useUiStore()

/** 播放条「更多」菜单里的作品信息变更：同步列表 */
function onTrackUpdated(track: Track): void {
  library.upsert(track)
}

/** 播放条里删掉了当前作品：菜单已清空播放器，这里只需同步列表 */
function onTrackDeleted(id: string): void {
  library.removeTrack(id)
}

const hasTrack = computed(() => player.current !== null)
/** 喜欢请求进行中时禁用按钮，避免连点导致响应乱序 */
const favoritePending = computed(() => {
  const id = player.current?.id
  return id ? library.isFavoritePending(id) : false
})
const coverClass = computed(() => `cover--${player.current?.cover ?? 1}`)
const isMuted = computed(() => player.muted || player.volume === 0)
/** 当前曲目是否可播放：audio_url 为空说明音频还没生成好或已失效 */
const canPlay = computed(() => hasTrack.value && Boolean(player.current?.audio_url))
const playLabel = computed(() => {
  if (!hasTrack.value) return '播放'
  if (!canPlay.value) return '不可播放'
  return player.isPlaying ? '暂停' : '播放'
})
/** 副标题显示作品描述（没有描述时给中性文案）；本机没有账号体系，不显示用户名 */
const subtitle = computed(() => {
  if (!hasTrack.value) return '从右侧作品库选择一首'
  return player.current?.caption || '本地作品'
})

/* 进度条拖动：pointermove 按 (clientX - left) / width 求比例 */
const barEl = ref<HTMLElement | null>(null)
const dragging = ref(false)

function seekTo(event: PointerEvent): void {
  const el = barEl.value
  if (!el || !hasTrack.value) return
  const rect = el.getBoundingClientRect()
  if (rect.width === 0) return
  const ratio = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width))
  player.seek(ratio * player.duration)
}

function onPointerDown(event: PointerEvent): void {
  // 只响应主键（左键/触摸），右键/中键不该触发 seek
  if (event.button !== 0) return
  if (!hasTrack.value || !barEl.value) return
  player.clearError()
  barEl.value.setPointerCapture(event.pointerId)
  dragging.value = true
  seekTo(event)
}

function onPointerMove(event: PointerEvent): void {
  if (dragging.value) seekTo(event)
}

function onPointerUp(event: PointerEvent): void {
  if (!dragging.value) return
  dragging.value = false
  if (barEl.value?.hasPointerCapture(event.pointerId)) barEl.value.releasePointerCapture(event.pointerId)
}

/** 键盘 seek（ARIA slider 模式）：←/→ 5 秒，Shift 加速 10 倍，Home/End 到两端 */
function onBarKeydown(event: KeyboardEvent): void {
  if (!hasTrack.value) return
  const step = event.shiftKey ? 10 : 5
  if (event.key === 'ArrowRight') {
    player.seek(player.position + step)
  } else if (event.key === 'ArrowLeft') {
    player.seek(player.position - step)
  } else if (event.key === 'Home') {
    player.seek(0)
  } else if (event.key === 'End') {
    player.seek(player.duration)
  } else {
    return
  }
  event.preventDefault()
}

function onToggleLike(): void {
  if (player.current) void library.toggleFavorite(player.current.id)
}

function onVolumeInput(event: Event): void {
  player.setVolume(Number((event.target as HTMLInputElement).value) / 100)
}

/** 点击播放/暂停前先清掉上一次的错误提示 */
function onTogglePlay(): void {
  player.clearError()
  player.toggle()
}

/** 上一首 / 下一首（store 换曲时也会清错，这里再清一次让 UI 立即恢复） */
function onSkip(step: 1 | -1): void {
  player.clearError()
  if (step === 1) player.next()
  else player.prev()
}
</script>

<template>
  <div class="player">
    <!-- 左：当前曲目（点封面打开全屏歌词） -->
    <div class="now">
      <button
        v-if="hasTrack"
        class="now__cover cover"
        :class="coverClass"
        type="button"
        aria-label="打开全屏歌词"
        title="查看全屏歌词"
        @click="ui.openLyrics()"
      >
        <!-- 有真实封面就显示图片；没有时保留下面的 token 渐变占位 -->
        <img
          v-if="player.current?.cover_url"
          class="now__cover-img"
          :src="player.current.cover_url"
          :alt="`${player.current.title} 封面`"
        />
        <span class="now__cover-hint" aria-hidden="true"><AppIcon name="music" :size="18" /></span>
      </button>
      <div v-else class="now__cover now__cover--empty"><AppIcon name="music" :size="24" /></div>
      <div class="now__meta">
        <p class="now__title ellipsis">{{ hasTrack ? player.current?.title : '未在播放' }}</p>
        <p class="now__subtitle ellipsis">{{ subtitle }}</p>
      </div>
    </div>

    <!-- 中：控制 + 进度 -->
    <div class="center">
      <div class="controls">
        <button type="button" class="ctrl ctrl--side" aria-label="上一首" :disabled="!hasTrack" @click="onSkip(-1)">
          <AppIcon name="skip-back" :size="20" />
        </button>
        <button type="button" class="ctrl" :aria-label="playLabel" :disabled="!canPlay" @click="onTogglePlay">
          <AppIcon :name="player.isPlaying ? 'pause' : 'play'" :size="36" />
        </button>
        <button type="button" class="ctrl ctrl--side" aria-label="下一首" :disabled="!hasTrack" @click="onSkip(1)">
          <AppIcon name="skip-forward" :size="20" />
        </button>
      </div>

      <div class="progress">
        <!-- 有播放错误时用一行小字替换进度条，高度不变 -->
        <p v-if="player.lastError" class="progress__error" role="alert">{{ player.lastError }}</p>
        <template v-else>
          <span class="time">{{ formatDuration(player.position) }}</span>
          <div
            ref="barEl"
            class="bar"
            :class="{ 'bar--dragging': dragging }"
            role="slider"
            tabindex="0"
            aria-label="播放进度"
            :aria-valuemin="0"
            :aria-valuemax="Math.round(player.duration)"
            :aria-valuenow="Math.round(player.position)"
            @pointerdown="onPointerDown"
            @pointermove="onPointerMove"
            @pointerup="onPointerUp"
            @pointercancel="onPointerUp"
            @lostpointercapture="onPointerUp"
            @keydown="onBarKeydown"
          >
            <div class="bar__track"><div class="bar__fill" :style="{ width: player.progress * 100 + '%' }" /></div>
            <div v-if="hasTrack" class="bar__thumb" :style="{ left: player.progress * 100 + '%' }" />
          </div>
          <span class="time time--right">{{ formatDuration(player.duration) }}</span>
        </template>
      </div>
    </div>

    <!-- 右：操作区（只放本机真实可用的操作） -->
    <div class="actions">
      <button type="button" class="action" :class="{ 'is-active': player.current?.favorite }" :aria-label="player.current?.favorite ? '取消喜欢' : '喜欢'" :aria-pressed="player.current?.favorite ?? false" :disabled="!hasTrack || favoritePending" @click="onToggleLike">
        <AppIcon name="thumbs-up" :size="20" />
      </button>
      <TrackMenu v-if="player.current" :track="player.current" scope="all" @updated="onTrackUpdated" @deleted="onTrackDeleted">
        <template #trigger>
          <button type="button" class="action" aria-label="更多" aria-haspopup="menu">
            <AppIcon name="more" :size="20" />
          </button>
        </template>
      </TrackMenu>
      <div class="volume-anchor">
        <button type="button" class="action" aria-label="音量" @click="player.toggleMute()">
          <AppIcon :name="isMuted ? 'volume-mute' : 'volume'" :size="20" />
        </button>
        <div class="volume">
          <input
            class="volume__slider"
            type="range"
            min="0"
            max="100"
            aria-label="音量"
            :value="player.volumePercent"
            :style="{ '--volume-pct': player.volumePercent + '%' }"
            @input="onVolumeInput"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 用 grid 保证中间控制区严格居中：两侧 1fr 等宽，中间最大 800 */
.player { display: grid; grid-template-columns: minmax(0, 1fr) minmax(320px, 780px) minmax(0, 1fr); align-items: center; gap: 16px; height: 100%; padding: 0 21px 0 13px; }
.now { display: flex; align-items: center; flex: 1 1 0; gap: 14px; min-width: 0; max-width: 340px; justify-self: start; }
.now__cover { flex: none; width: var(--size-cover); height: var(--size-cover); border-radius: var(--radius-cover); overflow: hidden; }
.now__cover-img { display: block; width: 100%; height: 100%; object-fit: cover; }

/* 可点封面：hover 出现一个半透明遮罩 + 音符，暗示「能点开歌词」 */
button.now__cover {
  position: relative;
  padding: 0;
  cursor: pointer;
}

.now__cover-hint {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: var(--scrim);
  color: var(--text-1);
  opacity: 0;
  transition: opacity var(--dur) var(--ease-out);
}

button.now__cover:hover .now__cover-hint,
button.now__cover:focus-visible .now__cover-hint {
  opacity: 1;
}
.now__cover--empty { display: grid; place-items: center; background: var(--surface); color: var(--text-4); }
.now__meta { min-width: 0; }
.now__title { color: var(--text-1); font-size: var(--fs-15); font-weight: var(--fw-medium); }
.now__subtitle { margin-top: 6px; color: var(--text-3); font-size: var(--fs-13); }
.center { display: flex; flex-direction: column; align-items: center; gap: 8px; padding-top: 10px; min-width: 0; }
.controls { display: flex; align-items: center; gap: 10px; }
.ctrl { display: grid; place-items: center; width: 40px; height: 40px; border-radius: var(--radius-pill); color: var(--text-1); }
.ctrl--side { color: var(--text-2); }
.ctrl:hover:not(:disabled) { background: var(--surface-2); }
.ctrl--side:hover:not(:disabled) { color: var(--text-1); }
.ctrl:disabled { opacity: 0.4; cursor: default; }
.progress { display: flex; align-items: center; gap: 12px; width: 100%; }
.progress__error { flex: 1; min-width: 0; overflow: hidden; color: var(--danger); font-size: var(--fs-12); line-height: 14px; text-align: center; white-space: nowrap; text-overflow: ellipsis; }
.time { flex: none; min-width: 40px; color: var(--text-3); font-size: var(--fs-13); font-variant-numeric: tabular-nums; }
.time--right { text-align: right; }
.bar { position: relative; display: flex; align-items: center; flex: 1; min-width: 0; height: 14px; cursor: pointer; touch-action: none; user-select: none; }
.bar--dragging { cursor: grabbing; }
.bar__track { width: 100%; height: 3px; overflow: hidden; border-radius: var(--radius-pill); background: var(--surface); }
.bar__fill { height: 100%; background: var(--text-1); }
.bar__thumb { position: absolute; top: 50%; left: 0; width: 10px; height: 10px; margin-top: -5px; border-radius: var(--radius-pill); background: var(--text-1); transform: translate(-50%, 0); }
.actions { display: flex; align-items: center; flex: none; gap: 5px; justify-self: end; }
.action { display: grid; place-items: center; width: 32px; height: 32px; border-radius: var(--radius-pill); color: var(--text-2); }
.action:hover:not(:disabled) { background: var(--surface-2); }
.action:not(.is-active):hover:not(:disabled) { color: var(--text-1); }
.action.is-active { color: var(--accent); }
.action:disabled { opacity: 0.4; cursor: default; }
.volume-anchor { position: relative; }
.volume-anchor::before { content: ''; position: absolute; right: 0; bottom: 100%; left: 0; height: 10px; }
.volume { position: absolute; bottom: calc(100% + 10px); left: 50%; transform: translateX(-50%); display: flex; align-items: center; padding: 10px 14px; border-radius: var(--radius-tile); background: var(--surface-2); box-shadow: var(--shadow-pop); opacity: 0; visibility: hidden; transition: opacity var(--dur) var(--ease-out), visibility var(--dur) var(--ease-out); }
.volume-anchor:hover .volume, .volume-anchor:focus-within .volume { opacity: 1; visibility: visible; }
.volume__slider { width: 96px; height: 16px; cursor: pointer; background: transparent; appearance: none; -webkit-appearance: none; }
.volume__slider::-webkit-slider-runnable-track { height: 4px; border-radius: var(--radius-pill); background: linear-gradient(to right, var(--text-1) var(--volume-pct), var(--surface-3) var(--volume-pct)); }
.volume__slider::-webkit-slider-thumb { width: 12px; height: 12px; margin-top: -4px; border-radius: var(--radius-pill); background: var(--text-1); -webkit-appearance: none; }
.volume__slider::-moz-range-track { height: 4px; border-radius: var(--radius-pill); background: var(--surface-3); }
.volume__slider::-moz-range-progress { height: 4px; border-radius: var(--radius-pill); background: var(--text-1); }
.volume__slider::-moz-range-thumb { width: 12px; height: 12px; border: none; border-radius: var(--radius-pill); background: var(--text-1); }
</style>
