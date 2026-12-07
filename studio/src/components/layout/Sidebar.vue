<script setup lang="ts">
/**
 * Sidebar —— 左侧导航面板（宽 300px，位置由 App.vue 网格决定）。
 *
 * 只保留本机真实存在的能力：品牌 + 「创作」。参考图里的 MCP / 开发者 /
 * ACE Studio / 探索 / 社交 / 升级都属于官方云端平台，本机没有对应后端，
 * 按用户要求不做占位入口。作品库在右侧常驻，无需导航项。
 */

import { useRoute, useRouter } from 'vue-router'

import AppIcon from '@/components/ui/AppIcon.vue'

const route = useRoute()
const router = useRouter()

/** 仅「创作」路由高亮 */
const isCreate = () => route.path.endsWith('/create')
</script>

<template>
  <aside class="sidebar">
    <header class="brand">
      <AppIcon name="music" :size="22" />
      <span class="brand__name">ACE Music</span>
    </header>

    <nav class="nav" aria-label="主导航">
      <button
        type="button"
        class="nav__item"
        :class="{ 'is-active': isCreate() }"
        :aria-current="isCreate() ? 'page' : undefined"
        @click="router.push('/create')"
      >
        <AppIcon name="music" :size="20" />
        <span>创作</span>
      </button>
    </nav>

    <div class="sidebar__spacer" />

    <!-- 本机单用户：没有账号体系，这里只展示当前使用者 -->
    <div class="user">
      <span class="user__avatar" aria-hidden="true" />
      <span class="user__name">谢可(梦断灯残)</span>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  background: var(--surface);
  border-radius: var(--radius-panel);
  padding: var(--pad-panel-nav);
  overflow: hidden;
}

/* 品牌头 */
.brand {
  height: 82px;
  flex: none;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 14px;
  color: var(--text-1);
}

.brand__name {
  font-size: var(--fs-22);
  font-weight: var(--fw-bold);
  letter-spacing: -0.3px;
}

/* 导航 */
.nav {
  display: flex;
  flex-direction: column;
  gap: 5px;
  margin-top: 5px;
}

.nav__item {
  height: var(--h-nav-item);
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 25px;
  border-radius: var(--radius-nav-item);
  font-size: var(--fs-15);
  font-weight: var(--fw-medium);
  color: var(--text-2);
  transition:
    background var(--dur) var(--ease-out),
    color var(--dur) var(--ease-out);
}

.nav__item:hover {
  background: var(--surface-hover);
  color: var(--text-1);
}

.nav__item.is-active {
  background: var(--surface-2);
  color: var(--text-1);
}

.sidebar__spacer {
  flex: 1;
}

/* 使用者（无账号体系，仅展示） */
.user {
  margin-top: 6px;
  height: 65px;
  flex: none;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 10px;
  border-radius: var(--radius-pill);
  background: var(--bg);
}

.user__avatar {
  width: var(--size-avatar);
  height: var(--size-avatar);
  flex: none;
  border-radius: 50%;
  background: linear-gradient(140deg, var(--avatar-a), var(--avatar-b));
}

.user__name {
  max-width: 150px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: var(--fs-14);
  font-weight: var(--fw-medium);
  color: var(--text-1);
}
</style>
