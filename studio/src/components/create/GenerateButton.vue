<script setup lang="ts">
/**
 * GenerateButton —— 主行动按钮（生成 / 润色中 / 生成中…）。
 *
 * 整行宽、高 75 的蓝色胶囊；busy 时按钮内显示 spinner 并禁用。
 */

import { computed } from 'vue'

const props = defineProps<{
  busy: boolean
  label?: string
  /** busy 时替换的文案（润色中…/提交中…/生成中…） */
  busyLabel?: string
}>()

const emit = defineEmits<{ click: [] }>()

const text = computed(() => (props.busy ? (props.busyLabel ?? '生成中…') : (props.label ?? '生成')))
</script>

<template>
  <button class="cta" type="button" :disabled="busy" :aria-busy="busy" @click="emit('click')">
    <span v-if="busy" class="cta__spinner" aria-hidden="true" />
    <span>{{ text }}</span>
  </button>
</template>

<style scoped>
.cta {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--gap-xl);
  width: 100%;
  height: var(--h-cta);
  flex: none;
  border-radius: var(--radius-pill);
  background: var(--accent);
  color: var(--on-accent);
  font-size: var(--fs-17);
  font-weight: var(--fw-medium);
  transition:
    background var(--dur) var(--ease-out),
    opacity var(--dur) var(--ease-out);
}

.cta:hover:not(:disabled) {
  background: var(--accent-hover);
}

.cta:active:not(:disabled) {
  transform: scale(0.995);
}

.cta:disabled {
  opacity: 0.8;
  cursor: default;
}

.cta__spinner {
  width: 16px;
  height: 16px;
  border: 2px solid var(--on-accent);
  border-right-color: transparent;
  border-radius: var(--radius-pill);
  animation: cta-spin 700ms linear infinite;
}

@keyframes cta-spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
