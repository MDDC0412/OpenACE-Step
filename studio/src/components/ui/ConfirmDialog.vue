<script setup lang="ts">
/**
 * ConfirmDialog —— 通用确认弹窗（危险操作二次确认）。
 *
 * 点遮罩空白处 / Esc / 右上角 × 均 emit cancel；busy 时所有入口禁用，
 * 避免请求进行中重复触发或误关。
 */

import { onBeforeUnmount, watch } from 'vue'

import AppIcon from '@/components/ui/AppIcon.vue'

const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    message: string
    confirmLabel?: string
    cancelLabel?: string
    /** true 时确认按钮用危险色 */
    danger?: boolean
    /** true 时确认按钮显示 spinner 并禁用 */
    busy?: boolean
  }>(),
  { confirmLabel: '确定', cancelLabel: '取消', danger: false, busy: false },
)
const emit = defineEmits<{ confirm: []; cancel: [] }>()

function cancel(): void {
  if (props.busy) return
  emit('cancel')
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') cancel()
}

// Esc 用 window 监听：遮罩打开时焦点不一定在弹窗内
watch(
  () => props.open,
  (open) => {
    if (open) document.addEventListener('keydown', onKeydown)
    else document.removeEventListener('keydown', onKeydown)
  },
  { immediate: true },
)
onBeforeUnmount(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="overlay" @click.self="cancel">
      <section class="dialog" role="dialog" aria-modal="true" aria-labelledby="confirm-title">
        <header class="dialog__head">
          <h2 id="confirm-title" class="dialog__title">{{ title }}</h2>
          <button type="button" class="dialog__close" aria-label="关闭" :disabled="busy" @click="cancel">
            <AppIcon name="close" :size="16" />
          </button>
        </header>

        <p class="dialog__message">{{ message }}</p>

        <footer class="dialog__foot">
          <button type="button" class="btn" :disabled="busy" @click="cancel">{{ cancelLabel }}</button>
          <button type="button" class="btn" :class="danger ? 'btn--danger' : 'btn--primary'" :disabled="busy" @click="emit('confirm')">
            <span v-if="busy" class="spinner" aria-hidden="true" />
            <span>{{ busy ? '处理中…' : confirmLabel }}</span>
          </button>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.overlay {
  position: fixed; inset: 0; z-index: var(--z-toast);
  display: grid; place-items: center; padding: var(--gap-3xl);
  background: rgb(0 0 0 / 62%);
}
.dialog {
  display: flex; flex-direction: column; width: min(400px, 100%); max-height: 86vh;
  border: 1px solid var(--border); border-radius: var(--radius-card);
  background: var(--surface); box-shadow: var(--shadow-pop); overflow: hidden;
}
.dialog__head { display: flex; align-items: center; justify-content: space-between; gap: var(--gap-md); padding: 18px 20px 8px; }
.dialog__title { font-size: var(--fs-16); font-weight: var(--fw-semibold); color: var(--text-1); }
.dialog__close { display: grid; place-items: center; flex: none; width: 30px; height: 30px; border-radius: var(--radius-pill); color: var(--text-3); }
.dialog__close:hover:not(:disabled) { background: var(--surface-2); color: var(--text-1); }
.dialog__close:disabled { opacity: 0.5; cursor: default; }
.dialog__message {
  padding: 0 20px 20px; overflow-y: auto;
  color: var(--text-3); font-size: var(--fs-13); line-height: var(--lh-normal);
  white-space: pre-line; word-break: break-word;
}
.dialog__foot { display: flex; justify-content: flex-end; gap: var(--gap-md); padding: 12px 20px 18px; border-top: 1px solid var(--border); }
.btn {
  display: inline-flex; align-items: center; gap: var(--gap-md);
  height: 36px; padding: 0 18px; border-radius: var(--radius-pill);
  background: var(--surface-2); color: var(--text-1); font-size: var(--fs-13);
}
.btn:hover:not(:disabled) { background: var(--surface-3); }
.btn--primary { background: var(--accent); color: var(--on-accent); }
.btn--primary:hover:not(:disabled) { background: var(--accent-hover); }
.btn--danger { background: var(--danger); color: var(--on-accent); }
.btn--danger:hover:not(:disabled) { opacity: 0.88; }
.btn:disabled { opacity: 0.6; cursor: default; }
.spinner {
  flex: none; width: 14px; height: 14px;
  border: 2px solid var(--surface-4); border-top-color: var(--text-1);
  border-radius: var(--radius-pill); animation: confirm-spin 0.8s linear infinite;
}
@keyframes confirm-spin { to { transform: rotate(360deg); } }
</style>
