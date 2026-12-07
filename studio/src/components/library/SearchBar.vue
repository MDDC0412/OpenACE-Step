<script setup lang="ts">
/**
 * 作品库搜索行：左侧搜索框 + 右侧「筛选 / 排序 / 已喜欢 / 上传」四个胶囊按钮。
 *
 * 搜索关键字与「已喜欢」筛选直接读写 library store；其余入口为 P2 占位。
 * 窄屏下通过媒体查询收缩按钮（只留图标 / 隐藏上传），保证 1280 不溢出。
 */

import { ref } from 'vue'

import AppIcon from '@/components/ui/AppIcon.vue'
import { useLibraryStore } from '@/stores/library'
import { useUiStore } from '@/stores/ui'

const library = useLibraryStore()
const ui = useUiStore()

/** 中文/日文输入法组词中：此时 @input 拿到的是未上屏的拼音，不能立刻过滤 */
const composing = ref(false)

/** 输入即过滤；组词期间跳过，compositionend 后再补一次 */
function onInput(event: Event): void {
  if (composing.value) return
  library.setQuery((event.target as HTMLInputElement).value)
}

function onCompositionEnd(event: Event): void {
  composing.value = false
  library.setQuery((event.target as HTMLInputElement).value)
}
</script>

<template>
  <div class="search-row">
    <div class="search">
      <AppIcon name="search" :size="18" class="search__icon" />
      <input
        class="search__input"
        type="search"
        placeholder="搜索"
        aria-label="搜索作品"
        :value="library.query"
        @input="onInput"
        @compositionstart="composing = true"
        @compositionend="onCompositionEnd"
      />
      <button v-if="library.query" class="search__clear" type="button" aria-label="清空搜索" @click="library.setQuery('')">
        <AppIcon name="close" :size="16" />
      </button>
    </div>

    <button class="action action--icon" type="button" aria-label="筛选" @click="ui.notify('筛选暂未开放')">
      <AppIcon name="filter" :size="18" />
    </button>
    <button class="action action--icon" type="button" aria-label="排序" @click="ui.notify('排序暂未开放')">
      <AppIcon name="sort" :size="18" />
    </button>
    <button
      class="action action--liked"
      :class="{ 'is-active': library.filter === 'liked' }"
      type="button"
      aria-label="已喜欢"
      :aria-pressed="library.filter === 'liked'"
      @click="library.toggleFilter('liked')"
    >
      <AppIcon name="heart" :size="16" />
      <span class="action__label">已喜欢</span>
    </button>
    <button class="action action--upload" type="button" aria-label="上传" @click="ui.notify('上传功能暂未开放')">
      <AppIcon name="upload" :size="16" />
      <span class="action__label">上传</span>
    </button>
  </div>
</template>

<style scoped>
.search-row {
  display: flex;
  align-items: center;
  gap: var(--gap-xl);
  height: var(--h-search);
  min-width: 0;
}

.search {
  flex: 1;
  min-width: 0;
  height: var(--h-search);
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 18px 0 20px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
}

.search__icon {
  flex: none;
  color: var(--text-3);
}

.search__input {
  flex: 1;
  min-width: 0;
  color: var(--text-1);
  font-size: var(--fs-14);
  appearance: none;
}

.search__input::-webkit-search-cancel-button,
.search__input::-webkit-search-decoration {
  appearance: none;
  display: none;
}

.search__clear {
  flex: none;
  display: flex;
  color: var(--text-3);
  transition: color var(--dur) var(--ease-out);
}

.search__clear:hover {
  color: var(--text-1);
}

.action {
  flex: none;
  height: var(--h-search);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--gap-sm);
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-2);
  font-size: var(--fs-14);
  white-space: nowrap;
  transition:
    background var(--dur) var(--ease-out),
    color var(--dur) var(--ease-out);
}

.action:hover {
  background: var(--surface-2-hover);
  color: var(--text-1);
}

.action--icon {
  width: var(--h-search);
}

.action--liked {
  width: 75px;
}

.action--liked.is-active,
.action--liked.is-active:hover {
  background: var(--accent-soft);
  color: var(--text-1);
}

.action--upload {
  width: 61px;
}

/* 窄屏：已喜欢 / 上传只留图标 */
@media (max-width: 1560px) {
  .action--liked,
  .action--upload {
    width: var(--h-search);
    padding: 0;
  }

  .action__label {
    display: none;
  }
}

@media (max-width: 1400px) {
  .search-row {
    gap: var(--gap-md);
  }
}

@media (max-width: 1320px) {
  .action--upload {
    display: none;
  }
}
</style>
