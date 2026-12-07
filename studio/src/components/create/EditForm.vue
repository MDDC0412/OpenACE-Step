<script setup lang="ts">
/**
 * EditForm —— 「翻唱 / 重绘」两种高级编辑模式的参数表单。
 *
 * 两者共用同一套输入（源音频 + 目标风格 + 歌词），差异只有一处：
 *   翻唱：调「还原强度」（越高越接近原曲）
 *   重绘：先在波形上选区，再调「重绘强度」（越高改动越大）
 * 状态留在组件内部（父级 v-show 切页签不丢），提交参数经 defineExpose 暴露。
 */
import { computed, ref, watch } from 'vue'

import SourceAudioPicker from '@/components/create/SourceAudioPicker.vue'
import StyleTagPicker from '@/components/create/StyleTagPicker.vue'
import WaveformSelect from '@/components/create/WaveformSelect.vue'
import type { AudioAsset, GeneratePayload } from '@/types'

const props = defineProps<{ mode: 'cover' | 'repaint' }>()

/** 翻唱默认 0.7：明显是同一首歌，但风格已经换成描述里的样子 */
const DEFAULT_COVER_STRENGTH = 0.7
/** 重绘默认 0.5：介于「尽量保留」和「放开重画」之间 */
const DEFAULT_REPAINT_STRENGTH = 0.5

const source = ref<AudioAsset | null>(null)
const caption = ref('')
const lyrics = ref('[instrumental]')
const coverStrength = ref(DEFAULT_COVER_STRENGTH)
const repaintStrength = ref(DEFAULT_REPAINT_STRENGTH)
const selection = ref<{ start: number; end: number } | null>(null)

// 换了源音频，旧选区必然失效
watch(source, () => {
  selection.value = null
})

const payload = computed<GeneratePayload>(() => ({
  caption: caption.value.trim(),
  lyrics: lyrics.value,
  mode: props.mode,
  task_type: props.mode === 'cover' ? 'cover' : 'repaint',
  src_asset_id: source.value?.id ?? null,
  audio_cover_strength: coverStrength.value,
  repainting_start: selection.value?.start ?? null,
  repainting_end: selection.value?.end ?? null,
  repaint_strength: repaintStrength.value,
}))

/** 提交前能一眼看出的问题（父组件据此提示，而不是发一个注定 400 的请求） */
const problem = computed<string | null>(() => {
  if (!source.value) return props.mode === 'cover' ? '先上传要翻唱的源音频' : '先上传要重绘的源音频'
  if (!caption.value.trim()) return '写一句目标风格描述'
  if (props.mode === 'repaint') {
    if (!selection.value) return '在波形上选一段要重绘的区间'
    if (selection.value.end - selection.value.start < 0.5) return '重绘区间至少 0.5 秒'
  }
  if (props.mode === 'cover' && coverStrength.value <= 0) return '还原强度为 0 等于随机生成，建议 0.3 以上'
  return null
})

defineExpose({ payload, problem })
</script>

<template>
  <div class="edit-form">
    <section class="card">
      <div class="card-head">
        <span class="card-title">{{ mode === 'cover' ? '翻唱源音频' : '重绘源音频' }}</span>
      </div>
      <SourceAudioPicker
        v-model="source"
        :label="mode === 'cover' ? '源音频' : '要重绘的音频'"
        :hint="
          mode === 'cover'
            ? '上传一首歌，用下面的描述决定它变成什么风格；输出长度与源音频一致。'
            : '上传一段音频，然后在波形上选一段只重画这一段，其余部分保留原曲。'
        "
      />
    </section>

    <section v-if="mode === 'repaint'" class="card">
      <div class="card-head">
        <span class="card-title">重绘区间</span>
      </div>
      <WaveformSelect
        v-if="source"
        :url="source.url"
        :duration="source.duration"
        :start="selection?.start ?? null"
        :end="selection?.end ?? null"
        @update:selection="selection = $event"
      />
      <p v-else class="hint">先上传音频，再在这里拖选要重绘的片段。</p>
    </section>

    <section class="card">
      <div class="card-head">
        <span class="card-title">风格</span>
        <span class="count">{{ caption.length }}/600</span>
      </div>
      <textarea
        v-model="caption"
        class="textarea style"
        maxlength="600"
        placeholder="例如：female vocal, warm acoustic guitar, intimate bedroom pop"
      />
      <StyleTagPicker v-model="caption" />
    </section>

    <section class="card">
      <div class="card-head">
        <span class="card-title">歌词</span>
        <span class="count">{{ lyrics.length }}/2000</span>
      </div>
      <textarea v-model="lyrics" class="textarea lyrics" maxlength="2000" placeholder="[instrumental]" />
      <p class="hint">翻唱想沿用原曲歌词的话，把歌词粘进来；纯音乐写 <code>[instrumental]</code>。</p>
    </section>

    <section class="card">
      <div class="card-head">
        <span class="card-title">{{ mode === 'cover' ? '还原强度' : '重绘强度' }}</span>
        <span class="count">{{ (mode === 'cover' ? coverStrength : repaintStrength).toFixed(2) }}</span>
      </div>
      <div v-if="mode === 'cover'" class="slider-row">
        <input v-model.number="coverStrength" class="slider" type="range" min="0" max="1" step="0.01" />
        <span class="slider-tip">越高越接近原曲，越低越自由（0.5–0.8 通常最像「同一首歌的新版本」）</span>
      </div>
      <div v-else class="slider-row">
        <input v-model.number="repaintStrength" class="slider" type="range" min="0" max="1" step="0.01" />
        <span class="slider-tip">越高改动越大（0 = 尽量保留原曲，1 = 几乎重画）</span>
      </div>
    </section>

    <p class="footnote">
      这两项用的是本机已有的 turbo 模型，不需要额外下载；输出时长自动跟随源音频。
    </p>
  </div>
</template>

<style scoped>
.edit-form {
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

.style {
  height: 84px;
}

.lyrics {
  height: 110px;
}

.hint {
  color: var(--text-4);
  font-size: var(--fs-11);
  line-height: 1.5;
}

.hint code {
  color: var(--text-3);
}

.slider-row {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.slider {
  width: 100%;
  height: 4px;
  accent-color: var(--accent);
  cursor: pointer;
}

.slider-tip {
  color: var(--text-4);
  font-size: var(--fs-11);
  line-height: 1.5;
}

.footnote {
  color: var(--text-4);
  font-size: var(--fs-11);
  line-height: 1.6;
}
</style>
