<script setup lang="ts">
/**
 * SegmentedTabs —— 分段控件（灵感 / 自定义）。
 *
 * 容器为纯黑胶囊，选中项换成 --surface-3 底（与参考图实测值一致）。
 */

interface SegmentOption {
  value: string
  label: string
}

const props = defineProps<{
  modelValue: string
  options: SegmentOption[]
}>()

const emit = defineEmits<{ 'update:modelValue': [value: string] }>()

function select(value: string): void {
  if (value !== props.modelValue) emit('update:modelValue', value)
}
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
      @click="select(option.value)"
    >
      {{ option.label }}
    </button>
  </div>
</template>

<style scoped>
.segmented {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: 1fr;
  width: 249px;
  height: var(--h-seg);
  flex: none;
  border-radius: var(--radius-pill);
  background: var(--bg);
  overflow: hidden;
}

.segmented__item {
  height: 100%;
  border-radius: var(--radius-pill);
  color: var(--text-2);
  font-size: var(--fs-15);
  font-weight: var(--fw-regular);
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
</style>
