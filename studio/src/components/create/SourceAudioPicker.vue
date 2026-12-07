<script setup lang="ts">
/**
 * SourceAudioPicker —— 上传并试听一段「素材音频」。
 *
 * 素材走 `/api/assets`（不进作品库）：翻唱/重绘的源音频、以及可选的参考音频都用它。
 * 选中后通过 v-model 暴露 `AudioAsset | null`，父组件只需要拿 id 提交。
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import { deleteAsset, uploadAsset } from '@/api/assets'
import { MAX_UPLOAD_BYTES } from '@/api/audioFile'
import AppIcon from '@/components/ui/AppIcon.vue'
import { registerPreviewStopper, stopOtherPreviews } from '@/composables/usePreviewBus'
import { usePlayerStore } from '@/stores/player'
import type { AudioAsset } from '@/types'
import { formatDuration } from '@/utils/format'

const props = defineProps<{
  modelValue: AudioAsset | null
  label?: string
  hint?: string
  disabled?: boolean
}>()

const emit = defineEmits<{ 'update:modelValue': [value: AudioAsset | null] }>()

const fileInput = ref<HTMLInputElement | null>(null)
const uploading = ref(false)
const playing = ref(false)
const error = ref('')
const player = usePlayerStore()
let audio: HTMLAudioElement | null = null
let unregisterStopper: (() => void) | null = null

const label = computed(() => props.label ?? '源音频')
const durationText = computed(() => {
  const seconds = props.modelValue?.duration
  return seconds ? formatDuration(seconds) : ''
})
const maxSizeText = computed(() => `${MAX_UPLOAD_BYTES / (1024 * 1024)}MB`)

function stopPlayback(): void {
  audio?.pause()
  audio = null
  playing.value = false
}

function pick(): void {
  if (props.disabled || uploading.value) return
  fileInput.value?.click()
}

async function onFileChange(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  // 清空 value，才能连续两次选同一个文件
  input.value = ''
  if (!file) return
  stopPlayback()
  uploading.value = true
  error.value = ''
  try {
    const asset = await uploadAsset(file)
    emit('update:modelValue', asset)
    // 旧素材不在这里删：换素材的瞬间旧的可能仍被上一次提交/重试引用，
    // 立即删除会变成「素材已失效」。交给桥接层 7 天过期清理，或用户点「删除」。
  } catch (err) {
    error.value = err instanceof Error ? err.message : '上传失败'
  } finally {
    uploading.value = false
  }
}

function togglePlay(): void {
  const asset = props.modelValue
  if (!asset) return
  if (playing.value) {
    stopPlayback()
    return
  }
  // 三处发声源互斥：先停波形试听，再停底部播放器
  stopOtherPreviews(stopPlayback)
  player.pause()
  audio = new Audio(asset.url)
  audio.onended = stopPlayback
  audio.onerror = () => {
    error.value = '试听失败：素材可能已过期，请重新上传'
    stopPlayback()
  }
  void audio
    .play()
    .then(() => {
      playing.value = true
    })
    .catch(() => stopPlayback())
}

function remove(): void {
  const asset = props.modelValue
  if (!asset) return
  stopPlayback()
  emit('update:modelValue', null)
  void deleteAsset(asset.id)
}

onMounted(() => {
  unregisterStopper = registerPreviewStopper(stopPlayback)
})

onBeforeUnmount(() => {
  unregisterStopper?.()
  stopPlayback()
})
</script>

<template>
  <div class="picker" :class="{ 'is-disabled': disabled }">
    <input
      ref="fileInput"
      class="picker__input"
      type="file"
      accept="audio/*,.mp3,.flac,.wav,.m4a,.aac,.ogg,.opus"
      @change="onFileChange"
    />

    <button
      v-if="!modelValue"
      class="picker__drop"
      type="button"
      :disabled="disabled || uploading"
      @click="pick"
    >
      <AppIcon name="upload" :size="18" />
      <span>{{ uploading ? '上传中…' : `选择${label}` }}</span>
      <small>mp3 / flac / wav / m4a / aac / ogg / opus，≤{{ maxSizeText }}</small>
    </button>

    <div v-else class="picker__row" :data-asset="modelValue.id">
      <button class="picker__play" type="button" :aria-label="playing ? '停止试听' : '试听'" @click="togglePlay">
        <AppIcon :name="playing ? 'pause' : 'play'" :size="16" />
      </button>
      <div class="picker__info">
        <span class="picker__name" :title="modelValue.filename">{{ modelValue.filename }}</span>
        <span class="picker__meta">
          {{ modelValue.format.toUpperCase() }}
          <template v-if="durationText"> · {{ durationText }}</template>
        </span>
      </div>
      <button class="picker__action" type="button" @click="pick">更换</button>
      <button class="picker__action" type="button" @click="remove">删除</button>
    </div>

    <p v-if="hint" class="picker__hint">{{ hint }}</p>
    <p v-if="error" class="picker__error">{{ error }}</p>
  </div>
</template>

<style scoped>
.picker {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.picker__input {
  display: none;
}

.picker__drop {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  width: 100%;
  min-height: 92px;
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-thumb);
  background: var(--surface-2);
  color: var(--text-2);
  font-size: var(--fs-13);
  transition: border-color var(--dur) var(--ease-out), color var(--dur) var(--ease-out);
}

.picker__drop:hover:not(:disabled) {
  border-color: var(--accent);
  color: var(--text-1);
}

.picker__drop small {
  color: var(--text-4);
  font-size: var(--fs-11);
}

.picker__row {
  display: flex;
  align-items: center;
  gap: var(--gap-md);
  min-height: 52px;
  padding: 0 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-thumb);
  background: var(--surface-2);
}

.picker__play {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  flex: none;
  border-radius: var(--radius-pill);
  background: var(--accent);
  color: var(--on-accent);
}

.picker__info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  flex: 1;
}

.picker__name {
  overflow: hidden;
  color: var(--text-1);
  font-size: var(--fs-13);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.picker__meta {
  color: var(--text-4);
  font-size: var(--fs-11);
}

.picker__action {
  flex: none;
  color: var(--text-3);
  font-size: var(--fs-12);
}

.picker__action:hover {
  color: var(--text-1);
}

.picker__hint {
  color: var(--text-4);
  font-size: var(--fs-11);
  line-height: 1.5;
}

.picker__error {
  color: var(--danger);
  font-size: var(--fs-11);
}

.is-disabled {
  opacity: 0.5;
  pointer-events: none;
}
</style>
