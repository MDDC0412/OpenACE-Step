<script setup lang="ts">
/**
 * TrackGroupRow —— 作品库里的「分轨结果」一行。
 *
 * 一次分轨会产出多条音轨（共享 group_id），折叠成一条：标题 + 音轨名摘要 + 进度；
 * 展开后每条音轨单独播放 / 下载。默认收起，生成中就显示「N/M 完成」。
 */
import { computed, ref } from 'vue'

import AppIcon from '@/components/ui/AppIcon.vue'
import ExportDialog from '@/components/library/ExportDialog.vue'
import { usePlayerStore } from '@/stores/player'
import { useUiStore } from '@/stores/ui'
import { STEM_LABELS, type StemName, type Track } from '@/types'
import { formatDuration } from '@/utils/format'

const props = defineProps<{ tracks: Track[] }>()

const player = usePlayerStore()
const ui = useUiStore()

const expanded = ref(false)
const exportOpen = ref(false)

const first = computed(() => props.tracks[0])
const succeeded = computed(() => props.tracks.filter((item) => item.status === 'succeeded'))
const failed = computed(() => props.tracks.filter((item) => item.status === 'failed'))
const running = computed(() =>
  props.tracks.some((item) => item.status === 'queued' || item.status === 'running'),
)
const coverClass = computed(() => `cover--${first.value?.cover ?? 1}`)
const stemLabels = computed(() =>
  props.tracks.map((item) => (item.stem_name ? STEM_LABELS[item.stem_name] : item.title)),
)
const summary = computed(() => {
  const total = props.tracks.length
  if (running.value) return `${succeeded.value.length}/${total} 完成`
  if (failed.value.length === total) return '全部失败'
  if (failed.value.length) return `${succeeded.value.length}/${total} 完成 · ${failed.value.length} 失败`
  return `${total} 条音轨`
})
const duration = computed(() => {
  const value = succeeded.value[0]?.duration ?? 0
  return value > 0 ? formatDuration(value) : ''
})

function stemLabel(track: Track): string {
  return track.stem_name ? STEM_LABELS[track.stem_name as StemName] : track.title
}

function toggle(): void {
  expanded.value = !expanded.value
}

/** 播放某一条音轨：队列用本组所有可播放的音轨 */
function play(track: Track): void {
  if (track.status !== 'succeeded') {
    ui.notify(track.status === 'failed' ? '这条音轨生成失败' : '这条音轨还在生成中')
    return
  }
  player.playTrack(track, succeeded.value)
}

function download(track: Track): void {
  if (!track.download_url) {
    ui.notify('这条音轨还没有可下载的音频')
    return
  }
  window.open(track.download_url, '_blank', 'noopener')
}
</script>

<template>
  <article class="stem-group" :class="{ 'is-current': succeeded.some((item) => player.isCurrent(item.id)) }">
    <header class="stem-group__head" role="button" tabindex="0" :aria-expanded="expanded" @click="toggle" @keydown.enter.self="toggle">
      <div class="stem-group__thumb" :class="['cover', coverClass]">
        <img
          v-if="first?.cover_url"
          class="stem-group__thumb-img"
          :src="first.cover_url"
          :alt="`${first.title} 封面`"
          loading="lazy"
        />
        <span v-if="duration" class="stem-group__duration">{{ duration }}</span>
        <span class="stem-group__badge">分轨</span>
      </div>

      <div class="stem-group__info">
        <div class="stem-group__title-row">
          <h2 class="stem-group__title">分轨结果 · {{ stemLabels.join(' / ') }}</h2>
          <span class="stem-group__chip">{{ summary }}</span>
        </div>
        <p class="stem-group__caption">{{ first?.caption || '分轨' }}</p>
      </div>

      <button
        class="stem-group__export"
        type="button"
        aria-label="导出这组分轨"
        title="导出这组分轨"
        @click.stop="exportOpen = true"
      >
        <AppIcon name="download" :size="16" />
      </button>

      <AppIcon
        name="chevron-down"
        :size="18"
        class="stem-group__fold"
        :class="{ 'is-open': expanded }"
      />
    </header>
    <ul v-show="expanded" class="stems">
      <li v-for="track in tracks" :key="track.id" class="stems__row" :class="{ 'is-current': player.isCurrent(track.id) }">
        <button
          class="stems__play"
          type="button"
          :disabled="track.status !== 'succeeded'"
          :aria-label="`播放 ${stemLabel(track)}`"
          @click="play(track)"
        >
          <AppIcon :name="player.isCurrent(track.id) && player.isPlaying ? 'pause' : 'play'" :size="14" />
        </button>
        <span class="stems__name">{{ stemLabel(track) }}</span>
        <span
          class="stems__status"
          :class="{ 'is-ok': track.status === 'succeeded', 'is-bad': track.status === 'failed' }"
        >
          {{ track.status === 'succeeded' ? '已生成' : track.status === 'failed' ? '失败' : '生成中…' }}
        </span>
        <button
          class="stems__action"
          type="button"
          :disabled="!track.download_url"
          aria-label="下载"
          @click="download(track)"
        >
          <AppIcon name="download" :size="16" />
        </button>
      </li>
    </ul>

    <ExportDialog
      :open="exportOpen"
      kind="group"
      :id="first?.group_id ?? ''"
      :title="`分轨 · ${stemLabels.join(' / ')}`"
      :has-lrc="succeeded.some((item) => item.has_lrc)"
      @close="exportOpen = false"
    />
  </article>
</template>

<style scoped>
.stem-group {
  border-bottom: 1px solid var(--border);
  transition: background var(--dur) var(--ease-out);
}

.stem-group.is-current {
  background: var(--surface-hover);
}

.stem-group__head {
  display: flex;
  align-items: center;
  gap: var(--gap-2xl);
  padding: 18px 22px;
  cursor: pointer;
}

.stem-group__thumb {
  position: relative;
  flex: none;
  width: var(--size-thumb);
  height: var(--size-thumb);
  border-radius: var(--radius-thumb);
  overflow: hidden;
}

.stem-group__thumb-img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.stem-group__duration {
  position: absolute;
  right: 8px;
  bottom: 6px;
  padding: 1px 6px;
  border-radius: var(--radius-pill);
  background: var(--scrim);
  color: var(--text-1);
  font-size: var(--fs-11);
}

.stem-group__badge {
  position: absolute;
  top: 6px;
  left: 6px;
  padding: 1px 7px;
  border-radius: var(--radius-pill);
  background: var(--scrim);
  color: var(--text-1);
  font-size: var(--fs-11);
}

.stem-group__info {
  flex: 1;
  min-width: 0;
}

.stem-group__title-row {
  display: flex;
  align-items: center;
  gap: var(--gap-md);
  min-width: 0;
}

.stem-group__title {
  overflow: hidden;
  color: var(--text-1);
  font-size: var(--fs-17);
  font-weight: var(--fw-medium);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.stem-group__chip {
  flex: none;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  background: var(--accent-soft);
  color: var(--text-1);
  font-size: var(--fs-11);
}

.stem-group__caption {
  margin-top: 6px;
  overflow: hidden;
  color: var(--text-3);
  font-size: var(--fs-14);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.stem-group__fold {
  flex: none;
  color: var(--text-3);
  transition: transform var(--dur) var(--ease-out);
}

.stem-group__fold.is-open {
  transform: rotate(180deg);
}

.stem-group__export {
  display: grid;
  place-items: center;
  flex: none;
  width: 30px;
  height: 30px;
  border-radius: var(--radius-pill);
  color: var(--text-3);
}

.stem-group__export:hover {
  background: var(--surface-2);
  color: var(--text-1);
}

.stems {
  display: flex;
  flex-direction: column;
  padding: 0 22px 14px 144px;
}

.stems__row {
  display: flex;
  align-items: center;
  gap: var(--gap-md);
  min-height: 40px;
}

.stems__row.is-current .stems__name {
  color: var(--accent);
}

.stems__play {
  display: grid;
  place-items: center;
  flex: none;
  width: 26px;
  height: 26px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-1);
}

.stems__play:disabled {
  opacity: 0.4;
  cursor: default;
}

.stems__name {
  flex: 1;
  color: var(--text-2);
  font-size: var(--fs-14);
}

.stems__status {
  color: var(--text-3);
  font-size: var(--fs-12);
}

.stems__status.is-ok {
  color: var(--success);
}

.stems__status.is-bad {
  color: var(--danger);
}

.stems__action {
  display: grid;
  place-items: center;
  flex: none;
  width: 28px;
  height: 28px;
  border-radius: var(--radius-pill);
  color: var(--text-3);
}

.stems__action:hover:not(:disabled) {
  color: var(--text-1);
}

.stems__action:disabled {
  opacity: 0.4;
  cursor: default;
}
</style>
