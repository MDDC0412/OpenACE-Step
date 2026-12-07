<!--
  Sidebar —— 左侧导航面板（宽 300px，位置由 App.vue 网格决定）。
  品牌头 / 主导航 / 弹性空白 / 次级导航 / 用户胶囊 / 社交图标行；
  P2 阶段除「创作」外均为占位入口，点击统一 ui.notify('暂未开放')。
-->

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppIcon from '@/components/ui/AppIcon.vue'
import { useUiStore } from '@/stores/ui'

const route = useRoute()
const router = useRouter()
const ui = useUiStore()

/** 仅「创作」路由高亮 */
const isCreate = computed(() => route.path.endsWith('/create'))

/** 次级导航（P2 占位，无选中态） */
const secondaryNav = [
  { label: 'ACE Studio', icon: 'monitor', badge: false },
  { label: 'MCP', icon: 'plug', badge: true },
  { label: '开发者', icon: 'terminal', badge: true },
]

/** 底部社交图标（占位） */
const socials = [
  { label: 'X', icon: 'brand-x' },
  { label: 'Discord', icon: 'brand-discord' },
  { label: 'YouTube', icon: 'brand-youtube' },
  { label: 'Instagram', icon: 'brand-instagram' },
]

/** 用户胶囊（账号入口未开放） */
function onAccount(): void {
  ui.notify('账号设置暂未开放')
}
</script>

<template>
  <aside class="sidebar">
    <header class="brand">
      <div class="brand__logo">
        <AppIcon name="music" :size="22" />
        <span class="brand__name">ACE Music</span>
      </div>
      <button type="button" class="brand__collapse" aria-label="折叠侧栏" @click="ui.notify('暂未开放')">
        <AppIcon name="panel-collapse" :size="18" />
      </button>
    </header>

    <nav class="nav nav--main" aria-label="主导航">
      <button type="button" class="nav__item" :class="{ 'is-active': isCreate }" @click="router.push('/create')">
        <AppIcon name="music" :size="20" /><span>创作</span>
      </button>
      <button type="button" class="nav__item" @click="ui.notify('暂未开放')">
        <AppIcon name="compass" :size="20" /><span>探索</span>
      </button>
    </nav>

    <div class="sidebar__spacer" />

    <nav class="nav" aria-label="次级导航">
      <button v-for="item in secondaryNav" :key="item.label" type="button" class="nav__item" @click="ui.notify('暂未开放')">
        <AppIcon :name="item.icon" :size="20" />
        <span>{{ item.label }}</span>
        <span v-if="item.badge" class="badge">NEW</span>
      </button>
    </nav>

    <div class="user" role="button" tabindex="0" @click="onAccount" @keydown.enter="onAccount" @keydown.space.prevent="onAccount">
      <span class="user__avatar" aria-hidden="true" />
      <span class="user__name">谢可(梦断灯残)</span>
      <button type="button" class="user__upgrade" @click.stop="ui.notify('升级功能暂未开放')" @keydown.stop>升级</button>
    </div>

    <div class="social">
      <button v-for="item in socials" :key="item.label" type="button" class="social__btn" :aria-label="item.label" @click="ui.notify('暂未开放')">
        <AppIcon :name="item.icon" :size="20" />
      </button>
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
  justify-content: space-between;
  padding: 0 12px 0 14px;
}
.brand__logo { display: flex; align-items: center; gap: 10px; color: var(--text-1); }
.brand__name { font-size: var(--fs-22); font-weight: var(--fw-bold); letter-spacing: -0.3px; color: var(--text-1); }
.brand__collapse {
  width: 30px; height: 30px;
  display: flex; align-items: center; justify-content: center;
  border-radius: var(--radius-pill);
  color: var(--text-3);
  transition: background var(--dur) var(--ease-out), color var(--dur) var(--ease-out);
}
.brand__collapse:hover { background: var(--surface-2); color: var(--text-1); }

/* 导航项（主导航 / 次级导航共用） */
.nav { display: flex; flex-direction: column; gap: 5px; }
.nav--main { margin-top: 5px; }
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
  transition: background var(--dur) var(--ease-out), color var(--dur) var(--ease-out);
}
.nav__item:hover { background: var(--surface-hover); color: var(--text-1); }
.nav__item.is-active { background: var(--surface-2); color: var(--text-1); }
.sidebar__spacer { flex: 1; }

/* NEW 徽章 */
.badge {
  margin-left: 2px;
  height: 17px;
  padding: 0 8px;
  border-radius: var(--radius-pill);
  background: var(--badge-new);
  color: var(--badge-new-ink);
  font-size: var(--fs-11);
  font-weight: var(--fw-bold);
  letter-spacing: 0.02em;
  display: inline-flex; align-items: center;
}

/* 用户胶囊 */
.user {
  margin-top: 6px;
  height: 65px;
  flex: none;
  display: flex; align-items: center; gap: 10px;
  padding: 0 10px;
  border-radius: var(--radius-pill);
  background: var(--bg);
  cursor: pointer;
}
.user__avatar {
  width: var(--size-avatar); height: var(--size-avatar);
  flex: none;
  border-radius: 50%;
  background: linear-gradient(140deg, var(--avatar-a), var(--avatar-b));
}
.user__name { max-width: 96px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: var(--fs-14); font-weight: var(--fw-medium); color: var(--text-1); }
.user__upgrade {
  margin-left: auto; flex: none;
  height: 33px;
  padding: 0 14px;
  border-radius: var(--radius-pill);
  background: var(--upgrade-bg);
  color: var(--text-1);
  font-size: var(--fs-13);
  font-weight: var(--fw-medium);
  transition: background var(--dur) var(--ease-out);
}
.user__upgrade:hover { background: var(--upgrade-hover); }

/* 底部社交图标行 */
.social {
  margin-top: 30px;
  height: 20px;
  margin-bottom: 30px;
  flex: none;
  display: flex; align-items: center; gap: 34px;
  padding-left: 30px;
}
.social__btn { display: flex; align-items: center; justify-content: center; color: var(--text-3); transition: color var(--dur) var(--ease-out); }
.social__btn:hover { color: var(--text-1); }
</style>
