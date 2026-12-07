<script setup lang="ts">
/**
 * PromptBox —— 灵感模式的大输入卡。
 *
 * 纯黑卡片 + 1px 描边 + 24 圆角；左下「+ / 录音」按钮，底部居中的拖拽手柄是装饰占位。
 */

import { computed } from 'vue'

import AppIcon from '@/components/ui/AppIcon.vue'
import { useUiStore } from '@/stores/ui'

const props = defineProps<{ modelValue: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()

const ui = useUiStore()
const hasContent = computed(() => props.modelValue.trim().length > 0)

function onInput(event: Event): void {
  emit('update:modelValue', (event.target as HTMLTextAreaElement).value)
}

function clear(): void {
  emit('update:modelValue', '')
}
</script>

<template>
  <div class="prompt">
    <textarea
      class="prompt__input"
      :value="modelValue"
      placeholder="描述你想要的音乐，例如：一首公路旅行合唱曲，彻底迷路了"
      spellcheck="false"
      aria-label="音乐描述"
      @input="onInput"
    />

    <div class="prompt__actions">
      <button
        class="prompt__action"
        type="button"
        title="上传音频或图片"
        aria-label="上传音频或图片"
        @click="ui.notify('上传功能暂未开放')"
      >
        <AppIcon name="plus" :size="18" />
      </button>
      <button
        class="prompt__action"
        type="button"
        title="录音"
        aria-label="录音"
        @click="ui.notify('录音功能暂未开放')"
      >
        <AppIcon name="mic" :size="18" />
      </button>
      <button
        v-if="hasContent"
        class="prompt__clear"
        type="button"
        title="清空"
        aria-label="清空输入"
        @click="clear"
      >
        <AppIcon name="close" :size="14" />
      </button>
    </div>

    <span class="prompt__handle" aria-hidden="true" />
  </div>
</template>

<style scoped>
.prompt {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: var(--gap-lg);
  min-height: 0;
  height: 100%;
  padding: 20px 26px 13px;
  border: 1px solid var(--surface-3);
  border-radius: var(--radius-card);
  background: var(--bg);
}

.prompt__input {
  flex: 1;
  min-height: 0;
  width: 100%;
  background: transparent;
  color: var(--text-1);
  font-size: var(--fs-15);
  line-height: 1.75;
}

.prompt__actions {
  display: flex;
  align-items: center;
  gap: var(--gap-lg);
  flex: none;
}

.prompt__action {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-2);
  transition:
    background var(--dur) var(--ease-out),
    color var(--dur) var(--ease-out);
}

.prompt__action:hover {
  background: var(--surface-3);
  color: var(--text-1);
}

.prompt__clear {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  margin-left: auto;
  border-radius: var(--radius-pill);
  color: var(--text-3);
  transition:
    background var(--dur) var(--ease-out),
    color var(--dur) var(--ease-out);
}

.prompt__clear:hover {
  background: var(--surface-2);
  color: var(--text-1);
}

.prompt__handle {
  position: absolute;
  bottom: 16px;
  left: 50%;
  width: 60px;
  height: 4px;
  border-radius: var(--radius-pill);
  background: var(--surface-3);
  transform: translateX(-50%);
  pointer-events: none;
}
</style>
