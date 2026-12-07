<script setup lang="ts">
/**
 * ModelSelect —— 模型下拉（自动 / turbo / base）。
 *
 * 触发按钮 168×46、1px --surface-3 描边胶囊；菜单右对齐、点击外部或 Esc 关闭。
 * 本机 6GB 显存只有 2B turbo 可用，不可用项标灰并给出说明。
 */

import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import AppIcon from '@/components/ui/AppIcon.vue'
import type { ModelOption } from '@/types'

const props = defineProps<{
  modelValue: string
  options: ModelOption[]
}>()

const emit = defineEmits<{ 'update:modelValue': [value: string] }>()

const open = ref(false)
const root = ref<HTMLElement | null>(null)

const current = computed(
  () => props.options.find((option) => option.value === props.modelValue) ?? props.options[0],
)

function toggle(): void {
  open.value = !open.value
}

function choose(option: ModelOption): void {
  if (!option.available) return
  emit('update:modelValue', option.value)
  open.value = false
}

function onPointerDown(event: PointerEvent): void {
  if (!open.value) return
  const target = event.target as Node | null
  if (root.value && target && !root.value.contains(target)) open.value = false
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') open.value = false
}

onMounted(() => {
  document.addEventListener('pointerdown', onPointerDown)
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onPointerDown)
  document.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div ref="root" class="model">
    <button
      class="model__trigger"
      type="button"
      aria-haspopup="listbox"
      :aria-expanded="open"
      @click="toggle"
    >
      <span class="model__label">{{ current?.label ?? '选择模型' }}</span>
      <AppIcon name="chevron-down" :size="16" class="model__chevron" :class="{ 'is-open': open }" />
    </button>

    <Transition name="menu">
      <ul v-if="open" class="model__menu" role="listbox" aria-label="模型">
        <li v-for="option in options" :key="option.value" role="none">
          <button
            class="model__option"
            :class="{
              'is-selected': option.value === modelValue,
              'is-disabled': !option.available,
            }"
            type="button"
            role="option"
            :aria-selected="option.value === modelValue"
            :aria-disabled="!option.available"
            @click="choose(option)"
          >
            <span class="model__option-main">
              <span class="model__option-name">{{ option.label }}</span>
              <span v-if="option.hint" class="model__option-hint">{{ option.hint }}</span>
            </span>
            <AppIcon
              v-if="option.value === modelValue"
              name="check"
              :size="16"
              class="model__check"
            />
          </button>
        </li>
      </ul>
    </Transition>
  </div>
</template>

<style scoped>
.model {
  position: relative;
  flex: none;
}

.model__trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-md);
  /* 参考图是 168px 胶囊（装的是短标签 "XL"）；本机可用模型名更长，放宽到 184 避免省略号 */
  width: 184px;
  height: var(--h-seg);
  padding: 0 14px;
  border: 1px solid var(--surface-3);
  border-radius: var(--radius-pill);
  color: var(--text-1);
  font-size: var(--fs-13);
  transition: border-color var(--dur) var(--ease-out);
}

.model__trigger:hover {
  border-color: var(--surface-4);
}

.model__label {
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.model__chevron {
  color: var(--text-2);
  transition: transform var(--dur) var(--ease-out);
}

.model__chevron.is-open {
  transform: rotate(180deg);
}

.model__menu {
  position: absolute;
  top: calc(100% + 8px);
  right: 0;
  z-index: var(--z-dropdown);
  width: 268px;
  padding: var(--gap-sm);
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  background: var(--surface-2);
  box-shadow: var(--shadow-pop);
}

.model__option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-md);
  width: 100%;
  padding: 10px 12px;
  border-radius: var(--radius-thumb);
  color: var(--text-2);
  text-align: left;
  transition:
    background var(--dur) var(--ease-out),
    color var(--dur) var(--ease-out);
}

.model__option:hover {
  background: var(--surface-3);
  color: var(--text-1);
}

.model__option.is-selected {
  color: var(--text-1);
}

.model__option.is-disabled {
  color: var(--text-4);
  cursor: not-allowed;
}

.model__option.is-disabled:hover {
  background: transparent;
  color: var(--text-4);
}

.model__option-main {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.model__option-name {
  font-size: var(--fs-14);
}

.model__option-hint {
  font-size: var(--fs-11);
  color: var(--text-4);
}

.model__check {
  color: var(--accent);
}

.menu-enter-active,
.menu-leave-active {
  transition:
    opacity var(--dur-fast) var(--ease-out),
    transform var(--dur-fast) var(--ease-out);
}

.menu-enter-from,
.menu-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>
