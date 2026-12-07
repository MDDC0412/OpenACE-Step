/**
 * App.vue —— 三栏布局外壳。
 *
 * 版式（对 1911×871 参考图实测，见 AGENT.md §5.1）：
 * 页面外距 12 / 左导航 300 / 中间创作区 550 / 右作品库自适应 / 栏间距 12 /
 * 底部播放条 113（横跨中+右两栏）/ 面板圆角 32。
 * 左栏贯穿到底，中/右两栏在底部为播放条让位；播放条区域不画背景，直接用页面底色。
 */

<script setup lang="ts">
import { onMounted, watch } from 'vue'
import { RouterView } from 'vue-router'

import PlayerBar from '@/components/layout/PlayerBar.vue'
import Sidebar from '@/components/layout/Sidebar.vue'
import AppToast from '@/components/ui/AppToast.vue'
import { useLibraryStore } from '@/stores/library'
import { usePlayerStore } from '@/stores/player'
import LibraryView from '@/views/LibraryView.vue'

const library = useLibraryStore()
const player = usePlayerStore()

// 首屏把最近一首放进播放条（暂停态），避免播放条空载
onMounted(() => player.initialize(library.visibleTracks))

// P3 起作品库是异步拉取的：数据到达后补一次（initialize 幂等，队列非空直接返回）
watch(
  () => library.visibleTracks.length,
  () => player.initialize(library.visibleTracks),
)
</script>

<template>
  <div class="app">
    <Sidebar class="app__sidebar" />

    <main class="app__create">
      <RouterView />
    </main>

    <aside class="app__library" aria-label="作品库">
      <LibraryView />
    </aside>

    <PlayerBar class="app__player" />

    <AppToast />
  </div>
</template>

<style scoped>
.app {
  display: grid;
  grid-template-columns: var(--w-sidebar) var(--w-create) minmax(0, 1fr);
  grid-template-rows: minmax(0, 1fr) var(--h-player);
  column-gap: var(--gap-page);
  height: 100vh;
  padding: var(--pad-page);
  background: var(--bg);
}

.app__sidebar {
  grid-column: 1;
  grid-row: 1 / span 2;
  min-height: 0;
}

.app__create {
  grid-column: 2;
  grid-row: 1;
  min-width: 0;
  min-height: 0;
}

.app__library {
  grid-column: 3;
  grid-row: 1;
  min-width: 0;
  min-height: 0;
}

.app__player {
  grid-column: 2 / span 2;
  grid-row: 2;
  min-width: 0;
}
</style>
