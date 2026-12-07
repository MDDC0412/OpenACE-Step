<script setup lang="ts">
/**
 * PromptBox —— 灵感模式的大输入卡（纯黑卡片 + 1px 描边 + 24 圆角）。
 *
 * 本机只有「文字描述 → 出歌」这一条路，所以不放上传/录音之类的假入口。
 */

import AppIcon from '@/components/ui/AppIcon.vue'

const props = defineProps<{ modelValue: string; disabled?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()

const hasContent = (): boolean => props.modelValue.trim().length > 0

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
      :disabled="disabled"
      placeholder="描述你想要的音乐，例如：一首公路旅行合唱曲，彻底迷路了"
      spellcheck="false"
      aria-label="音乐描述"
      @input="onInput"
    />

    <button
      v-if="hasContent() && !disabled"
      class="prompt__clear"
      type="button"
      title="清空"
      aria-label="清空输入"
      @click="clear"
    >
      <AppIcon name="close" :size="14" />
    </button>
  </div>
</template>

<style scoped>
.prompt {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: 100%;
  padding: 20px 26px;
  border: 1px solid var(--surface-3);
  border-radius: var(--radius-card);
  background: var(--bg);
  transition: border-color var(--dur) var(--ease-out);
}

.prompt:focus-within {
  border-color: var(--surface-4);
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

.prompt__input:disabled {
  opacity: 0.6;
  cursor: default;
}

.prompt__clear {
  position: absolute;
  top: 14px;
  right: 14px;
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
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
</style>
