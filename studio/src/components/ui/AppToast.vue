<script setup lang="ts">
/**
 * AppToast —— 全局轻提示（P2 用于「暂未开放」类占位反馈）。
 */

import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
</script>

<template>
  <Transition name="toast">
    <div v-if="ui.visible" class="toast" role="status" aria-live="polite">
      {{ ui.message }}
    </div>
  </Transition>
</template>

<style scoped>
.toast {
  position: fixed;
  top: var(--gap-3xl);
  right: var(--gap-3xl);
  z-index: var(--z-toast);
  max-width: 360px;
  padding: var(--gap-md) var(--gap-2xl);
  border: 1px solid var(--border);
  border-radius: var(--radius-tile);
  background: var(--surface-2);
  color: var(--text-1);
  font-size: var(--fs-14);
  line-height: 1.6;
  box-shadow: var(--shadow-pop);
  pointer-events: none;
}

.toast-enter-active,
.toast-leave-active {
  transition:
    opacity var(--dur) var(--ease-out),
    transform var(--dur) var(--ease-out);
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateX(var(--gap-lg));
}
</style>
