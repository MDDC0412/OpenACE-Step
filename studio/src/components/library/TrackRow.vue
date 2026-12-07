<script setup lang="ts">
/**
 * 作品行：100×100 缩略图 + 标题/模型标签 + 描述 + 操作图标 + 右侧下载/更多。
 *
 * 缩略图优先展示真实封面（`cover_url`），没有时保留占位渐变；
 * 右侧「更多」展开 TrackMenu（封面 / 风格和歌词 / 详情 / 下载 / 删除）。
 * 整行点击 → 以作品库可见列表为队列播放；行内按钮与弹层一律 @click.stop。
 */

import AppIcon from '@/components/ui/AppIcon.vue'
import TrackMenu from '@/components/library/TrackMenu.vue'
import { useLibraryStore } from '@/stores/library'
import { usePlayerStore } from '@/stores/player'
import { useUiStore } from '@/stores/ui'
import { formatDuration } from '@/utils/format'
import type { Track } from '@/types'

const props = defineProps<{ track: Track }>()

const library = useLibraryStore()
const player = usePlayerStore()
const ui = useUiStore()

function play(): void {
  if (props.track.status !== 'succeeded') {
    ui.notify(
      props.track.status === 'failed' ? '该作品生成失败，可用「再来一次」重试' : '该作品还在生成中',
    )
    return
  }
  // 队列只放「可播放」的作品，避免切下一首时落到生成中/失败的行上
  const playable = library.visibleTracks.filter((item) => item.status === 'succeeded')
  player.playTrack(props.track, playable)
}

/** 元数据/封面变更：立刻用新 Track 替换列表里的这一行 */
function onUpdated(track: Track): void {
  library.upsert(track)
}

/** 作品被删除：从列表移除（播放器那边由 TrackMenu 负责清空） */
function onDeleted(id: string): void {
  library.removeTrack(id)
}

/** 下载音频（走桥接层 /api/audio/{id}?download=1，浏览器直接落盘） */
function download(): void {
  const url = props.track.download_url
  if (!url) {
    ui.notify('该作品还没有可下载的音频')
    return
  }
  window.open(url, '_blank', 'noopener')
}
</script>

<template>
  <article
    class="track"
    :class="{ 'is-current': player.isCurrent(track.id) }"
    role="button"
    tabindex="0"
    :aria-label="`播放 ${track.title}`"
    @click="play"
    @keydown.enter="play"
    @keydown.space.prevent="play"
  >
    <div class="track__thumb" :class="['cover', 'cover--' + track.cover]">
      <img
        v-if="track.cover_url"
        class="track__thumb-img"
        :src="track.cover_url"
        :alt="`${track.title} 封面`"
        loading="lazy"
      />
      <span v-if="track.status === 'succeeded'" class="track__duration">
        {{ formatDuration(track.duration) }}
      </span>
      <span v-else class="track__status" :class="{ 'is-failed': track.status === 'failed' }">
        {{ track.status === 'failed' ? '失败' : '生成中' }}
      </span>
      <span v-if="player.isCurrent(track.id) && track.status === 'succeeded'" class="track__overlay">
        <AppIcon name="play" :size="26" />
      </span>
    </div>

    <div class="track__info">
      <div class="track__title-row">
        <h2 class="track__title">{{ track.title }}</h2>
        <span v-if="track.source === 'upload'" class="track__tag">
          <AppIcon name="upload" :size="11" />
          <span>上传</span>
        </span>
        <span v-else-if="track.model" class="track__model">{{ track.model }}</span>
      </div>

      <p class="track__caption">{{ track.caption }}</p>

      <div v-if="track.status === 'succeeded'" class="track__actions">
        <button class="track__action" :class="{ 'is-liked': track.favorite }" type="button" :aria-label="track.favorite ? '取消喜欢' : '喜欢'" :aria-pressed="track.favorite" @click.stop="library.toggleFavorite(track.id)">
          <AppIcon name="thumbs-up" :size="20" />
        </button>
        <template v-if="track.source !== 'upload'">
          <button class="track__action" type="button" aria-label="不喜欢" @click.stop="ui.notify('反馈已记录（mock）')">
            <AppIcon name="thumbs-down" :size="20" />
          </button>
          <button class="track__action" type="button" aria-label="分享" @click.stop="ui.notify('分享暂未开放')">
            <AppIcon name="share" :size="20" />
          </button>
        </template>
      </div>
    </div>

    <div class="track__side">
      <button
        class="track__side-btn"
        type="button"
        aria-label="下载"
        :disabled="!track.download_url"
        @click.stop="download"
      >
        <AppIcon name="download" :size="20" />
      </button>
      <TrackMenu :track="track" scope="all" @updated="onUpdated" @deleted="onDeleted">
        <template #trigger>
          <button class="track__side-btn" type="button" aria-label="更多操作">
            <AppIcon name="more" :size="20" />
          </button>
        </template>
      </TrackMenu>
    </div>
  </article>
</template>

<style scoped>
.track {
  height: var(--h-track-row);
  display: grid;
  grid-template-columns: var(--size-thumb) minmax(0, 1fr) auto;
  gap: 15px;
  align-items: start;
  padding: 18px 0 18px 11px;
  border-radius: var(--radius-tile);
  cursor: pointer;
  transition: background var(--dur) var(--ease-out);
}
.track:hover,
.track.is-current { background: var(--surface-hover); }
.track:focus-visible { background: var(--surface-hover); outline: 2px solid var(--accent); outline-offset: -2px; }
.track__thumb { position: relative; width: var(--size-thumb); height: var(--size-thumb); border-radius: var(--radius-thumb); overflow: hidden; }
/* 真实封面铺满缩略图，圆角由父级 overflow:hidden 裁出 */
.track__thumb-img { width: 100%; height: 100%; display: block; object-fit: cover; }
.track__duration {
  position: absolute;
  right: 8px;
  bottom: 6px;
  height: 20px;
  padding: 0 8px;
  border-radius: var(--radius-pill);
  background: var(--scrim);
  color: var(--text-1);
  font-size: var(--fs-12);
  font-weight: var(--fw-medium);
  font-variant-numeric: tabular-nums;
  line-height: 20px;
}
.track__overlay { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; background: var(--scrim); color: var(--text-1); }
.track__status {
  position: absolute;
  inset: auto 6px 6px 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  height: 20px;
  border-radius: var(--radius-pill);
  background: var(--scrim);
  color: var(--text-2);
  font-size: var(--fs-11);
}
.track__status.is-failed { color: var(--danger); }
.track__info { min-width: 0; }
.track__title-row { display: flex; align-items: baseline; gap: 10px; min-width: 0; }
.track__title {
  min-width: 0;
  overflow: hidden;
  color: var(--text-1);
  font-size: var(--fs-15);
  font-weight: var(--fw-medium);
  white-space: nowrap;
  text-overflow: ellipsis;
}
.track__model,
.track__tag { flex: none; color: var(--text-3); font-size: var(--fs-12); }
.track__tag { display: inline-flex; align-items: center; gap: 4px; }
.track__caption { margin-top: 12px; overflow: hidden; color: var(--text-dim); font-size: var(--fs-15); white-space: nowrap; text-overflow: ellipsis; }
.track__actions { margin-top: 14px; display: flex; align-items: center; gap: 18px; }
.track__action,
.track__side-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-3);
  transition: color var(--dur) var(--ease-out);
}
.track__action:hover,
.track__side-btn:hover { color: var(--text-1); }
.track__action.is-liked { color: var(--accent); }
.track__side { align-self: end; display: flex; gap: 22px; padding-bottom: 14px; }
/* 窄视口（1280 档）右栏只有 ~380px：先放弃模型标签，保住标题可读性 */
@media (max-width: 1360px) {
  .track__model { display: none; }
}
</style>
