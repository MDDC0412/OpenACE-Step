<script setup lang="ts">
/**
 * QuickActions —— 灵感模式下方的 2×2 快捷入口。
 *
 * P2 只做视觉反馈（选中态），实际能力在 P5 接入。
 */

import AppIcon from '@/components/ui/AppIcon.vue'

interface QuickAction {
  id: string
  label: string
  icon: string
}

defineProps<{ activeId: string | null }>()
const emit = defineEmits<{ select: [id: string] }>()

const ACTIONS: QuickAction[] = [
  { id: 'record', label: '录下你的灵感', icon: 'mic' },
  { id: 'cover', label: '翻唱一首歌', icon: 'repeat' },
  { id: 'mashup', label: '做一首混搭', icon: 'layers' },
  { id: 'visual', label: '为图片/视频配歌', icon: 'image' },
]
</script>

<template>
  <div class="quick">
    <button
      v-for="action in ACTIONS"
      :key="action.id"
      class="quick__card"
      :class="{ 'is-active': action.id === activeId }"
      type="button"
      :aria-pressed="action.id === activeId"
      @click="emit('select', action.id)"
    >
      <AppIcon :name="action.icon" :size="20" class="quick__icon" />
      <span>{{ action.label }}</span>
    </button>
  </div>
</template>

<style scoped>
.quick {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--gap-page);
  flex: none;
}

.quick__card {
  display: flex;
  align-items: center;
  gap: var(--gap-lg);
  height: var(--h-quick-card);
  padding: 0 32px;
  border-radius: var(--radius-tile);
  background: var(--surface-2);
  color: var(--text-1);
  font-size: var(--fs-15);
  text-align: left;
  transition:
    background var(--dur) var(--ease-out),
    color var(--dur) var(--ease-out);
}

.quick__card:hover {
  background: var(--surface-2-hover);
}

.quick__card.is-active {
  background: var(--surface-3);
}

.quick__icon {
  color: var(--text-2);
}

.quick__card:hover .quick__icon,
.quick__card.is-active .quick__icon {
  color: var(--text-1);
}
</style>
