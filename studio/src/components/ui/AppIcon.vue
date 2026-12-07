<script setup lang="ts">
/**
 * AppIcon —— 统一线性图标（内联 SVG，跟随 currentColor）。
 *
 * 全站图标都收在这里，避免每个组件各画一套导致线宽/尺寸不一致。
 * 图标为 24×24 viewBox、1.6 描边；个别实心图标（播放/暂停/更多）走 fill。
 */

import { computed } from 'vue'

interface IconDef {
  /** 描边路径 */
  stroke?: string[]
  /** 实心路径 */
  fill?: string[]
}

const ICONS: Record<string, IconDef> = {
  /* ---- 左侧导航 ---- */
  music: {
    stroke: [
      'M9 18V5l12-2v13',
      'M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
      'M21 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
    ],
  },
  compass: {
    stroke: ['M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20', 'M16.24 7.76l-2.12 6.36-6.36 2.12 2.12-6.36z'],
  },
  monitor: {
    stroke: ['M3 4h18v13H3z', 'M8 21h8', 'M12 17v4'],
  },
  plug: {
    stroke: ['M12 22v-5', 'M9 8V2', 'M15 8V2', 'M18 8v5a6 6 0 0 1-12 0V8z'],
  },
  terminal: {
    stroke: ['M5 17l6-6-6-6', 'M13 19h6'],
  },
  'panel-collapse': {
    stroke: ['M3 4h18v16H3z', 'M9 4v16'],
  },

  /* ---- 通用 ---- */
  plus: { stroke: ['M12 5v14', 'M5 12h14'] },
  close: { stroke: ['M18 6L6 18', 'M6 6l12 12'] },
  check: { stroke: ['M20 6L9 17l-5-5'] },
  'chevron-down': { stroke: ['M6 9l6 6 6-6'] },
  'chevron-right': { stroke: ['M9 6l6 6-6 6'] },
  search: { stroke: ['M11 3a8 8 0 1 0 0 16 8 8 0 0 0 0-16', 'M21 21l-4.35-4.35'] },
  filter: { stroke: ['M22 3H2l8 9.46V19l4 2v-8.54z'] },
  sort: { stroke: ['M3 6h18', 'M6 12h12', 'M10 18h4'] },
  heart: {
    stroke: [
      'M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78L12 21.23l8.84-8.84a5.5 5.5 0 0 0 0-7.78z',
    ],
  },
  'thumbs-up': {
    stroke: [
      'M7 10v11',
      'M15 5.88L14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88z',
    ],
  },
  'thumbs-down': {
    stroke: [
      'M17 14V3',
      'M9 18.12L10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88z',
    ],
  },
  share: { stroke: ['M7 17L17 7', 'M8 7h9v9'] },
  settings: {
    stroke: [
      'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6',
      'M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1',
    ],
  },
  download: { stroke: ['M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4', 'M7 10l5 5 5-5', 'M12 15V3'] },
  upload: { stroke: ['M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4', 'M17 8l-5-5-5 5', 'M12 3v12'] },
  more: { fill: ['M5 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4', 'M12 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4', 'M19 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4'] },
  trash: { stroke: ['M3 6h18', 'M8 6V4h8v2', 'M19 6l-1 14H6L5 6', 'M10 11v6', 'M14 11v6'] },

  /* ---- 创作区 ---- */
  mic: {
    stroke: [
      'M12 2a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V5a3 3 0 0 1 3-3z',
      'M5 10a7 7 0 0 0 14 0',
      'M12 19v3',
    ],
  },
  sparkles: {
    stroke: ['M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z', 'M19 17l.8 2.2L22 20l-2.2.8L19 23l-.8-2.2L16 20l2.2-.8z'],
  },
  repeat: {
    stroke: ['M17 2l4 4-4 4', 'M3 11V9a4 4 0 0 1 4-4h14', 'M7 22l-4-4 4-4', 'M21 13v2a4 4 0 0 1-4 4H3'],
  },
  layers: {
    stroke: ['M12 2L2 7l10 5 10-5z', 'M2 17l10 5 10-5', 'M2 12l10 5 10-5'],
  },
  image: {
    stroke: ['M3 3h18v18H3z', 'M8.5 7a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3', 'M21 15l-5-5L5 21'],
  },

  /* ---- 社交（占位品牌图标） ---- */
  'brand-x': { stroke: ['M4 4l16 16', 'M20 4L4 20'] },
  'brand-discord': {
    stroke: [
      'M8.5 3.5h7c2.2 0 3.5 2 3.5 4.8v5.4c0 2.2-1.4 3.6-3.5 3.6H14l-2 3-2-3H8.5C6.4 17.3 5 15.9 5 13.7V8.3c0-2.8 1.3-4.8 3.5-4.8z',
    ],
    fill: [
      'M9.6 9.2a1.1 1.1 0 1 0 0 2.2 1.1 1.1 0 0 0 0-2.2',
      'M14.4 9.2a1.1 1.1 0 1 0 0 2.2 1.1 1.1 0 0 0 0-2.2',
    ],
  },
  'brand-youtube': {
    stroke: ['M3 8.2A3.2 3.2 0 0 1 6.2 5h11.6A3.2 3.2 0 0 1 21 8.2v7.6A3.2 3.2 0 0 1 17.8 19H6.2A3.2 3.2 0 0 1 3 15.8z'],
    fill: ['M10 9.1l5.2 2.9-5.2 2.9z'],
  },
  'brand-instagram': {
    stroke: [
      'M7 3h10a4 4 0 0 1 4 4v10a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V7a4 4 0 0 1 4-4',
      'M12 8.4a3.6 3.6 0 1 0 0 7.2 3.6 3.6 0 0 0 0-7.2',
    ],
    fill: ['M17.1 6.1a1 1 0 1 0 0 2 1 1 0 0 0 0-2'],
  },

  /* ---- 播放器 ---- */
  play: { fill: ['M7 4l13 8-13 8z'] },
  pause: { fill: ['M6 4h4v16H6z', 'M14 4h4v16h-4z'] },
  'skip-back': { fill: ['M19 4v16l-11-8z', 'M6 4h2v16H6z'] },
  'skip-forward': { fill: ['M5 4l11 8-11 8z', 'M17 4h2v16h-2z'] },
  volume: {
    stroke: ['M11 5L6 9H2v6h4l5 4z', 'M15.5 8.5a5 5 0 0 1 0 7', 'M19 5a10 10 0 0 1 0 14'],
  },
  'volume-mute': { stroke: ['M11 5L6 9H2v6h4l5 4z', 'M23 9l-6 6', 'M17 9l6 6'] },
  queue: { stroke: ['M3 6h11', 'M3 12h11', 'M3 18h7', 'M17 6v11', 'M17 6l4 2-4 2'] },
}

const props = withDefaults(
  defineProps<{
    /** 图标名，见 ICONS */
    name: string
    /** 像素尺寸（正方形） */
    size?: number | string
  }>(),
  { size: 20 },
)

// 必须用 computed：name 会在运行时变化（播放/暂停、音量/静音），
// 直接取一次会在 setup 阶段被固定成首个图标
const def = computed<IconDef>(() => ICONS[props.name] ?? { stroke: [] })

</script>

<template>
  <svg
    class="icon"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.6"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <path v-for="d in def.stroke ?? []" :key="d" :d="d" />
    <path v-for="d in def.fill ?? []" :key="d" :d="d" fill="currentColor" stroke="none" />
  </svg>
</template>

<style scoped>
.icon {
  flex: none;
  display: block;
}
</style>
