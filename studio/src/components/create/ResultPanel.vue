<script setup lang="ts">
/**
 * ResultPanel —— 生成完成后的结果卡。
 *
 * 作品此时已经落库（作品库右侧可查），这里提供：播放 / 下载 / 改参数 / 再来一次，
 * 以及封面操作（TrackMenu：提示词生成 / 上传图片 / 移除封面）。
 */

import { computed, ref, watch } from 'vue'

import AppIcon from '@/components/ui/AppIcon.vue'
import TrackMenu from '@/components/library/TrackMenu.vue'
import { useLibraryStore } from '@/stores/library'
import { usePlayerStore } from '@/stores/player'
import { formatDuration } from '@/utils/format'
import type { Track } from '@/types'

const props = defineProps<{ track: Track }>()
const emit = defineEmits<{ again: []; edit: []; retryLrc: []; updated: [track: Track] }>()

const player = usePlayerStore()
const library = useLibraryStore()

/**
 * 封面本地态：封面操作返回的新 Track 先更新自己再抛给父级。
 * 本组件不直接持有 store 里的 track，所以不能只依赖 props 自动刷新。
 */
const coverUrl = ref<string | null>(props.track.cover_url)
watch(
  () => props.track.cover_url,
  (url) => {
    coverUrl.value = url ?? null
  },
)

const metas = computed(() => {
  const items: string[] = []
  if (props.track.bpm) items.push(`${props.track.bpm} BPM`)
  if (props.track.key_scale) items.push(props.track.key_scale)
  if (props.track.time_signature) items.push(props.track.time_signature)
  if (props.track.duration) items.push(formatDuration(props.track.duration))
  return items
})

const isCurrent = computed(() => player.isCurrent(props.track.id))

/** 有歌词、但这次没算出时间轴 → 可以「换一版直到有歌词时间轴」 */
const canRetryLrc = computed(() => {
  if (props.track.has_lrc) return false
  const lyrics = props.track.lyrics.trim().toLowerCase()
  return Boolean(lyrics) && lyrics !== '[instrumental]'
})

function play(): void {
  player.playTrack(props.track, library.visibleTracks)
}

function download(): void {
  const url = props.track.download_url
  if (!url) return
  window.open(url, '_blank', 'noopener')
}

/** 封面已生成 / 上传 / 移除：刷新结果卡 + 作品库列表，父级也可监听 updated */
function onCoverUpdated(track: Track): void {
  coverUrl.value = track.cover_url
  library.upsert(track)
  emit('updated', track)
}
</script>

<template>
  <section class="result">
    <header class="result__head">
      <span class="result__icon"><AppIcon name="check" :size="16" /></span>
      <h2 class="result__title">生成完成</h2>
      <span class="result__meta">{{ track.model ?? '本地模型' }}</span>
    </header>

    <div class="result__body">
      <div class="result__cover" :class="['cover', `cover--${track.cover}`]">
        <img
          v-if="coverUrl"
          class="result__cover-img"
          :src="coverUrl"
          :alt="`${track.title} 封面`"
          loading="lazy"
        />
        <span class="result__play" role="presentation" @click="play">
          <AppIcon :name="isCurrent && player.isPlaying ? 'pause' : 'play'" :size="20" />
        </span>
      </div>

      <div class="result__info">
        <p class="result__name ellipsis">{{ track.title }}</p>
        <p class="result__caption">{{ track.caption }}</p>
        <ul class="result__metas">
          <li v-for="meta in metas" :key="meta" class="result__chip">{{ meta }}</li>
        </ul>
      </div>
    </div>

    <div class="result__actions">
      <button type="button" class="action action--primary" @click="play">
        <AppIcon :name="isCurrent && player.isPlaying ? 'pause' : 'play'" :size="16" />
        {{ isCurrent && player.isPlaying ? '暂停' : '播放' }}
      </button>
      <button type="button" class="action" @click="download">
        <AppIcon name="download" :size="16" />
        下载
      </button>
      <TrackMenu :track="track" scope="cover" @updated="onCoverUpdated">
        <template #trigger>
          <button type="button" class="action" aria-haspopup="menu">
            <AppIcon name="image" :size="16" />
            封面
          </button>
        </template>
      </TrackMenu>
      <button type="button" class="action" @click="emit('edit')">
        <AppIcon name="sparkles" :size="16" />
        改参数
      </button>
      <button type="button" class="action" @click="emit('again')">
        <AppIcon name="repeat" :size="16" />
        再来一次
      </button>
      <button
        v-if="canRetryLrc"
        type="button"
        class="action action--lrc"
        title="这次没算出歌词时间轴；换一版会换掉当前音频"
        @click="emit('retryLrc')"
      >
        <AppIcon name="music" :size="16" />
        换一版要歌词时间轴
      </button>
    </div>

    <p v-if="canRetryLrc" class="result__hint">
      这一版没有算出可用的歌词时间轴（模型这次没把歌词唱清楚）。换一版会生成新的音频并替换掉当前这一版，
      最多试 3 版；换到有歌词时间轴的那版就会停下。
    </p>
  </section>
</template>

<style scoped>
.result {
  display: flex;
  flex-direction: column;
  gap: var(--gap-xl);
  padding: 18px 20px;
  border: 1px solid var(--surface-3);
  border-radius: var(--radius-card);
  background: var(--bg);
}
.result__head { display: flex; align-items: center; gap: var(--gap-md); }
.result__hint { color: var(--text-4); font-size: var(--fs-11); line-height: 1.6; }
.action--lrc { color: var(--text-1); }
.result__icon {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border-radius: var(--radius-pill);
  background: var(--accent-soft);
  color: var(--accent);
}
.result__title { font-size: var(--fs-15); font-weight: var(--fw-semibold); color: var(--text-1); }
.result__meta { margin-left: auto; font-size: var(--fs-12); color: var(--text-3); }
.result__body { display: flex; align-items: center; gap: var(--gap-xl); min-width: 0; }
.result__cover {
  position: relative;
  width: 88px;
  height: 88px;
  flex: none;
  border-radius: var(--radius-thumb);
  overflow: hidden;
}
/* 真实封面铺满 88×88，圆角由父级 overflow:hidden 裁出 */
.result__cover-img { width: 100%; height: 100%; display: block; object-fit: cover; }
.result__play { position: absolute; inset: 0; display: grid; place-items: center; background: var(--scrim); color: var(--text-1); cursor: pointer; opacity: 0; transition: opacity var(--dur) var(--ease-out); }
.result__cover:hover .result__play,
.result__play:focus-visible { opacity: 1; }
.result__info { min-width: 0; }
.result__name { font-size: var(--fs-16); font-weight: var(--fw-medium); color: var(--text-1); }
.result__caption {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  margin-top: 6px;
  overflow: hidden;
  font-size: var(--fs-13);
  line-height: 1.6;
  color: var(--text-3);
}
.result__metas { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.result__chip {
  padding: 2px 10px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  font-size: var(--fs-12);
  color: var(--text-2);
}
.result__actions { display: flex; flex-wrap: wrap; gap: var(--gap-md); }
.action {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 36px;
  padding: 0 16px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-1);
  font-size: var(--fs-13);
  transition:
    background var(--dur) var(--ease-out),
    color var(--dur) var(--ease-out);
}
.action:hover { background: var(--surface-3); }
.action--primary { background: var(--accent); color: var(--on-accent); }
.action--primary:hover { background: var(--accent-hover); }
</style>
