<script setup lang="ts">
/**
 * StemToolForm —— 「加层（lego）」与「续写（complete）」共用的表单。
 *
 * 两者都是「给一段音频补东西」：
 *   lego     上传整首歌 + 选要加的那一层（贝斯/吉他/人声…）+ 描述要加什么
 *   complete 上传没做完的音频，让模型补全后面的部分
 * 状态留在组件内部，提交参数经 defineExpose 暴露（和 CustomForm / EditForm 一致）。
 */
import { computed, ref } from 'vue'

import SourceAudioPicker from '@/components/create/SourceAudioPicker.vue'
import { STEM_LABELS, STEM_NAMES, type AudioAsset, type GeneratePayload, type StemName } from '@/types'

const props = defineProps<{ mode: 'lego' | 'complete' }>()

/** base 是非蒸馏模型，步数太少会糊；与分轨的默认值保持一致 */
const BASE_STEPS = 32

const source = ref<AudioAsset | null>(null)
const caption = ref('')
const track = ref<StemName>('bass')

const payload = computed<GeneratePayload>(() => ({
  caption: caption.value.trim(),
  lyrics: '[instrumental]',
  mode: props.mode,
  task_type: props.mode,
  src_asset_id: source.value?.id ?? null,
  track_name: props.mode === 'lego' ? track.value : null,
  // 加层/续写跑在 base（非蒸馏）模型上，8 步会糊；与分轨保持一致的 32 步
  inference_steps: BASE_STEPS,
}))

const problem = computed<string | null>(() => {
  if (!source.value) return props.mode === 'lego' ? '先上传要加层的歌' : '先上传要续写的音频'
  if (!caption.value.trim()) {
    return props.mode === 'lego' ? '写一句要加什么（例如：温暖的手指拨弦贝斯）' : '写一句这首歌的风格描述'
  }
  return null
})

defineExpose({ payload, problem })
</script>

<template>
  <div class="stem-tool">
    <section class="card">
      <div class="card-head">
        <span class="card-title">{{ mode === 'lego' ? '源音频' : '要续写的音频' }}</span>
      </div>
      <SourceAudioPicker
        v-model="source"
        :label="mode === 'lego' ? '整首歌' : '未完成的音频'"
        :hint="
          mode === 'lego'
            ? '上传一首歌，模型会在它之上补出你选的那一层；输出长度跟随源音频。'
            : '上传一段没做完的音频，模型会顺着它补全后面的部分。'
        "
      />
    </section>

    <section v-if="mode === 'lego'" class="card">
      <div class="card-head"><span class="card-title">要加哪一层</span></div>
      <div class="stems">
        <button
          v-for="name in STEM_NAMES"
          :key="name"
          class="stem"
          :class="{ 'is-active': track === name }"
          type="button"
          @click="track = name"
        >
          {{ STEM_LABELS[name] }}
        </button>
      </div>
      <p class="hint">上游按这个音轨名理解「要生成哪一层」，选错风格会跑偏。</p>
    </section>

    <section class="card">
      <div class="card-head">
        <span class="card-title">{{ mode === 'lego' ? '要加什么' : '风格描述' }}</span>
        <span class="count">{{ caption.length }}/600</span>
      </div>
      <textarea
        v-model="caption"
        class="textarea"
        maxlength="600"
        :placeholder="
          mode === 'lego'
            ? '例如：温暖的手指拨弦贝斯，跟着原曲和弦走'
            : '例如：温暖的城市民谣，木吉他 + 贝斯 + 鼓'
        "
      />
    </section>

    <p class="footnote">
      {{ mode === 'lego' ? '加层' : '续写' }}用的是 base 模型：第一次用需要切换模型（约 9 秒），之后再就不用了。
    </p>
  </div>
</template>

<style scoped>
.stem-tool {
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

.footnote {
  color: var(--text-4);
  font-size: var(--fs-11);
  line-height: 1.6;
}
</style>
