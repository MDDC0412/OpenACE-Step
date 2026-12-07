<script setup lang="ts">
/**
 * PolishPanel —— 灵感模式的「润色结果」预览，可直接编辑后再提交。
 *
 * 字段全部可改：描述 / 歌词 / BPM / 调性 / 拍号 / 时长；
 * 未配置 LLM 时会显示「未润色」并回退成用户原话（由 useCreateFlow 降级处理）。
 */

import AppIcon from '@/components/ui/AppIcon.vue'
import type { PolishResult } from '@/types'

const props = defineProps<{
  modelValue: PolishResult
  /** 润色所用模型；null 表示未润色 */
  modelName: string | null
  /** 重排润色中 */
  repolishing: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: PolishResult]
  repolish: []
}>()

const TIME_SIGNATURES = ['', '4/4', '3/4', '6/8', '2/4']

function patch(fields: Partial<PolishResult>): void {
  emit('update:modelValue', { ...props.modelValue, ...fields })
}

function onText(field: 'caption' | 'lyrics', event: Event): void {
  patch({ [field]: (event.target as HTMLTextAreaElement).value })
}

/**
 * 数字框手输可能超范围（input 的 min/max 只是提示，不阻止输入），
 * 这里统一夹到后端 schema 允许的区间，避免提交后才 422。
 * 空串/非数字返回 null（调用方决定回退值）。
 */
function clampNumber(raw: string, low: number, high: number): number | null {
  const text = raw.trim()
  if (text === '') return null
  const value = Number(text)
  if (!Number.isFinite(value)) return null
  return Math.min(high, Math.max(low, Math.round(value)))
}

function onBpm(event: Event): void {
  const raw = (event.target as HTMLInputElement).value
  patch({ bpm: clampNumber(raw, 30, 300) })
}

function onDuration(event: Event): void {
  const raw = (event.target as HTMLInputElement).value
  patch({ duration: clampNumber(raw, 10, 480) ?? 30 })
}

function onKeyScale(event: Event): void {
  patch({ key_scale: (event.target as HTMLInputElement).value })
}

function onTimeSignature(event: Event): void {
  patch({ time_signature: (event.target as HTMLSelectElement).value })
}
</script>

<template>
  <section class="polish">
    <header class="polish__head">
      <h2 class="polish__title">润色结果</h2>
      <span class="polish__badge">{{ modelName ?? '未润色（直接用你的原话）' }}</span>
      <button type="button" class="polish__repolish" :disabled="repolishing" @click="emit('repolish')">
        <AppIcon name="sparkles" :size="14" />
        重新润色
      </button>
    </header>

    <label class="field">
      <span class="field__label">歌曲描述</span>
      <textarea
        class="field__input field__input--caption"
        maxlength="600"
        :value="modelValue.caption"
        placeholder="风格、乐器、情绪、场景…"
        @input="onText('caption', $event)"
      />
    </label>

    <label class="field">
      <span class="field__label">歌词</span>
      <textarea
        class="field__input field__input--lyrics"
        maxlength="2000"
        :value="modelValue.lyrics"
        placeholder="[instrumental] 表示纯音乐"
        @input="onText('lyrics', $event)"
      />
    </label>

    <div class="params">
      <label class="param">
        <span class="field__label">BPM</span>
        <input class="field__input" type="number" min="30" max="300" placeholder="自动" :value="modelValue.bpm ?? ''" @input="onBpm" />
      </label>
      <label class="param">
        <span class="field__label">调性</span>
        <input class="field__input" type="text" placeholder="如 D minor" :value="modelValue.key_scale" @input="onKeyScale" />
      </label>
      <label class="param">
        <span class="field__label">拍号</span>
        <span class="select">
          <select class="field__input" :value="modelValue.time_signature" @change="onTimeSignature">
            <option v-for="signature in TIME_SIGNATURES" :key="signature" :value="signature">
              {{ signature || '自动' }}
            </option>
          </select>
          <AppIcon class="select__chevron" name="chevron-down" :size="14" />
        </span>
      </label>
      <label class="param">
        <span class="field__label">时长（秒）</span>
        <input class="field__input" type="number" min="10" max="480" :value="modelValue.duration" @input="onDuration" />
      </label>
    </div>
  </section>
</template>

<style scoped>
.polish {
  display: flex;
  flex-direction: column;
  gap: var(--gap-lg);
  padding: 18px 20px;
  border: 1px solid var(--surface-3);
  border-radius: var(--radius-card);
  background: var(--bg);
}

.polish__head {
  display: flex;
  align-items: center;
  gap: var(--gap-lg);
}

.polish__title {
  font-size: var(--fs-15);
  font-weight: var(--fw-semibold);
  color: var(--text-1);
}

.polish__badge {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: var(--fs-12);
  color: var(--text-3);
}

.polish__repolish {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: none;
  height: 28px;
  padding: 0 12px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-2);
  font-size: var(--fs-12);
  transition:
    background var(--dur) var(--ease-out),
    color var(--dur) var(--ease-out);
}

.polish__repolish:hover:not(:disabled) {
  background: var(--surface-3);
  color: var(--text-1);
}

.polish__repolish:disabled {
  opacity: 0.5;
  cursor: default;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.field__label {
  font-size: var(--fs-12);
  color: var(--text-3);
}

.field__input {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid transparent;
  border-radius: var(--radius-thumb);
  background: var(--surface-2);
  color: var(--text-1);
  font-size: var(--fs-14);
  line-height: 1.6;
  transition: border-color var(--dur) var(--ease-out);
}

.field__input:focus {
  border-color: var(--accent);
}

.field__input--caption {
  height: 64px;
}

.field__input--lyrics {
  height: 96px;
}

.params {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--gap-lg);
}

.param {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.select {
  position: relative;
  display: block;
}

.select .field__input {
  appearance: none;
  padding-right: 28px;
}

.select__chevron {
  position: absolute;
  top: 50%;
  right: 10px;
  color: var(--text-3);
  transform: translateY(-50%);
  pointer-events: none;
}
</style>
