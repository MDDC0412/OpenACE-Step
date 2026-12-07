<script setup lang="ts">
/**
 * ExtractForm —— 分轨（把一首歌拆成若干条音轨）。
 *
 * 上游一次只能提一条音轨，桥接层会把一次选中的多条建成同一个「分轨组」（共享 group_id）。
 * 进度不另开 SSE：作品库本身会在有生成中任务时轮询，这里跟着库里的同组记录刷新状态。
 */
import { computed, ref, watch } from 'vue'

import { submitExtract } from '@/api/extract'
import SourceAudioPicker from '@/components/create/SourceAudioPicker.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useLibraryStore } from '@/stores/library'
import { useUiStore } from '@/stores/ui'
import {
  MAX_STEMS_PER_REQUEST,
  STEM_LABELS,
  STEM_NAMES,
  type AudioAsset,
  type StemName,
  type Track,
} from '@/types'

const emit = defineEmits<{ busy: [value: boolean] }>()

const library = useLibraryStore()
const ui = useUiStore()

const source = ref<AudioAsset | null>(null)
const caption = ref('')
const selected = ref<StemName[]>([])
const submitting = ref(false)
const groupId = ref<string | null>(null)
const groupTracks = ref<Track[]>([])

const problem = computed<string | null>(() => {
  if (!source.value) return '先上传要分轨的音频'
  if (!caption.value.trim()) return '写一句歌曲描述'
  if (selected.value.length === 0) return '至少选择一个音轨'
  return null
})

const doneCount = computed(
  () => groupTracks.value.filter((item) => item.status === 'succeeded').length,
)
const failedCount = computed(
  () => groupTracks.value.filter((item) => item.status === 'failed').length,
)
const allDone = computed(
  () =>
    groupTracks.value.length > 0 &&
    groupTracks.value.every((item) => item.status === 'succeeded' || item.status === 'failed'),
)

/** 切换音轨选择（超过上限就地提示，不静默丢弃） */
function toggleStem(name: StemName): void {
  const index = selected.value.indexOf(name)
  if (index >= 0) {
    selected.value.splice(index, 1)
    return
  }
  if (selected.value.length >= MAX_STEMS_PER_REQUEST) {
    ui.notify(`一次最多选 ${MAX_STEMS_PER_REQUEST} 条音轨，再多等太久了`)
    return
  }
  selected.value.push(name)
}

async function submit(): Promise<void> {
  if (submitting.value || problem.value) return
  submitting.value = true
  emit('busy', true)
  groupId.value = null
  groupTracks.value = []
  try {
    const result = await submitExtract({
      caption: caption.value.trim(),
      src_asset_id: source.value?.id ?? '',
      stem_names: [...selected.value],
    })
    groupId.value = result.group_id
    groupTracks.value = result.tracks
    for (const track of result.tracks) library.upsert(track)
    ui.notify(`已开始提取 ${result.tracks.length} 条音轨，完成后在作品库「分轨结果」里看`)
  } catch (err) {
    ui.notify(err instanceof Error ? err.message : '提交分轨失败')
  } finally {
    submitting.value = false
    emit('busy', false)
  }
}

// 作品库在有生成中任务时会轮询，这里跟着同组记录刷新进度与结果
watch(
  () => library.tracks,
  (list) => {
    if (!groupId.value) return
    groupTracks.value = list.filter((item) => item.group_id === groupId.value)
  },
)

defineExpose({ problem, submit, submitting })
</script>

<template>
  <div class="extract">
    <section class="card">
      <div class="card-head"><span class="card-title">要分轨的音频</span></div>
      <SourceAudioPicker
        v-model="source"
        label="整首歌"
        hint="上传一首完整的歌，选要拆出哪几层；输出每条轨都和原曲一样长（默认跟随源音频）。"
      />
    </section>

    <section class="card">
      <div class="card-head">
        <span class="card-title">要提取的音轨</span>
        <span class="count">已选 {{ selected.length }}/{{ MAX_STEMS_PER_REQUEST }}</span>
      </div>
      <div class="stems">
        <button
          v-for="name in STEM_NAMES"
          :key="name"
          class="stem"
          :class="{ 'is-active': selected.includes(name) }"
          type="button"
          @click="toggleStem(name)"
        >
          {{ STEM_LABELS[name] }}
        </button>
      </div>
      <p class="hint">点一下选中、再点取消。每条轨道是一次独立生成（约 10–20 秒），选得多就等得久。</p>
    </section>

    <section class="card">
      <div class="card-head">
        <span class="card-title">歌曲描述</span>
        <span class="count">{{ caption.length }}/600</span>
      </div>
      <textarea
        v-model="caption"
        class="textarea"
        maxlength="600"
        placeholder="例如：温暖的城市民谣，木吉他 + 贝斯 + 鼓 + 女声"
      />
    </section>

    <section v-if="groupTracks.length" class="card">
      <div class="card-head">
        <span class="card-title">分轨结果</span>
        <span class="count">{{ doneCount }}/{{ groupTracks.length }} 完成</span>
      </div>
      <ul class="result">
        <li v-for="track in groupTracks" :key="track.id" class="result__row">
          <span class="result__name">{{ track.stem_name ? STEM_LABELS[track.stem_name] : track.title }}</span>
          <span
            class="result__status"
            :class="{ 'is-ok': track.status === 'succeeded', 'is-bad': track.status === 'failed' }"
          >
            {{ track.status === 'succeeded' ? '已生成' : track.status === 'failed' ? '失败' : '生成中…' }}
          </span>
          <AppIcon v-if="track.status === 'succeeded'" name="check" :size="14" class="result__icon" />
        </li>
      </ul>
      <p v-if="allDone && failedCount" class="hint">
        有 {{ failedCount }} 条失败，其余已完成；失败的可以在作品库里删掉重提。
      </p>
      <p v-else-if="allDone" class="hint">全部完成，可在右侧作品库的「分轨结果」里逐条试听与下载。</p>
    </section>

    <p class="footnote">分轨用的是 base 模型：第一次用需要切换模型（约 9 秒），之后再分轨就不用了。</p>
  </div>
</template>

<style scoped>
.extract {
  display: flex;
  flex-direction: column;
  gap: var(--gap-lg);
}

.card {
  padding: 18px 20px;
  background: var(--bg);
  border: 1px solid var(--surface-3);
  border-radius: var(--radius-card);
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-md);
  margin-bottom: 10px;
}

.card-title {
  color: var(--text-2);
  font-size: var(--fs-13);
  font-weight: var(--fw-medium);
}

.count {
  color: var(--text-4);
  font-size: var(--fs-11);
}

.textarea {
  display: block;
  width: 100%;
  height: 84px;
  padding: 0;
  outline: none;
  background: transparent;
  color: var(--text-1);
  font-size: var(--fs-15);
  line-height: 1.6;
  resize: none;
}

.textarea::placeholder {
  color: var(--text-4);
}

.stems {
  display: flex;
  flex-wrap: wrap;
  gap: var(--gap-sm);
}

.stem {
  height: 30px;
  padding: 0 12px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-2);
  font-size: var(--fs-12);
  transition: background var(--dur) var(--ease-out), color var(--dur) var(--ease-out);
}

.stem:hover {
  background: var(--surface-2-hover);
  color: var(--text-1);
}

.stem.is-active {
  background: var(--accent-soft);
  color: var(--text-1);
}

.hint {
  margin-top: 8px;
  color: var(--text-4);
  font-size: var(--fs-11);
  line-height: 1.5;
}

.result {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.result__row {
  display: flex;
  align-items: center;
  gap: var(--gap-md);
  min-height: 32px;
}

.result__name {
  flex: 1;
  color: var(--text-1);
  font-size: var(--fs-13);
}

.result__status {
  color: var(--text-3);
  font-size: var(--fs-12);
}

.result__status.is-ok {
  color: var(--success);
}

.result__status.is-bad {
  color: var(--danger);
}

.result__icon {
  color: var(--success);
}

.footnote {
  color: var(--text-4);
  font-size: var(--fs-11);
  line-height: 1.6;
}
</style>
