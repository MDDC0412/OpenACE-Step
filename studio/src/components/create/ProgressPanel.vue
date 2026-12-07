<script setup lang="ts">
/**
 * ProgressPanel —— 生成进度（提交中 / 生成中 / 失败）。
 *
 * 上游只有「运行中 / 完成」两态，拿不到精确百分比，所以这里用不定量进度条 +
 * 已用时，并明确写出预期耗时，避免用户以为卡死。
 */

import AppIcon from '@/components/ui/AppIcon.vue'

defineProps<{
  /** 已用时（秒） */
  elapsed: number
  /** 失败原因；为空表示仍在进行 */
  error: string | null
  /** 已进入后端生成（false = 正在提交） */
  running: boolean
  /** 正在提交（与 running 分开，避免标题和按钮文案不一致） */
  submitting: boolean
}>()

const emit = defineEmits<{ cancel: []; retry: [] }>()
</script>

<template>
  <section class="progress" :class="{ 'is-error': error }">
    <div class="progress__head">
      <span v-if="!error" class="progress__spinner" aria-hidden="true" />
      <AppIcon v-else name="close" :size="18" class="progress__error-icon" />
      <div class="progress__text">
        <p class="progress__title">
          {{ error ? '生成失败' : submitting ? '正在提交…' : running ? '正在生成…' : '正在排队…' }}
        </p>
        <p class="progress__hint">
          <template v-if="error">{{ error }}</template>
          <template v-else-if="running">
            已用时 {{ elapsed }} 秒 · 本机 6GB 显存单首约 20–90 秒（首次含模型预热）
          </template>
          <template v-else>正在把任务交给推理后端…</template>
        </p>
      </div>
      <button v-if="!error" type="button" class="progress__btn" @click="emit('cancel')">取消</button>
      <button v-else type="button" class="progress__btn progress__btn--primary" @click="emit('retry')">重试</button>
    </div>

    <div v-if="!error" class="bar" role="progressbar" aria-label="生成进度" aria-valuetext="生成中">
      <span class="bar__inner" />
    </div>
  </section>
</template>

<style scoped>
.progress {
  display: flex;
  flex-direction: column;
  gap: var(--gap-2xl);
  padding: 20px;
  border: 1px solid var(--surface-3);
  border-radius: var(--radius-card);
  background: var(--bg);
}

.progress.is-error {
  border-color: var(--danger);
}

.progress__head {
  display: flex;
  align-items: flex-start;
  gap: var(--gap-xl);
}

.progress__spinner {
  width: 18px;
  height: 18px;
  flex: none;
  margin-top: 2px;
  border: 2px solid var(--accent);
  border-right-color: transparent;
  border-radius: var(--radius-pill);
  animation: spin 700ms linear infinite;
}

.progress__error-icon {
  flex: none;
  margin-top: 2px;
  color: var(--danger);
}

.progress__text {
  flex: 1;
  min-width: 0;
}

.progress__title {
  font-size: var(--fs-15);
  font-weight: var(--fw-medium);
  color: var(--text-1);
}

.progress__hint {
  margin-top: 4px;
  font-size: var(--fs-13);
  line-height: 1.6;
  color: var(--text-3);
}

.progress.is-error .progress__hint {
  color: var(--danger);
}

.progress__btn {
  flex: none;
  height: 32px;
  padding: 0 16px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-2);
  font-size: var(--fs-13);
  transition:
    background var(--dur) var(--ease-out),
    color var(--dur) var(--ease-out);
}

.progress__btn:hover {
  background: var(--surface-3);
  color: var(--text-1);
}

.progress__btn--primary {
  background: var(--accent);
  color: var(--on-accent);
}

.progress__btn--primary:hover {
  background: var(--accent-hover);
  color: var(--on-accent);
}

/* 不定量进度条：上游没有真实百分比 */
.bar {
  position: relative;
  height: 4px;
  overflow: hidden;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
}

.bar__inner {
  position: absolute;
  top: 0;
  left: -40%;
  width: 40%;
  height: 100%;
  border-radius: var(--radius-pill);
  background: var(--accent);
  animation: slide 1.4s var(--ease-out) infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

@keyframes slide {
  0% {
    left: -40%;
  }
  100% {
    left: 100%;
  }
}

@media (prefers-reduced-motion: reduce) {
  .bar__inner {
    left: 0;
    width: 100%;
    opacity: 0.5;
  }
}
</style>
