<script setup lang="ts">
/**
 * CustomForm —— 「自定义」创作模式的参数表单。
 * 结构对齐官方 ACE Music 的 Custom：风格 / 歌词 / 高级设置。
 * 只保留本机 ACE-Step 1.5（turbo 2B、小显存）真正生效的字段：负向风格与 Thinking 依赖内置
 * 5Hz LM，shift 只对 base 模型生效，都不放控件。状态留在组件内部（父级 v-show 切页签不丢），
 * 提交参数经 `defineExpose({ payload })` 暴露给 CreateView。
 */
import { computed, nextTick, onMounted, ref } from 'vue'

import StyleTagPicker from '@/components/create/StyleTagPicker.vue'
import SourceAudioPicker from '@/components/create/SourceAudioPicker.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useSystemStore } from '@/stores/system'
import type { AudioAsset, GeneratePayload } from '@/types'

/** 首项空字符串 = 自动（桥接层把空串当「未指定」，不能把「自动」原样提交） */
const KEY_SCALES = ['', 'C major', 'G major', 'D major', 'A major', 'F major', 'A minor', 'E minor', 'D minor', 'C minor']
const TIME_SIGNATURES = ['', '4/4', '3/4', '6/8', '2/4']
const LYRIC_TAGS = ['[Verse]', '[Chorus]', '[Bridge]', '[instrumental]']
/** 歌词语言（上游 vocal_language），空字符串 = 自动 */
const VOCAL_LANGUAGES: [string, string][] = [['', '自动'], ['zh', '中文'], ['en', '英文'], ['ja', '日文'], ['ko', '韩文'], ['es', '西班牙语']]

const caption = ref('')
const lyrics = ref('[instrumental]')
/** 参考音频：可选的风格参考，走同一套素材上传（不进作品库） */
const referenceAudio = ref<AudioAsset | null>(null)
const lyricsEl = ref<HTMLTextAreaElement | null>(null)
const advancedOpen = ref(false)
const vocalLanguage = ref('')
/** 时长默认「自动」：按歌词行数估算；取消勾选后可手填 */
const durationAuto = ref(true)
const duration = ref('30')
const bpm = ref('')
const keyScale = ref('')
const timeSignature = ref('')
const steps = ref('8')
const seed = ref('')
const batch = ref('1')

const system = useSystemStore()
onMounted(() => void system.ensure())

/**
 * 「自动时长」估算：按歌词行数推一个合理长度。
 * - 每句唱词约 3.5 秒，前后奏约 10 秒；
 * - 出现 [instrumental] 段落额外多留 10 秒；
 * - 纯器乐（只有 [instrumental]）给 30 秒；
 * - 夹在 15–300 秒、取整到 5 秒，避免出现 63 秒这种怪数。
 * 这是**估算**而非模型决定：界面会写明「按歌词估算」，用户随时可改手动。
 */
const durationEstimate = computed(() => {
  const text = lyrics.value.trim()
  if (!text || text.toLowerCase() === '[instrumental]') return 30
  const lines = text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
  const sung = lines.filter((line) => !/^\[[^\]]*\]$/.test(line)).length
  const instrumental = lines.filter((line) => /^\[instrumental\]$/i.test(line)).length
  const seconds = 10 + sung * 3.5 + instrumental * 10
  return Math.max(15, Math.min(300, Math.round(seconds / 5) * 5))
})

/** 手动模式下的数字输入（type=number 的 value 是字符串，这里照原样存） */
function onDurationInput(event: Event): void {
  duration.value = (event.target as HTMLInputElement).value
}

function randomizeSeed(): void {
  seed.value = String(Math.floor(Math.random() * 1e9))
}

/**
 * 数字输入允许暂时为空：空/非法 → null；有 min/max 时顺带夹到后端 schema 允许的区间。
 * 注意：`<input type="number">` 上的 v-model 会把值自动转成 number（Vue 的隐式转换），
 * 所以这里必须同时接受 string 与 number，不能直接 .trim()（否则改数字就抛异常、提交静默失败）。
 */
function parseNumber(raw: string | number, min?: number, max?: number): number | null {
  const text = typeof raw === 'number' ? String(raw) : raw.trim()
  if (text === '') return null
  const value = Number(text)
  if (!Number.isFinite(value)) return null
  const rounded = Math.round(value)
  return Math.min(max ?? Infinity, Math.max(min ?? -Infinity, rounded))
}

/** 在光标处分行插入段落标签；还没定位过光标（0/0）时追加到末尾 */
function insertLyricTag(tag: string): void {
  const el = lyricsEl.value
  const text = lyrics.value
  const atStart = el?.selectionStart === 0 && el.selectionEnd === 0 && text !== ''
  const start = el && !atStart ? (el.selectionStart ?? text.length) : text.length
  const end = el && !atStart ? (el.selectionEnd ?? start) : text.length
  const before = text.slice(0, start)
  const after = text.slice(end)
  const lead = before && !before.endsWith('\n') ? '\n' : ''
  const trail = after && !after.startsWith('\n') ? '\n' : ''
  const inserted = `${before}${lead}${tag}${trail}${after}`
  // 超出 2000 字就不插入，明确提示，避免静默把用户后半段歌词截掉
  if (inserted.length > 2000) return
  lyrics.value = inserted
  const caret = before.length + lead.length + tag.length
  void nextTick(() => {
    el?.focus()
    el?.setSelectionRange(caret, caret)
  })
}

/** 提交参数（CreateView 通过 ref 取用）；不输出 shift：只对 base 模型生效，本机是 turbo */
const payload = computed<GeneratePayload>(() => ({
  caption: caption.value.trim(),
  lyrics: lyrics.value,
  mode: 'custom',
  vocal_language: vocalLanguage.value,
  duration: durationAuto.value
    ? durationEstimate.value
    : (parseNumber(duration.value, 10, 480) ?? durationEstimate.value),
  bpm: parseNumber(bpm.value, 30, 300),
  key_scale: keyScale.value,
  time_signature: timeSignature.value,
  inference_steps: parseNumber(steps.value, 1, 100) ?? 8,
  seed: parseNumber(seed.value),
  batch_size: parseNumber(batch.value, 1, 2) ?? 1,
  task_type: 'text2music',
  reference_asset_id: referenceAudio.value?.id ?? null,
}))

defineExpose({ payload })
</script>

<template>
  <div class="custom-form">
    <section class="card">
      <div class="card-head">
        <span class="card-title">风格</span>
        <span class="card-meta"><span class="card-hint">英文描述效果更稳</span><span class="count">{{ caption.length }}/600</span></span>
      </div>
      <textarea v-model="caption" class="textarea style" maxlength="600" placeholder="例如：warm lo-fi piano, soft vinyl crackle, rainy night, intimate" />
      <StyleTagPicker v-model="caption" />
    </section>

    <section class="card">
      <div class="card-head"><span class="card-title">歌词</span><span class="count">{{ lyrics.length }}/2000</span></div>
      <textarea ref="lyricsEl" v-model="lyrics" class="textarea lyrics" maxlength="2000" placeholder="[instrumental]" />
      <div class="tag-row">
        <button v-for="tag in LYRIC_TAGS" :key="tag" class="quick" type="button" @click="insertLyricTag(tag)">{{ tag }}</button>
      </div>
      <p class="hint">纯器乐写 <code>[instrumental]</code>；可以在标签里写表演提示，例如 <code>[Chorus - 嘶哑嗓音，吉他进入]</code></p>
    </section>

    <section class="card">
      <div class="card-head">
        <span class="card-title">参考音频</span>
        <span class="count">可选</span>
      </div>
      <SourceAudioPicker
        v-model="referenceAudio"
        label="参考音频"
        hint="给模型一个风格参考：只学气质，不复制旋律与歌词。留空则完全按风格描述生成。"
      />
    </section>

    <section class="card">
      <button class="card-head is-toggle" type="button" :aria-expanded="advancedOpen" @click="advancedOpen = !advancedOpen">
        <span class="card-title">高级设置</span>
        <AppIcon class="fold" :class="{ 'is-open': advancedOpen }" name="chevron-down" :size="16" />
      </button>

      <div v-show="advancedOpen" class="grid">
        <div class="field">
          <span class="field-label">歌词语言</span>
          <div class="control select"><select v-model="vocalLanguage"><option v-for="lang in VOCAL_LANGUAGES" :key="lang[0]" :value="lang[0]">{{ lang[1] }}</option></select>
            <AppIcon class="chevron" name="chevron-down" :size="14" />
          </div>
          <p class="hint">中文歌词建议选中文</p>
        </div>
        <div class="field">
          <span class="field-label">时长（秒）</span>
          <div class="control">
            <input
              class="duration-input"
              type="number"
              min="10"
              max="480"
              step="1"
              :value="durationAuto ? String(durationEstimate) : duration"
              :disabled="durationAuto"
              :placeholder="`自动约 ${durationEstimate} 秒`"
              @input="onDurationInput"
            />
            <label class="auto-toggle" title="按歌词行数估算时长；取消勾选后可手填">
              <input v-model="durationAuto" type="checkbox" />
              <span>自动</span>
            </label>
            <span class="suffix">10–480</span>
          </div>
          <p class="hint">
            {{ durationAuto ? `按歌词估算约 ${durationEstimate} 秒（每句约 3.5 秒 + 前后奏）` : '手动指定；勾选「自动」恢复按歌词估算' }}
          </p>
        </div>
        <div class="field">
          <span class="field-label">BPM</span>
          <div class="control"><input v-model="bpm" type="number" min="30" max="300" placeholder="自动" /></div>
        </div>
        <div class="field">
          <span class="field-label">调性</span>
          <div class="control select"><select v-model="keyScale"><option v-for="key in KEY_SCALES" :key="key" :value="key">{{ key || '自动' }}</option></select>
            <AppIcon class="chevron" name="chevron-down" :size="14" />
          </div>
        </div>
        <div class="field">
          <span class="field-label">拍号</span>
          <div class="control select"><select v-model="timeSignature"><option v-for="beat in TIME_SIGNATURES" :key="beat" :value="beat">{{ beat || '自动' }}</option></select>
            <AppIcon class="chevron" name="chevron-down" :size="14" />
          </div>
        </div>
        <div class="field">
          <span class="field-label">推理步数</span>
          <div class="control"><input v-model="steps" type="number" min="1" max="100" /><span class="suffix">turbo 建议 8</span></div>
        </div>
        <div class="field">
          <span class="field-label">seed</span>
          <div class="control"><input v-model="seed" type="number" placeholder="随机" /><button class="random-btn" type="button" @click="randomizeSeed">随机</button></div>
        </div>
        <div class="field">
          <span class="field-label">批量</span>
          <div class="control select"><select v-model="batch"><option value="1">1</option><option value="2">2</option></select>
            <AppIcon class="chevron" name="chevron-down" :size="14" />
          </div>
          <p class="hint">{{ system.gpu?.memory_gb ? `${system.vramLabel}下实际只能跑 1 首` : '当前显存下实际只能跑 1 首' }}</p>
        </div>
      </div>

      <p class="footnote">负向风格 / Thinking 需要内置 5Hz LM，本机未启用该模型（{{ system.gpuLabel }}），因此这里不提供；留空（自动）的项由后端取默认值。</p>
    </section>
  </div>
</template>

<style scoped>
.custom-form { display: flex; flex-direction: column; gap: var(--gap-lg); }
.card { padding: 18px 20px; background: var(--bg); border: 1px solid var(--surface-3); border-radius: var(--radius-card); }
.card-head { display: flex; align-items: center; justify-content: space-between; gap: var(--gap-md); width: 100%; margin-bottom: 10px; }
.card-title { color: var(--text-2); font-size: var(--fs-13); font-weight: var(--fw-medium); }
.card-meta { display: flex; align-items: center; gap: 10px; }
.card-hint, .count { color: var(--text-4); font-size: var(--fs-11); }
.is-toggle { cursor: pointer; }
.fold { color: var(--text-3); transition: transform var(--dur) var(--ease-out); }
.fold.is-open { transform: rotate(180deg); }

.textarea { display: block; width: 100%; padding: 0; outline: none; background: transparent; color: var(--text-1); font-size: var(--fs-15); line-height: 1.6; }
.textarea::placeholder { color: var(--text-4); }
.style { height: 88px; }
.lyrics { height: 120px; }
.tag-row { display: flex; flex-wrap: wrap; gap: var(--gap-sm); margin-top: var(--gap-lg); }
.quick { height: 26px; padding: 0 10px; border-radius: var(--radius-pill); background: var(--surface-2); color: var(--text-2); font-size: var(--fs-11); }
.quick:hover { background: var(--surface-2-hover); color: var(--text-1); }
.hint { margin-top: 6px; color: var(--text-4); font-size: var(--fs-11); line-height: 1.5; }
.hint code { color: var(--text-3); }

.grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--gap-lg); margin-top: var(--gap-xs); }
.field { min-width: 0; }
.field-label { display: block; margin-bottom: 6px; color: var(--text-3); font-size: var(--fs-12); }
.control { display: flex; align-items: center; height: 44px; padding: 0 14px; background: var(--surface-2); border: 1px solid transparent; border-radius: var(--radius-thumb); }
.control:focus-within { border-color: var(--accent); }
.control input, .control select { flex: 1; min-width: 0; height: 100%; padding: 0; outline: none; background: transparent; color: var(--text-1); font-size: var(--fs-14); }
.control input[type='number'] { appearance: textfield; }
.select { position: relative; }
.select select { padding-right: 30px; appearance: none; cursor: pointer; }
.select option { background: var(--surface-2); color: var(--text-1); }
.chevron { position: absolute; top: 50%; right: 14px; color: var(--text-3); pointer-events: none; transform: translateY(-50%); }
.suffix { flex: none; margin-left: 8px; color: var(--text-4); font-size: var(--fs-12); white-space: nowrap; }

/* 自动时长：输入框禁用时仍显示估算值，勾选框切回手动 */
.duration-input:disabled { color: var(--text-3); -webkit-text-fill-color: var(--text-3); opacity: 1; }
.auto-toggle { display: inline-flex; align-items: center; gap: 5px; margin-left: auto; color: var(--text-3); font-size: var(--fs-12); cursor: pointer; }
.auto-toggle input { width: 13px; height: 13px; accent-color: var(--accent); cursor: pointer; }
.random-btn { flex: none; margin-left: 8px; color: var(--text-3); font-size: var(--fs-11); }
.random-btn:hover { color: var(--text-1); }
.footnote { margin-top: 14px; color: var(--text-4); font-size: var(--fs-11); line-height: 1.6; }
</style>
