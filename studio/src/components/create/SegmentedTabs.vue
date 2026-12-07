<script setup lang="ts">
/**
 * SegmentedTabs —— 分段控件（灵感 / 自定义 / 翻唱 / 重绘）。
 *
 * 容器为纯黑胶囊，选中项换成 --surface-3 底。
 * 每个选项可以带一句 `hint`：鼠标悬停（或键盘聚焦）时在下方弹出说明，
 * 告诉用户这个模式到底要填什么、和别的模式有什么区别。
 */

import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

interface SegmentOption {
  value: string
  label: string
  /** 悬停说明（不填则不弹） */
  hint?: string
}

const props = defineProps<{
  modelValue: string
  options: SegmentOption[]
}>()

const emit = defineEmits<{ 'update:modelValue': [value: string] }>()

/** 当前悬停/聚焦的选项与弹层位置（fixed 坐标，避免被面板裁切） */
const hintValue = ref<string | null>(null)
const anchor = ref<{ left: number; top: number }>({ left: 0, top: 0 })
let showTimer: ReturnType<typeof setTimeout> | null = null

const hintText = computed(
  () => props.options.find((option) => option.value === hintValue.value)?.hint ?? '',
)

/** 弹层宽度上限，用于把位置夹在视口内 */
const TIP_MAX_WIDTH = 280

function place(event: Event): void {
  const target = event.currentTarget as HTMLElement | null
  if (!target) return
  const rect = target.getBoundingClientRect()
  const width = Math.min(TIP_MAX_WIDTH, window.innerWidth - 16)
  // 优先与选项左对齐，靠近右边时向左收
  const left = Math.max(8, Math.min(rect.left, window.innerWidth - width - 8))
  anchor.value = { left, top: rect.bottom + 10 }
}

function show(option: SegmentOption, event: Event): void {
  if (!option.hint) return
  place(event)
  if (showTimer !== null) clearTimeout(showTimer)
  showTimer = setTimeout(() => {
    hintValue.value = option.value
    showTimer = null
  }, 220)
}

function hide(): void {
  if (showTimer !== null) {
    clearTimeout(showTimer)
    showTimer = null
  }
  hintValue.value = null
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') hide()
}

function select(value: string): void {
  hide()
  if (value !== props.modelValue) emit('update:modelValue', value)
}

onBeforeUnmount(() => {
  if (showTimer !== null) clearTimeout(showTimer)
  document.removeEventListener('keydown', onKeydown)
})

onMounted(() => document.addEventListener('keydown', onKeydown))
</script>

<template>
  <div class="segmented" role="tablist" aria-label="创作模式">
    <button
      v-for="option in options"
      :key="option.value"
      class="segmented__item"
      :class="{ 'is-active': option.value === modelValue }"
      type="button"
      role="tab"
      :aria-selected="option.value === modelValue"
      :aria-describedby="option.hint ? 'segmented-hint' : undefined"
      @click="select(option.value)"
      @mouseenter="show(option, $event)"
      @mouseleave="hide"
      @focus="show(option, $event)"
      @blur="hide"
    >
      {{ option.label }}
    </button>
  </div>

  <Teleport to="body">
    <div
      v-if="hintText"
      id="segmented-hint"
      class="seg-hint"
      role="tooltip"
      :style="{ left: `${anchor.left}px`, top: `${anchor.top}px`, maxWidth: `${TIP_MAX_WIDTH}px` }"
    >
      {{ hintText }}
    </div>
  </Teleport>
</template>

<style scoped>
.segmented {
  display: flex;
  width: max-content;
  min-width: 249px;
  height: var(--h-seg);
  flex: none;
  border-radius: var(--radius-pill);
  background: var(--bg);
  overflow: hidden;
}

.segmented__item {
  flex: 1 1 auto;
  height: 100%;
  padding: 0 18px;
  border-radius: var(--radius-pill);
  color: var(--text-2);
  font-size: var(--fs-15);
  font-weight: var(--fw-regular);
  white-space: nowrap;
  transition:
    background var(--dur) var(--ease-out),
    color var(--dur) var(--ease-out);
}

.segmented__item:hover {
  color: var(--text-1);
}

.segmented__item.is-active {
  background: var(--surface-3);
  color: var(--text-1);
}

/* 悬停说明：挂在 body 上的 fixed 浮层，不占版面也不会被面板裁切 */
.seg-hint {
  position: fixed;
  z-index: var(--z-toast);
  padding: 9px 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-thumb);
  background: var(--surface-2);
  box-shadow: var(--shadow-pop);
  color: var(--text-2);
  font-size: var(--fs-12);
  line-height: 1.6;
  pointer-events: none;
}
</style>
