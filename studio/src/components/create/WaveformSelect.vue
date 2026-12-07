<script setup lang="ts">
/**
 * WaveformSelect —— 音频波形 + 拖选区间（局部重绘用）。
 *
 * 只引入 WaveSurfer.js 一个依赖：波形渲染、播放、选区都交给它，组件只负责
 * 「把选区换算成秒数并抛给父组件」。颜色一律从 tokens.css 读计算值，
 * 组件里不写任何色值（项目铁律）。
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import WaveSurfer from 'wavesurfer.js'
import RegionsPlugin from 'wavesurfer.js/plugins/regions'

import { registerPreviewStopper, stopOtherPreviews } from '@/composables/usePreviewBus'
import { MIN_REPAINT_SECONDS } from '@/api/generate'
import { usePlayerStore } from '@/stores/player'

const props = defineProps<{
  /** 素材音频流地址 */
  url: string
  /** 音频时长（秒），用于显示与边界提示 */
  duration: number | null
  start: number | null
  end: number | null
  disabled?: boolean
}>()

const emit = defineEmits<{ 'update:selection': [value: { start: number; end: number } | null] }>()

type RegionsInstance = ReturnType<typeof RegionsPlugin.create>
type RegionInstance = ReturnType<RegionsInstance['addRegion']>

const host = ref<HTMLDivElement | null>(null)
const ready = ref(false)
const loading = ref(true)
const playing = ref(false)
const error = ref('')
const localStart = ref<number | null>(props.start)
const localEnd = ref<number | null>(props.end)

let wavesurfer: WaveSurfer | null = null
let regions: RegionsInstance | null = null
let currentRegion: RegionInstance | null = null
/** 程序化创建选区时别再回头触发一次 emit */
let syncing = false
const player = usePlayerStore()
let unregisterStopper: (() => void) | null = null

/** 从 CSS 变量取色：组件里不出现色值字面量 */
function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

function formatSeconds(value: number | null): string {
  if (value === null) return '—'
  const total = Math.max(0, value)
  const minutes = Math.floor(total / 60)
  const seconds = total % 60
  return `${minutes}:${seconds.toFixed(1).padStart(4, '0')}`
}

const selectionText = computed(() => {
  if (localStart.value === null || localEnd.value === null) return '未选择区间'
  return `${formatSeconds(localStart.value)} – ${formatSeconds(localEnd.value)}（${(localEnd.value - localStart.value).toFixed(1)} 秒）`
})

const tooShort = computed(() => {
  if (localStart.value === null || localEnd.value === null) return false
  return localEnd.value - localStart.value < MIN_REPAINT_SECONDS
})

function applySelection(region: RegionInstance | null): void {
  if (!region) {
    localStart.value = null
    localEnd.value = null
    emit('update:selection', null)
    return
  }
  const start = Math.max(0, region.start)
  const end = Math.min(props.duration ?? region.end, region.end)
  localStart.value = Math.round(start * 10) / 10
  localEnd.value = Math.round(end * 10) / 10
  emit('update:selection', { start: localStart.value, end: localEnd.value })
}

function drawSelection(start: number, end: number): void {
  if (!regions) return
  syncing = true
  currentRegion?.remove()
  currentRegion = regions.addRegion({
    start,
    end,
    color: token('--accent-soft'),
    drag: true,
    resize: true,
  })
  syncing = false
}

function clearSelection(): void {
  currentRegion?.remove()
  currentRegion = null
  applySelection(null)
}

function destroy(): void {
  wavesurfer?.destroy()
  wavesurfer = null
  regions = null
  currentRegion = null
  ready.value = false
  playing.value = false
}

function build(url: string): void {
  destroy()
  if (!host.value) return
  loading.value = true
  error.value = ''
  const instance = WaveSurfer.create({
    container: host.value as HTMLElement,
    url,
    height: 64,
    waveColor: token('--surface-4'),
    progressColor: token('--text-3'),
    cursorColor: token('--text-2'),
    barWidth: 2,
    barGap: 1,
    barRadius: 2,
    normalize: true,
  })
  wavesurfer = instance
  const plugin = instance.registerPlugin(RegionsPlugin.create())
  regions = plugin
  plugin.enableDragSelection({ color: token('--accent-soft') }, 0.2)
  plugin.on('region-created', (region) => {
    if (syncing) return
    // 只保留最新的一段：把上一段删掉，避免叠出多个选区
    if (currentRegion && currentRegion !== region) currentRegion.remove()
    currentRegion = region
    applySelection(region)
  })
  plugin.on('region-updated', (region) => {
    if (syncing) return
    applySelection(region)
  })
  instance.on('ready', () => {
    ready.value = true
    loading.value = false
  })
  instance.on('play', () => {
    playing.value = true
  })
  instance.on('pause', () => {
    playing.value = false
  })
  instance.on('error', () => {
    loading.value = false
    error.value = '波形加载失败：素材可能已过期，请重新上传'
  })
  // 父组件已有的选区（例如刷新后恢复）画回去
  if (props.start !== null && props.end !== null) drawSelection(props.start, props.end)
}

function togglePlay(): void {
  if (!wavesurfer || !ready.value) return
  if (playing.value) {
    wavesurfer.pause()
    return
  }
  // 三处发声源互斥：先停素材试听，再停底部播放器
  stopOtherPreviews(stopWaveform)
  player.pause()
  void wavesurfer.playPause()
}

/** 供试听总线调用：把波形自己的播放停掉 */
function stopWaveform(): void {
  wavesurfer?.pause()
  playing.value = false
}

onBeforeUnmount(() => {
  unregisterStopper?.()
  destroy()
})

// 容器 ref 要等挂载后才存在，所以首帧不能放在 watch(immediate) 里建波形
onMounted(() => {
  unregisterStopper = registerPreviewStopper(stopWaveform)
  if (props.url) build(props.url)
})

watch(
  () => props.url,
  (url) => {
    localStart.value = null
    localEnd.value = null
    if (url) build(url)
    else destroy()
  },
)

watch(
  () => [props.start, props.end] as const,
  ([start, end]) => {
    if (start === null || end === null) {
      if (currentRegion) clearSelection()
      return
    }
    if (start === localStart.value && end === localEnd.value) return
    drawSelection(start, end)
    localStart.value = start
    localEnd.value = end
  },
)
</script>

<template>
  <div class="waveform">
    <div class="waveform__toolbar">
      <button class="waveform__play" type="button" :disabled="!ready || disabled" @click="togglePlay">
        {{ playing ? '暂停' : '试听' }}
      </button>
      <span class="waveform__selection" :class="{ 'is-warning': tooShort }">{{ selectionText }}</span>
      <button
        v-if="localStart !== null"
        class="waveform__clear"
        type="button"
        :disabled="disabled"
        @click="clearSelection"
      >
        清除
      </button>
    </div>

    <div class="waveform__host">
      <div ref="host" class="waveform__canvas" />
      <p v-if="loading" class="waveform__overlay">正在加载波形…</p>
      <p v-else-if="!ready" class="waveform__overlay">{{ error || '暂无波形' }}</p>
    </div>

    <p class="waveform__hint">
      在波形上按住拖动即可选区；只重绘选中的这一段，选区外保留原曲。
      <span v-if="tooShort" class="waveform__warn">区间太短，至少 {{ MIN_REPAINT_SECONDS }} 秒。</span>
    </p>
  </div>
</template>

<style scoped>
.waveform {
  display: flex;
  flex-direction: column;
  gap: var(--gap-sm);
}

.waveform__toolbar {
  display: flex;
  align-items: center;
  gap: var(--gap-md);
}

.waveform__play {
  height: 28px;
  padding: 0 12px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-2);
  font-size: var(--fs-12);
}

.waveform__play:hover:not(:disabled) {
  background: var(--surface-2-hover);
  color: var(--text-1);
}

.waveform__play:disabled {
  opacity: 0.45;
}

.waveform__selection {
  flex: 1;
  color: var(--text-3);
  font-size: var(--fs-12);
}

.waveform__selection.is-warning {
  color: var(--danger);
}

.waveform__clear {
  color: var(--text-4);
  font-size: var(--fs-12);
}

.waveform__clear:hover {
  color: var(--text-1);
}

.waveform__host {
  position: relative;
  min-height: 64px;
  border-radius: var(--radius-thumb);
  background: var(--surface-2);
  overflow: hidden;
}

.waveform__canvas {
  min-height: 64px;
}

.waveform__overlay {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  color: var(--text-4);
  font-size: var(--fs-12);
  pointer-events: none;
}

.waveform__hint {
  color: var(--text-4);
  font-size: var(--fs-11);
  line-height: 1.5;
}

.waveform__warn {
  color: var(--danger);
  margin-left: 6px;
}
</style>
