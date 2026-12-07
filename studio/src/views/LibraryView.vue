<script setup lang="ts">
/**
 * 作品库视图（右栏）。
 *
 * 组成：头部（标题 + 正在生成提示）→ 搜索行 → 「今天 / 更早」分组列表 / 空状态。
 * 数据由 library store 从桥接层 `GET /api/library` 拉取，本组件只做编排与版式。
 */

import EmptyState from '@/components/library/EmptyState.vue'
import SearchBar from '@/components/library/SearchBar.vue'
import TrackRow from '@/components/library/TrackRow.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useLibraryStore } from '@/stores/library'
import { useSettingsStore } from '@/stores/settings'

const library = useLibraryStore()
const settings = useSettingsStore()
</script>

<template>
  <section class="library" aria-label="作品库">
    <header class="library__head">
      <h1 class="library__title">作品库</h1>
      <span v-if="library.runningCount > 0" class="library__running">
        <span class="library__dot" aria-hidden="true" />
        {{ library.runningCount }} 首生成中
      </span>
      <button
        class="library__settings"
        type="button"
        aria-label="设置（LLM / 图片模型）"
        title="设置"
        @click="settings.openDialog()"
      >
        <AppIcon name="settings" :size="18" />
      </button>
    </header>

    <SearchBar class="library__search" />

    <div class="library__body">
      <!-- 首次加载 -->
      <p v-if="library.loading && !library.loaded" class="library__hint">正在读取作品库…</p>

      <!-- 桥接服务没起来 / 请求失败（已有数据时不整页报错，避免轮询瞬时失败清空列表） -->
      <div v-else-if="library.error && !library.loaded" class="library__error">
        <p class="library__error-title">作品库加载失败</p>
        <p class="library__error-detail">{{ library.error }}</p>
        <button class="library__retry" type="button" @click="library.refresh()">
          <AppIcon name="repeat" :size="14" />
          重试
        </button>
      </div>

      <EmptyState v-else-if="library.isEmpty" :reason="library.emptyReason" />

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

/* 设置入口 */
.library__settings {
  flex: none;
  display: grid;
  place-items: center;
  width: var(--h-pill);
  height: var(--h-pill);
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-2);
  transition:
    background var(--dur) var(--ease-out),
    color var(--dur) var(--ease-out);
}

.library__settings:hover {
  background: var(--surface-2-hover);
  color: var(--text-1);
}

/* 正在生成提示 */
.library__running {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex: none;
  height: 28px;
  padding: 0 12px;
  border-radius: var(--radius-pill);
  background: var(--accent-soft);
  color: var(--text-1);
  font-size: var(--fs-12);
}

.library__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
  animation: library-pulse 1.2s var(--ease-out) infinite;
}

@keyframes library-pulse {
  0%,
  100% {
    opacity: 0.3;
  }
  50% {
    opacity: 1;
  }
}

/* 加载 / 错误 / 重试 */
.library__hint {
  padding-top: 40px;
  text-align: center;
  font-size: var(--fs-14);
  color: var(--text-3);
}

.library__error {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--gap-md);
  padding-top: 48px;
  text-align: center;
}

.library__error-title {
  font-size: var(--fs-15);
  font-weight: var(--fw-medium);
  color: var(--text-1);
}

.library__error-detail {
  max-width: 420px;
  font-size: var(--fs-13);
  line-height: 1.6;
  color: var(--text-3);
}

.library__retry {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 16px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-1);
  font-size: var(--fs-13);
}

.library__retry:hover {
  background: var(--surface-3);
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
