<script setup lang="ts">
/**
 * AdvancedMenu —— 「高级」下拉：分轨 / 加层 / 续写（都需要 base 模型）。
 *
 * 四个主分段放不下七个模式，这三个放进二级菜单。浮层按 PITFALLS L8 的做法
 * Teleport 到 body + position: fixed，避免被创作区的滚动容器裁掉。
 */
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

import AppIcon from '@/components/ui/AppIcon.vue'

interface MenuOption {
  value: string
  label: string
  /** 一行说明，直接显示在菜单项里（这些能力不常用，写清楚更省事） */
  hint?: string
}

const props = defineProps<{
  modelValue: string
  options: MenuOption[]
  /** 当前是否处于某个高级模式 */
  active: boolean
}>()

const emit = defineEmits<{ select: [value: string] }>()

const open = ref(false)
const trigger = ref<HTMLElement | null>(null)
const panel = ref<HTMLElement | null>(null)
const position = ref({ top: 0, left: 0 })

const activeLabel = () => props.options.find((item) => item.value === props.modelValue)?.label

function place(): void {
  const rect = trigger.value?.getBoundingClientRect()
  if (!rect) return
  const width = 248
  position.value = {
    top: rect.bottom + 8,
    // 右对齐触发按钮，但不能超出视口
    left: Math.max(8, Math.min(rect.right - width, window.innerWidth - width - 8)),
  }
}

function toggle(): void {
  open.value = !open.value
  if (open.value) {
    void nextTick(() => {
      place()
      // 菜单 Teleport 到 body，Tab 顺序在文档末尾：打开后直接把焦点送进去
      focusItem(0)
    })
  }
}

/** 在菜单项之间移动焦点（offset 为相对位移，0 表示第一项） */
function focusItem(offset: number): void {
  const items = Array.from(
    panel.value?.querySelectorAll<HTMLButtonElement>('.advanced__item') ?? [],
  )
  if (items.length === 0) return
  if (offset === 0) {
    items[0].focus()
    return
  }
  const index = items.indexOf(document.activeElement as HTMLButtonElement)
  const next = (index + offset + items.length) % items.length
  items[next].focus()
}

function onMenuKeydown(event: KeyboardEvent): void {
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    focusItem(1)
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    focusItem(-1)
  } else if (event.key === 'Escape') {
    event.preventDefault()
    open.value = false
    trigger.value?.focus()
  }
}

function select(value: string): void {
  emit('select', value)
  open.value = false
  trigger.value?.focus()
}

function onPointerDown(event: PointerEvent): void {
  if (!open.value) return
  const target = event.target as Node | null
  if (!target) return
  if (trigger.value?.contains(target) || panel.value?.contains(target)) return
  open.value = false
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') open.value = false
}

onMounted(() => {
  document.addEventListener('pointerdown', onPointerDown)
  document.addEventListener('keydown', onKeydown)
  window.addEventListener('resize', place)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onPointerDown)
  document.removeEventListener('keydown', onKeydown)
  window.removeEventListener('resize', place)
})
</script>

<template>
  <div class="advanced">
    <button
      ref="trigger"
      class="advanced__trigger"
      :class="{ 'is-active': active }"
      type="button"
      aria-haspopup="menu"
      :aria-expanded="open"
      @click="toggle"
    >
      <span>{{ active ? activeLabel() : '高级' }}</span>
      <AppIcon name="chevron-down" :size="14" :class="['advanced__chevron', { 'is-open': open }]" />
    </button>

    <Teleport to="body">
      <ul
        v-if="open"
        ref="panel"
        class="advanced__menu"
        role="menu"
        :style="{ top: position.top + 'px', left: position.left + 'px' }"
        @keydown="onMenuKeydown"
      >
        <li v-for="option in options" :key="option.value" role="none">
          <button
            class="advanced__item"
            :class="{ 'is-selected': option.value === modelValue }"
            type="button"
            role="menuitem"
            @click="select(option.value)"
          >
            <span class="advanced__item-main">
              <span class="advanced__label">{{ option.label }}</span>
              <span v-if="option.hint" class="advanced__hint">{{ option.hint }}</span>
            </span>
            <AppIcon v-if="option.value === modelValue" name="check" :size="14" />
          </button>
        </li>
        <li class="advanced__note" role="none">这三项需要 base 模型，切换约 9 秒</li>
      </ul>
    </Teleport>
  </div>
</template>

<style scoped>
.advanced {
  position: relative;
  flex: none;
}

.advanced__trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 12px;
  border-radius: var(--radius-pill);
  color: var(--text-2);
  font-size: var(--fs-13);
  transition: background var(--dur) var(--ease-out), color var(--dur) var(--ease-out);
}

.advanced__trigger:hover {
  background: var(--surface-2);
  color: var(--text-1);
}

.advanced__trigger.is-active {
  background: var(--surface-3);
  color: var(--text-1);
}

.advanced__chevron {
  transition: transform var(--dur) var(--ease-out);
}

.advanced__chevron.is-open {
  transform: rotate(180deg);
}

.advanced__menu {
  position: fixed;
  z-index: var(--z-dropdown);
  width: 248px;
  padding: var(--gap-sm);
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  background: var(--surface-2);
  box-shadow: var(--shadow-pop);
}

.advanced__item {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--gap-md);
  width: 100%;
  padding: 8px 12px;
  border-radius: var(--radius-thumb);
  color: var(--text-2);
  font-size: var(--fs-14);
  text-align: left;
}

.advanced__item-main {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.advanced__label {
  color: inherit;
  font-size: var(--fs-14);
}

.advanced__hint {
  color: var(--text-4);
  font-size: var(--fs-11);
  line-height: 1.5;
}

.advanced__item:hover {
  background: var(--surface-3);
  color: var(--text-1);
}

.advanced__item.is-selected {
  color: var(--text-1);
}

.advanced__item.is-selected :deep(svg) {
  color: var(--accent);
}

.advanced__note {
  margin-top: 4px;
  padding: 6px 12px 2px;
  border-top: 1px solid var(--border);
  color: var(--text-4);
  font-size: var(--fs-11);
  line-height: 1.5;
}
</style>
