<script setup lang="ts">
/**
 * CustomForm —— 「自定义」创作模式的参数表单。
 *
 * 表单状态留在组件内部（切换页签不丢），父级通过 `formRef.payload` 取提交参数。
 * 底部「生成」按钮由 CreateView 渲染，本组件不校验、不发请求。
 */
import { computed, ref } from 'vue'

import AppIcon from '@/components/ui/AppIcon.vue'
import type { GeneratePayload } from '@/types'

/** 调性：首项「自动」用空字符串作为值（桥接层把空串当未指定，不能把「自动」原样提交） */
const KEY_SCALES = [
  { value: '', label: '自动' },
  { value: 'C major', label: 'C major' },
  { value: 'G major', label: 'G major' },
  { value: 'D major', label: 'D major' },
  { value: 'A major', label: 'A major' },
  { value: 'F major', label: 'F major' },
  { value: 'A minor', label: 'A minor' },
  { value: 'E minor', label: 'E minor' },
  { value: 'D minor', label: 'D minor' },
  { value: 'C minor', label: 'C minor' },
]
const TIME_SIGNATURES = ['4/4', '3/4', '6/8', '2/4']
const BATCH_SIZES = ['1', '2']

const caption = ref('')
const lyrics = ref('[instrumental]')

const duration = ref('30')
const bpm = ref('')
const keyScale = ref('')
const timeSignature = ref('4/4')
const steps = ref('8')
const shift = ref('3.0')
const seed = ref('')
const batch = ref('1')

function randomizeSeed() {
  seed.value = String(Math.floor(Math.random() * 1e9))
}

/** 提交参数（CreateView 通过 ref 取用） */
const payload = computed<GeneratePayload>(() => ({
  caption: caption.value.trim(),
  lyrics: lyrics.value,
  mode: 'custom',
  bpm: bpm.value ? Number(bpm.value) : null,
  key_scale: keyScale.value,
  time_signature: timeSignature.value,
  duration: Number(duration.value) > 0 ? Number(duration.value) : 30,
  inference_steps: Number(steps.value) > 0 ? Number(steps.value) : 8,
  shift: Number(shift.value) > 0 ? Number(shift.value) : 3.0,
  seed: seed.value ? Number(seed.value) : null,
  batch_size: Number(batch.value) > 0 ? Number(batch.value) : 1,
}))

defineExpose({ payload })
</script>

<template>
  <div class="custom-form">
    <section class="card">
      <div class="section-label">歌曲描述</div>
      <textarea
        v-model="caption"
        class="textarea caption"
        maxlength="500"
        placeholder="描述你想要的音乐：风格、乐器、情绪、场景…"
      />
      <div class="count">{{ caption.length }}/500</div>
    </section>

    <section class="card">
      <div class="section-label">歌词</div>
      <textarea
        v-model="lyrics"
        class="textarea lyrics"
        maxlength="2000"
        placeholder="[instrumental] 表示纯音乐；也可以直接粘贴歌词，用 [verse] / [chorus] 分段"
      />
      <div class="count">{{ lyrics.length }}/2000</div>
    </section>

    <section class="card">
      <div class="section-label">音乐参数</div>
      <div class="grid">
        <div class="field">
          <span class="field-label">时长（秒）</span>
          <div class="control">
            <input v-model="duration" type="number" min="10" max="480" step="1" />
            <span class="suffix">10–480</span>
          </div>
        </div>
        <div class="field">
          <span class="field-label">BPM</span>
          <div class="control">
            <input v-model="bpm" type="number" min="30" max="300" placeholder="自动" />
          </div>
        </div>
        <div class="field">
          <span class="field-label">调性</span>
          <div class="control select">
            <select v-model="keyScale">
              <option v-for="k in KEY_SCALES" :key="k.value" :value="k.value">{{ k.label }}</option>
            </select>
            <AppIcon class="chevron" name="chevron-down" :size="14" />
          </div>
        </div>
        <div class="field">
          <span class="field-label">拍号</span>
          <div class="control select">
            <select v-model="timeSignature">
              <option v-for="t in TIME_SIGNATURES" :key="t">{{ t }}</option>
            </select>
            <AppIcon class="chevron" name="chevron-down" :size="14" />
          </div>
        </div>
        <div class="field">
          <span class="field-label">推理步数</span>
          <div class="control">
            <input v-model="steps" type="number" min="1" max="100" />
            <span class="suffix">turbo 建议 8</span>
          </div>
        </div>
        <div class="field">
          <span class="field-label">Shift</span>
          <div class="control">
            <input v-model="shift" type="number" min="1" max="5" step="0.1" />
          </div>
        </div>
        <div class="field">
          <span class="field-label">seed</span>
          <div class="control">
            <input v-model="seed" type="number" placeholder="随机" />
            <button class="random-btn" type="button" @click="randomizeSeed">随机</button>
          </div>
        </div>
        <div class="field">
          <span class="field-label">批量</span>
          <div class="control select">
            <select v-model="batch">
              <option v-for="b in BATCH_SIZES" :key="b">{{ b }}</option>
            </select>
            <AppIcon class="chevron" name="chevron-down" :size="14" />
          </div>
          <p class="hint">本机 6GB 显存实际只能跑 1 首</p>
        </div>
      </div>
    </section>

    <p class="note">参数会原样提交给本地模型；留空的项由后端取默认值。灵感模式由 LLM 自动补全这些参数。</p>
  </div>
</template>

<style scoped>
.custom-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.card { padding: 18px 20px; background: var(--bg); border: 1px solid var(--surface-3); border-radius: var(--radius-card); }
.section-label { margin-bottom: 10px; color: var(--text-3); font-size: var(--fs-13); font-weight: var(--fw-medium); }

.textarea {
  display: block;
  width: 100%;
  padding: 0;
  border: none;
  outline: none;
  background: transparent;
  color: var(--text-1);
  font-size: var(--fs-15);
  line-height: 1.6;
}
.textarea::placeholder { color: var(--text-4); }
.caption { height: 96px; }
.lyrics { height: 120px; }
.count { margin-top: 6px; color: var(--text-4); font-size: var(--fs-11); text-align: right; }

.grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.field { min-width: 0; }
.field-label { display: block; margin-bottom: 6px; color: var(--text-3); font-size: var(--fs-12); }

.control {
  display: flex;
  align-items: center;
  height: 44px;
  padding: 0 14px;
  background: var(--surface-2);
  border: 1px solid transparent;
  border-radius: var(--radius-thumb);
}
.control:focus-within { border-color: var(--accent); }
.control input,
.control select {
  flex: 1;
  min-width: 0;
  height: 100%;
  padding: 0;
  border: none;
  outline: none;
  background: transparent;
  color: var(--text-1);
  font-size: var(--fs-14);
}
.control input::placeholder { color: var(--text-4); }
.control input[type='number'] { appearance: textfield; }

.select { position: relative; }
.select select { padding-right: 30px; appearance: none; cursor: pointer; }
.select option { background: var(--surface-2); color: var(--text-1); }
.chevron {
  position: absolute;
  top: 50%;
  right: 14px;
  color: var(--text-3);
  pointer-events: none;
  transform: translateY(-50%);
}
.suffix { flex: none; margin-left: 8px; color: var(--text-4); font-size: var(--fs-12); white-space: nowrap; }
.random-btn { flex: none; margin-left: 8px; color: var(--text-3); font-size: var(--fs-11); }
.random-btn:hover { color: var(--text-1); }
.hint { margin-top: 6px; color: var(--text-4); font-size: var(--fs-11); line-height: 1.5; }

.note { padding: 12px 14px; border-radius: var(--radius-thumb); background: var(--accent-soft); color: var(--text-2); font-size: var(--fs-12); line-height: 1.6; }
</style>
