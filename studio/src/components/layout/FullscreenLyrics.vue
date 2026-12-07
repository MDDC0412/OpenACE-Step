<script setup lang="ts">
/**
 * FullscreenLyrics —— 全屏实时歌词（点播放条封面打开）。
 *
 * 左侧：旋转唱片（封面嵌在黑胶盘里，暂停时停止转动但保持角度）；
 * 右侧：行级滚动歌词，当前行高亮并自动居中，点某行可跳转到那一句。
 * 用户手动滚动时暂停自动跟随 4 秒，避免「想往上翻被一直拽回去」。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import AppIcon from '@/components/ui/AppIcon.vue'
import { useLyricsStore } from '@/stores/lyrics'
import { usePlayerStore } from '@/stores/player'
import { useUiStore } from '@/stores/ui'
import { formatDuration } from '@/utils/format'
import { activeLineIndex } from '@/utils/lrc'

const ui = useUiStore()
const player = usePlayerStore()
const lyrics = useLyricsStore()

const listEl = ref<HTMLElement | null>(null)
const lineEls = ref<HTMLElement[]>([])
/** 是否自动跟随当前行（用户手动滚动后短暂关闭） */
const following = ref(true)
let followTimer: ReturnType<typeof setTimeout> | null = null

const track = computed(() => player.current)
const cover = computed(() => track.value?.cover_url ?? null)
const currentIndex = computed(() => activeLineIndex(lyrics.lines, player.position))
const hasLyrics = computed(() => lyrics.lines.length > 0)
const duration = computed(() => Math.max(0.1, player.duration || track.value?.duration || 0))
/** 纯器乐（歌词约定为 [instrumental]）→ 说明「没有歌词」而不是「算失败」 */
const instrumental = computed(() => (track.value?.lyrics ?? '').trim().toLowerCase() === '[instrumental]')

function setLineRef(el: Element | null, index: number): void {
  if (el instanceof HTMLElement) lineEls.value[index] = el
}

function lineClass(index: number): Record<string, boolean> {
  const active = currentIndex.value
  return {
    'is-active': index === active,
    'is-near': Math.abs(index - active) === 1,
  }
}

/** 把当前行滚到可视区中间 */
function scrollToActive(): void {
  const list = listEl.value
  const el = lineEls.value[currentIndex.value]
  if (!list || !el) return
  const top = el.offsetTop - list.clientHeight / 2 + el.clientHeight / 2
  list.scrollTo({ top: Math.max(0, top), behavior: 'smooth' })
}

/** 用户手动滚动：暂停跟随，4 秒无操作后恢复并回到当前行 */
function pauseFollow(): void {
  following.value = false
  if (followTimer !== null) clearTimeout(followTimer)
  followTimer = setTimeout(() => {
    following.value = true
    followTimer = null
    scrollToActive()
  }, 4000)
}

function resumeFollow(): void {
  following.value = true
  if (followTimer !== null) {
    clearTimeout(followTimer)
    followTimer = null
  }
  scrollToActive()
}

/** 点歌词行 → 跳到那一句 */
function seekToLine(index: number): void {
  const line = lyrics.lines[index]
  if (!line) return
  player.clearError()
  player.seek(line.time + 0.05)
  resumeFollow()
}

function onSeekInput(event: Event): void {
  player.seek(Number((event.target as HTMLInputElement).value))
}

function close(): void {
  ui.closeLyrics()
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') close()
}

// 打开时加载当前歌的歌词；切歌时重新加载
watch(
  () => [ui.lyricsOpen, track.value?.id] as const,
  async ([open, id]) => {
    if (!open || !id) return
    following.value = true
    lineEls.value = []
    await lyrics.load(id)
    await nextTick()
    if (following.value) scrollToActive()
  },
  { immediate: true },
)

// 当前行变化时自动跟随（用户刚滚动过就不抢）
watch(currentIndex, () => {
  if (ui.lyricsOpen && following.value) scrollToActive()
})

// 歌词加载完成后补一次定位
watch(
  () => lyrics.lines.length,
  async () => {
    await nextTick()
    if (ui.lyricsOpen && following.value) scrollToActive()
  },
)

onMounted(() => document.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
  if (followTimer !== null) clearTimeout(followTimer)
})
</script>

<template>
  <Teleport to="body">
    <section v-if="ui.lyricsOpen" class="fs" role="dialog" aria-modal="true" aria-label="全屏歌词">
      <!-- 背景：封面模糊铺底 + 压暗，保证文字可读 -->
      <img v-if="cover" class="fs__backdrop" :src="cover" alt="" aria-hidden="true" />
      <div class="fs__scrim" aria-hidden="true" />

      <header class="fs__head">
        <div class="fs__brand">
          <AppIcon name="music" :size="16" />
          <span>正在播放</span>
        </div>
        <button type="button" class="fs__close" aria-label="关闭歌词" @click="close">
          <AppIcon name="close" :size="18" />
        </button>
      </header>

      <div v-if="track" class="fs__stage">
        <!-- 左：旋转唱片 + 唱臂（播放时唱针落在盘面，暂停时抬起） -->
        <div class="fs__disc-side">
          <div class="disc-stage">
            <div class="disc" :class="{ 'is-playing': player.isPlaying }">
              <div class="disc__spin" :class="['cover', `cover--${track.cover}`]">
                <img v-if="cover" class="disc__cover" :src="cover" :alt="`${track.title} 封面`" />
              </div>
              <span class="disc__label" aria-hidden="true" />
              <span class="disc__hole" aria-hidden="true" />
            </div>

            <svg class="tonearm" viewBox="0 0 100 100" aria-hidden="true">
              <g class="tonearm__arm" :class="{ 'is-playing': player.isPlaying }">
                <!-- 配重 -->
                <line class="tonearm__counterweight" x1="96" y1="10" x2="104.5" y2="-0.5" />
                <!-- 唱臂杆 -->
                <line class="tonearm__rod" x1="96" y1="10" x2="72" y2="40" />
                <!-- 磁头（headshell）+ 唱针 -->
                <g class="tonearm__head" transform="translate(72 40) rotate(-38.3)">
                  <rect x="-1.9" y="-1.4" width="3.8" height="7.2" rx="1" />
                  <line class="tonearm__needle" x1="0" y1="5.8" x2="0" y2="8.6" />
                </g>
              </g>
              <!-- 转轴底座 -->
              <circle class="tonearm__base" cx="96" cy="10" r="5.4" />
              <circle class="tonearm__pivot" cx="96" cy="10" r="2.2" />
            </svg>
          </div>
        </div>

        <!-- 右：歌词 -->
        <div class="fs__lyrics">
          <div class="fs__meta">
            <h1 class="fs__title ellipsis">{{ track.title }}</h1>
            <p class="fs__caption ellipsis">{{ track.caption || '本地作品' }}</p>
          </div>

          <p v-if="lyrics.loading" class="fs__hint">正在读取歌词…</p>
          <p v-else-if="lyrics.error" class="fs__hint fs__hint--error">{{ lyrics.error }}</p>
          <div v-else-if="!hasLyrics" class="fs__hint">
            <template v-if="instrumental">这首歌是纯器乐，没有歌词。</template>
            <template v-else>
              这一版没有算出歌词时间轴（模型这次没把歌词唱清楚）。
              <br />
              用 Base 模型生成，或在结果卡上点「换一版要歌词时间轴」，就有机会拿到。
            </template>
          </div>

          <div
            v-else
            ref="listEl"
            class="fs__list"
            @wheel.passive="pauseFollow"
            @touchstart.passive="pauseFollow"
            @pointerdown="pauseFollow"
          >
            <button
              v-for="(line, index) in lyrics.lines"
              :key="`${line.time}-${index}`"
              :ref="(el) => setLineRef(el as Element | null, index)"
              type="button"
              class="fs__line"
              :class="lineClass(index)"
              :aria-current="index === currentIndex ? 'true' : undefined"
              @click="seekToLine(index)"
            >
              {{ line.text }}
            </button>
          </div>

          <button v-if="hasLyrics && !following" type="button" class="fs__resume" @click="resumeFollow">
            <AppIcon name="chevron-down" :size="14" />
            回到当前歌词
          </button>
        </div>
      </div>

      <p v-else class="fs__empty">还没有在播放的歌曲，关闭后从作品库选一首吧。</p>

      <footer v-if="track" class="fs__bar">
        <button type="button" class="fs__ctrl fs__ctrl--side" aria-label="上一首" @click="player.prev()">
          <AppIcon name="skip-back" :size="20" />
        </button>
        <button type="button" class="fs__ctrl" :aria-label="player.isPlaying ? '暂停' : '播放'" @click="player.toggle()">
          <AppIcon :name="player.isPlaying ? 'pause' : 'play'" :size="28" />
        </button>
        <button type="button" class="fs__ctrl fs__ctrl--side" aria-label="下一首" @click="player.next()">
          <AppIcon name="skip-forward" :size="20" />
        </button>

        <span class="fs__time">{{ formatDuration(player.position) }}</span>
        <input
          class="fs__seek"
          type="range"
          min="0"
          :max="duration"
          step="0.1"
          :value="player.position"
          aria-label="播放进度"
          @input="onSeekInput"
        />
        <span class="fs__time fs__time--right">{{ formatDuration(duration) }}</span>
      </footer>
    </section>
  </Teleport>
</template>

<style scoped>
.fs {
  position: fixed;
  inset: 0;
  z-index: var(--z-toast);
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  padding: 26px 40px 30px;
  background: var(--bg);
  overflow: hidden;
}

.fs__backdrop {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  opacity: 0.35;
  filter: blur(64px) saturate(1.2);
  transform: scale(1.2);
  pointer-events: none;
}

.fs__scrim {
  position: absolute;
  inset: 0;
  background:
    radial-gradient(circle at 28% 30%, transparent 0%, var(--bg) 68%),
    linear-gradient(180deg, transparent 0%, var(--bg) 92%);
  pointer-events: none;
}

.fs__head {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.fs__brand {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--text-3);
  font-size: var(--fs-12);
  letter-spacing: 0.08em;
}

.fs__close {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-2);
  transition: background var(--dur) var(--ease-out), color var(--dur) var(--ease-out);
}

.fs__close:hover {
  background: var(--surface-3);
  color: var(--text-1);
}

.fs__stage {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: clamp(48px, 7vw, 120px);
  min-height: 0;
  padding: 8px 0;
}

/* ---------------- 左：旋转唱片 + 唱臂 ---------------- */

.fs__disc-side {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: center;
}

/* 舞台比唱片略大，唱臂的转轴要落在盘外右上角 */
.disc-stage {
  position: relative;
  width: clamp(300px, 47vh, 540px);
  aspect-ratio: 1;
}

.disc {
  position: absolute;
  inset: 8%;
  border-radius: 50%;
  background: var(--bg);
  box-shadow: var(--shadow-pop);
}

/* 旋转的是整块盘面：暂停时 animation-play-state 停住，角度不会回弹 */
.disc__spin {
  position: absolute;
  inset: 0;
  border-radius: 50%;
  overflow: hidden;
  animation: disc-spin 18s linear infinite;
  animation-play-state: paused;
}

.disc.is-playing .disc__spin {
  animation-play-state: running;
}

.disc__cover {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

/* 中心标签与轴孔：黑胶唱片的视觉锚点 */
.disc__label {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 19%;
  aspect-ratio: 1;
  border-radius: 50%;
  background: var(--surface);
  border: 1px solid var(--border-strong);
  transform: translate(-50%, -50%);
}

.disc__hole {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 4%;
  aspect-ratio: 1;
  border-radius: 50%;
  background: var(--bg);
  border: 1px solid var(--border);
  transform: translate(-50%, -50%);
}

/* 盘沿一圈极细高光，让黑胶轮廓更清楚 */
.disc::after {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: 50%;
  box-shadow: inset 0 0 0 1px var(--border-strong);
  pointer-events: none;
}

@keyframes disc-spin {
  to {
    transform: rotate(360deg);
  }
}

/* ---------------- 唱臂 / 磁头 ---------------- */

.tonearm {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  overflow: visible;
  pointer-events: none;
  filter: drop-shadow(0 6px 10px var(--scrim));
}

/*
 * 绕转轴 (96,10) 旋转：播放时唱针落在盘面（0deg），暂停时抬起到盘外（-34deg）。
 * transform-box: view-box 让 transform-origin 用 viewBox 坐标，缩放时角度不变形。
 */
.tonearm__arm {
  transform-box: view-box;
  transform-origin: 96px 10px;
  transform: rotate(-34deg);
  transition: transform 600ms var(--ease-out);
}

.tonearm__arm.is-playing {
  transform: rotate(0deg);
}

.tonearm__rod {
  stroke: var(--surface-4);
  stroke-width: 2.2;
  stroke-linecap: round;
}

.tonearm__counterweight {
  stroke: var(--text-3);
  stroke-width: 6.4;
  stroke-linecap: round;
}

.tonearm__head rect {
  fill: var(--text-3);
}

.tonearm__needle {
  stroke: var(--text-2);
  stroke-width: 0.9;
  stroke-linecap: round;
}

.tonearm__base {
  fill: var(--surface-3);
  stroke: var(--border-strong);
  stroke-width: 0.6;
}

.tonearm__pivot {
  fill: var(--text-3);
}

/* ---------------- 右：歌词 ---------------- */

.fs__lyrics {
  position: relative;
  flex: 1 1 auto;
  display: flex;
  flex-direction: column;
  gap: var(--gap-lg);
  min-width: 0;
  height: 100%;
  max-width: 560px;
}

.fs__meta {
  flex: none;
}

.fs__title {
  color: var(--text-1);
  font-size: var(--fs-22);
  font-weight: var(--fw-semibold);
}

.fs__caption {
  margin-top: 6px;
  color: var(--text-4);
  font-size: var(--fs-13);
}

.fs__list {
  position: relative;
  flex: 1;
  min-height: 0;
  padding: 12vh 0;
  overflow-y: auto;
  scrollbar-width: none;
  overscroll-behavior: contain;
}

.fs__list::-webkit-scrollbar {
  display: none;
}

.fs__line {
  display: block;
  width: 100%;
  padding: 9px 0;
  color: var(--text-4);
  font-size: var(--fs-20);
  line-height: 1.45;
  text-align: left;
  opacity: 0.55;
  cursor: pointer;
  transition:
    color var(--dur) var(--ease-out),
    opacity var(--dur) var(--ease-out),
    font-size var(--dur-slow) var(--ease-out),
    transform var(--dur) var(--ease-out);
}

.fs__line:hover {
  color: var(--text-2);
}

.fs__line.is-near {
  color: var(--text-3);
  opacity: 0.8;
}

.fs__line.is-active {
  color: var(--text-1);
  font-size: var(--fs-26);
  font-weight: var(--fw-semibold);
  opacity: 1;
  transform: translateX(4px);
}

.fs__hint {
  flex: 1;
  display: flex;
  align-items: center;
  color: var(--text-3);
  font-size: var(--fs-15);
  line-height: 1.8;
}

.fs__hint--error {
  color: var(--danger);
}

.fs__resume {
  position: absolute;
  left: 50%;
  bottom: 2px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 14px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-2);
  font-size: var(--fs-12);
  transform: translateX(-50%);
  box-shadow: var(--shadow-pop);
}

.fs__resume:hover {
  color: var(--text-1);
}

.fs__empty {
  position: relative;
  z-index: 1;
  display: grid;
  place-items: center;
  color: var(--text-3);
  font-size: var(--fs-15);
}

/* ---------------- 底部控制条 ---------------- */

.fs__bar {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--gap-lg);
  width: 100%;
  max-width: 980px;
  height: 56px;
  margin: 0 auto;
  padding: 0 8px;
}

.fs__ctrl {
  display: grid;
  place-items: center;
  flex: none;
  width: 44px;
  height: 44px;
  border-radius: var(--radius-pill);
  color: var(--text-1);
}

.fs__ctrl--side {
  color: var(--text-2);
}

.fs__ctrl:hover {
  background: var(--surface-2);
}

.fs__time {
  flex: none;
  min-width: 44px;
  color: var(--text-3);
  font-size: var(--fs-12);
  font-variant-numeric: tabular-nums;
}

.fs__time--right {
  text-align: right;
}

.fs__seek {
  flex: 1;
  height: 4px;
  accent-color: var(--accent);
  cursor: pointer;
}

/* 窄屏：唱片缩小、上下堆叠，歌词仍可滚动 */
@media (max-width: 900px) {
  .fs {
    padding: 18px 20px 22px;
  }

  .fs__stage {
    flex-direction: column;
    justify-content: center;
    gap: 18px;
  }

  .disc-stage {
    width: clamp(180px, 30vh, 300px);
  }

  .fs__lyrics {
    flex: 1 1 auto;
    width: 100%;
    max-width: none;
  }

  .fs__line.is-active {
    font-size: var(--fs-20);
  }
}
</style>
