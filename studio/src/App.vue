/**
 * App.vue —— 两栏布局外壳。
 *
 * 本机是单用户、无账号、无云服务的工具，没有导航需求（创作区与作品库同屏可见），
 * 所以不设左侧导航栏：左列创作区（550）+ 右列作品库（自适应），底部播放条横跨两栏。
 *
 * 版式沿用 P2 实测值：页面外距 12 / 栏间距 12 / 面板圆角 32 / 播放条 113；
 * 品牌标识移入创作区顶部（见 CreateView）。
 */

<script setup lang="ts">
import { onBeforeUnmount, onMounted, watch } from 'vue'
import { RouterView } from 'vue-router'

import PlayerBar from '@/components/layout/PlayerBar.vue'
import FullscreenLyrics from '@/components/layout/FullscreenLyrics.vue'
import SettingsDialog from '@/components/settings/SettingsDialog.vue'
import AppToast from '@/components/ui/AppToast.vue'
import { useLibraryStore } from '@/stores/library'
import { usePlayerStore } from '@/stores/player'
import LibraryView from '@/views/LibraryView.vue'

const library = useLibraryStore()
const player = usePlayerStore()

/** 有任务在跑时轮询作品库（SSE 只覆盖本次页面发起的任务，刷新后要靠轮询兜底） */
const POLL_MS = 4000
/** 轮询上限：10 分钟后停掉，避免僵死行导致整会话每 4 秒拉一次 */
const POLL_MAX_MS = 10 * 60 * 1000
let pollTimer: ReturnType<typeof setInterval> | null = null
let pollStartedAt = 0

function stopPolling(): void {
  if (pollTimer !== null) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

function startPolling(): void {
  if (pollTimer !== null) return
  pollStartedAt = Date.now()
  pollTimer = setInterval(() => {
    if (Date.now() - pollStartedAt > POLL_MAX_MS) {
      stopPolling()
      return
    }
    // 静默刷新：不闪 loading，失败也不清空列表
    void library.refresh({ silent: true })
  }, POLL_MS)
}

onMounted(async () => {
  await library.refresh()
  // 首屏把最近一首放进播放条（暂停态），避免播放条空载
  player.initialize(library.visibleTracks)
})

// P3 数据异步到达后补一次（initialize 幂等，队列非空直接返回）
watch(
  () => library.visibleTracks.length,
  () => player.initialize(library.visibleTracks),
)

// 作品对象被整体替换（生成完成、刷新作品库）时同步播放队列，避免拿到旧对象
watch(
  () => library.tracks,
  (list) => player.syncQueue(list),
)

watch(
  () => library.runningCount,
  (count) => {
    if (count > 0) startPolling()
    else stopPolling()
  },
)

onBeforeUnmount(stopPolling)
</script>

<template>
  <div class="app">
    <main class="app__create">
      <RouterView />
    </main>

    <aside class="app__library" aria-label="作品库">
      <LibraryView />
    </aside>

    <PlayerBar class="app__player" />

    <FullscreenLyrics />
    <SettingsDialog />
    <AppToast />
  </div>
</template>

<style scoped>
.app {
  display: grid;
  grid-template-columns: minmax(0, var(--w-create)) minmax(0, 1fr);
  grid-template-rows: minmax(0, 1fr) var(--h-player);
  column-gap: var(--gap-page);
  height: 100vh;
  padding: var(--pad-page);
  background: var(--bg);
}

.app__create {
  grid-column: 1;
  grid-row: 1;
  min-width: 0;
  min-height: 0;
}

.app__library {
  grid-column: 2;
  grid-row: 1;
  min-width: 0;
  min-height: 0;
}

.app__player {
  grid-column: 1 / span 2;
  grid-row: 2;
  min-width: 0;
}
</style>
