<script setup lang="ts">
/**
 * 作品库空状态：纯 CSS 同心圆插画 + 按原因分支的中文文案。
 *
 * reason 由 library store 的 emptyReason 给出：
 * `empty`（没有作品）/ `search`（搜索无结果）/ `liked`（没有喜欢的作品）。
 */

import { computed } from 'vue'

import AppIcon from '@/components/ui/AppIcon.vue'

type EmptyReason = 'empty' | 'search' | 'liked'

const props = defineProps<{ reason: EmptyReason }>()

const COPY: Record<EmptyReason, { title: string; description: string }> = {
  search: { title: '没有找到匹配的作品', description: '换个关键词，或清空搜索条件' },
  liked: { title: '还没有喜欢的作品', description: '点作品下方的点赞图标收藏' },
  empty: { title: '作品库还是空的', description: '在左侧写下第一段灵感，生成第一首歌' },
}

const copy = computed(() => COPY[props.reason])
</script>

<template>
  <div class="empty">
    <div class="empty__art">
      <AppIcon name="music" :size="40" />
    </div>
    <h2 class="empty__title">{{ copy.title }}</h2>
    <p class="empty__desc">{{ copy.description }}</p>
  </div>
</template>

<style scoped>
.empty {
  min-height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding-top: 60px;
  text-align: center;
}

.empty__art {
  position: relative;
  width: 132px;
  height: 132px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--border);
  border-radius: 50%;
  background: radial-gradient(circle at 50% 35%, var(--surface-3), var(--surface));
  color: var(--text-4);
}

.empty__art::before,
.empty__art::after {
  content: '';
  position: absolute;
  border: 1px solid var(--border);
  border-radius: 50%;
}

.empty__art::before {
  inset: -22px;
}

.empty__art::after {
  inset: -44px;
}

.empty__title {
  margin-top: 30px;
  color: var(--text-2);
  font-size: var(--fs-16);
  font-weight: var(--fw-medium);
}

.empty__desc {
  margin-top: 8px;
  color: var(--text-4);
  font-size: var(--fs-14);
}
</style>
