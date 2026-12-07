<script setup lang="ts">
/**
 * 作品库视图（右栏）。
 *
 * 组成：头部（标题 + 上传音频）→ 搜索行 → 「今天 / 更早」分组列表 / 空状态。
 * 搜索、筛选、分组、空状态判定全部由 library store 产出，本组件只做编排与版式。
 */

import EmptyState from '@/components/library/EmptyState.vue'
import SearchBar from '@/components/library/SearchBar.vue'
import TrackRow from '@/components/library/TrackRow.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useLibraryStore } from '@/stores/library'
import { useUiStore } from '@/stores/ui'

const library = useLibraryStore()
const ui = useUiStore()
</script>

<template>
  <section class="library" aria-label="作品库">
    <header class="library__head">
      <h1 class="library__title">作品库</h1>
      <button class="library__upload" type="button" @click="ui.notify('上传功能暂未开放')">
        <AppIcon name="upload" :size="16" />
        <span>上传音频</span>
      </button>
    </header>

    <SearchBar class="library__search" />

    <div class="library__body">
      <EmptyState v-if="library.isEmpty" :reason="library.emptyReason" />

      <template v-else>
        <section v-for="group in library.groups" :key="group.key" class="group">
          <div class="group__head">
            <span class="group__chip">{{ group.label }}</span>
          </div>
          <div class="group__tracks">
            <TrackRow v-for="track in group.tracks" :key="track.id" :track="track" />
          </div>
        </section>
      </template>
    </div>
  </section>
</template>

<style scoped>
.library {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  padding: 37px var(--pad-panel-lib) 0;
  background: var(--surface);
  border-radius: var(--radius-panel);
  overflow: hidden;
}

.library__head {
  flex: none;
  height: var(--h-pill);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-lg);
}

.library__title {
  color: var(--text-1);
  font-size: var(--fs-20);
  font-weight: var(--fw-semibold);
  white-space: nowrap;
}

.library__upload {
  flex: none;
  height: var(--h-pill);
  display: inline-flex;
  align-items: center;
  gap: var(--gap-md);
  padding: 0 18px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-1);
  font-size: var(--fs-14);
  transition: background var(--dur) var(--ease-out);
}

.library__upload:hover {
  background: var(--surface-2-hover);
}

.library__search {
  flex: none;
  margin-top: 27px;
}

.library__body {
  flex: 1;
  min-height: 0;
  margin-top: 38px;
  padding-bottom: 20px;
  overflow-y: auto;
}

.group + .group {
  margin-top: 24px;
}

.group__head {
  display: flex;
  /* 参考图实测「今天」chip 底 231 → 首个缩略图顶 257 为 26px，
     作品行自身有 18px padding-top，故此处只留 8px */
  margin-bottom: 8px;
}

.group__chip {
  display: inline-flex;
  align-items: center;
  height: 39px;
  padding: 0 14px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-2);
  font-size: var(--fs-14);
}

.group__tracks {
  display: flex;
  flex-direction: column;
}
</style>
