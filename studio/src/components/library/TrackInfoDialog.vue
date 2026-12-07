<script setup lang="ts">
/**
 * TrackInfoDialog —— 作品信息弹窗：风格/歌词（可编辑或只读）+ 只读详情。
 *
 * editable=true 由「更多 → 风格和歌词」打开，保存时只 emit 变化的字段；
 * editable=false 由「更多 → 详情」打开，纯只读，不渲染输入框与底部按钮。
 */

import { computed, onBeforeUnmount, ref, watch } from 'vue'

import AppIcon from '@/components/ui/AppIcon.vue'
import type { Track } from '@/types'
import { formatDuration } from '@/utils/format'

/** 与 src/api/library.ts 的 TrackPatch 结构一致（父级以那份导出类型为准） */
interface TrackPatch {
  title?: string
  caption?: string
  lyrics?: string
  bpm?: number | null
  key_scale?: string
  time_signature?: string
  duration?: number | null
}

const props = defineProps<{
  open: boolean
  track: Track | null
  /** true = 风格和歌词可编辑；false = 纯详情（只读） */
  editable: boolean
  /** 父级保存中 */
  saving: boolean
}>()
const emit = defineEmits<{ save: [patch: TrackPatch]; close: [] }>()

const STATUS_TEXT: Record<Track['status'], string> = {
  queued: '排队中',
  running: '生成中',
  succeeded: '已完成',
  failed: '失败',
}

const form = ref<{ title: string; caption: string; lyrics: string }>({
  title: '',
  caption: '',
  lyrics: '',
})

function close(): void {
  emit('close')
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') close()
}

// 打开时填充表单 + 挂 Esc；保存过程中父级刷新 track 不重置正在编辑的内容
watch(
  () => props.open,
  (open) => {
    if (!open) {
      document.removeEventListener('keydown', onKeydown)
      return
    }
    form.value = {
      title: props.track?.title ?? '',
      caption: props.track?.caption ?? '',
      lyrics: props.track?.lyrics ?? '',
    }
    document.addEventListener('keydown', onKeydown)
  },
  { immediate: true },
)
onBeforeUnmount(() => document.removeEventListener('keydown', onKeydown))

const statusText = computed(() => (props.track ? STATUS_TEXT[props.track.status] : '—'))
const createdAt = computed(() => (props.track ? new Date(props.track.created_at).toLocaleString('zh-CN') : '—'))

/** 空值统一显示 — */
function dash(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return String(value) === '' ? '—' : String(value)
}

/** 只 emit 与父级 track 相比真正变化的字段；无改动 emit 空对象 */
function submit(): void {
  const track = props.track
  if (!track || props.saving) return
  const patch: TrackPatch = {}
  const nextTitle = form.value.title.trim()
  if (nextTitle !== track.title) patch.title = nextTitle
  if (form.value.caption !== track.caption) patch.caption = form.value.caption
  if (form.value.lyrics !== track.lyrics) patch.lyrics = form.value.lyrics
  emit('save', patch)
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="overlay" @click.self="close">
      <section v-if="track" class="dialog" role="dialog" aria-modal="true" aria-labelledby="track-info-title">
        <header class="dialog__head">
          <h2 id="track-info-title" class="dialog__title">{{ editable ? '编辑歌曲信息' : '作品详情' }}</h2>
          <button type="button" class="dialog__close" aria-label="关闭" @click="close">
            <AppIcon name="close" :size="16" />
          </button>
        </header>

        <div class="dialog__body">
          <section v-if="editable" class="group">
            <label class="field">
              <span class="field__label">歌曲名</span>
              <input
                v-model="form.title"
                class="field__input is-title"
                maxlength="80"
                placeholder="给这首歌起个名字"
              />
              <span class="field__hint">留空则自动用歌词首行或描述的前 24 个字；作品行、播放器、歌词页都会跟着变。</span>
            </label>
            <label class="field">
              <span class="field__label">风格描述</span>
              <textarea v-model="form.caption" class="field__input is-caption" maxlength="600" placeholder="描述曲风、情绪、乐器…" />
            </label>
            <label class="field">
              <span class="field__label">歌词</span>
              <textarea v-model="form.lyrics" class="field__input is-lyrics" maxlength="2000" placeholder="每行一句歌词…" />
            </label>
          </section>

          <section v-else class="group">
            <div class="field">
              <span class="field__label">歌曲名</span>
              <p class="readonly">{{ track.title }}</p>
            </div>
            <div class="field">
              <span class="field__label">风格描述</span>
              <p class="readonly">{{ track.caption || '—' }}</p>
            </div>
            <div class="field">
              <span class="field__label">歌词</span>
              <p class="readonly">{{ track.lyrics || '—' }}</p>
            </div>
          </section>

          <section class="group">
            <h3 class="group__title">详情</h3>
            <dl class="meta">
              <div class="meta__row"><dt class="meta__key">状态</dt><dd class="meta__val">{{ statusText }}</dd></div>
              <div class="meta__row"><dt class="meta__key">模型</dt><dd class="meta__val">{{ dash(track.model) }}</dd></div>
              <div class="meta__row"><dt class="meta__key">时长</dt><dd class="meta__val">{{ formatDuration(track.duration) }}</dd></div>
              <div class="meta__row"><dt class="meta__key">BPM</dt><dd class="meta__val">{{ dash(track.bpm) }}</dd></div>
              <div class="meta__row"><dt class="meta__key">调性</dt><dd class="meta__val">{{ dash(track.key_scale) }}</dd></div>
              <div class="meta__row"><dt class="meta__key">拍号</dt><dd class="meta__val">{{ dash(track.time_signature) }}</dd></div>
              <div class="meta__row"><dt class="meta__key">Seed</dt><dd class="meta__val">{{ dash(track.seed) }}</dd></div>
              <div class="meta__row"><dt class="meta__key">创建时间</dt><dd class="meta__val">{{ createdAt }}</dd></div>
              <div class="meta__row"><dt class="meta__key">作品 ID</dt><dd class="meta__val is-id">{{ track.id }}</dd></div>
            </dl>
            <p v-if="track.error" class="meta__error">失败原因：{{ track.error }}</p>
          </section>
        </div>

        <footer v-if="editable" class="dialog__foot">
          <button type="button" class="btn" @click="close">取消</button>
          <button type="button" class="btn btn--primary" :disabled="saving" @click="submit">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.overlay {
  position: fixed; inset: 0; z-index: var(--z-toast);
  display: grid; place-items: center; padding: var(--gap-3xl);
  background: rgb(0 0 0 / 62%);
}
.dialog {
  display: flex; flex-direction: column; width: min(560px, 100%); max-height: 86vh;
  border: 1px solid var(--border); border-radius: var(--radius-card);
  background: var(--surface); box-shadow: var(--shadow-pop); overflow: hidden;
}
.dialog__head { display: flex; align-items: center; justify-content: space-between; gap: var(--gap-md); padding: 18px 20px 12px; }
.dialog__title { font-size: var(--fs-16); font-weight: var(--fw-semibold); color: var(--text-1); }
.dialog__close { display: grid; place-items: center; flex: none; width: 30px; height: 30px; border-radius: var(--radius-pill); color: var(--text-3); }
.dialog__close:hover { background: var(--surface-2); color: var(--text-1); }
.dialog__body { display: flex; flex-direction: column; gap: var(--gap-2xl); padding: 0 20px 16px; overflow-y: auto; }
.group { display: flex; flex-direction: column; gap: 10px; padding: 16px; border: 1px solid var(--surface-3); border-radius: var(--radius-tile); background: var(--bg); }
.group__title { font-size: var(--fs-13); font-weight: var(--fw-semibold); color: var(--text-2); }
.field { display: flex; flex-direction: column; gap: var(--gap-sm); }
.field__label { font-size: var(--fs-12); color: var(--text-3); }
.field__input {
  width: 100%; padding: 10px 12px; border: 1px solid transparent;
  border-radius: var(--radius-thumb); background: var(--surface-2);
  color: var(--text-1); font-size: var(--fs-13); line-height: var(--lh-normal);
}
.field__input:focus { border-color: var(--accent); }
.field__input.is-caption { height: 88px; }
.field__input.is-title { height: 38px; }
.field__input.is-lyrics { height: 140px; }
.field__hint { color: var(--text-4); font-size: var(--fs-11); line-height: 1.5; }
.readonly { color: var(--text-2); font-size: var(--fs-13); line-height: var(--lh-normal); white-space: pre-wrap; word-break: break-word; }
.meta { display: flex; flex-direction: column; gap: 6px; margin: 0; }
.meta__row { display: grid; grid-template-columns: 64px minmax(0, 1fr); gap: var(--gap-lg); align-items: baseline; }
.meta__key { color: var(--text-3); font-size: var(--fs-12); }
.meta__val { min-width: 0; margin: 0; color: var(--text-2); font-size: var(--fs-13); word-break: break-word; }
.meta__val.is-id { color: var(--text-3); font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: var(--fs-11); user-select: text; }
.meta__error { color: var(--danger); font-size: var(--fs-12); line-height: var(--lh-normal); white-space: pre-line; word-break: break-word; }
.dialog__foot { display: flex; justify-content: space-between; gap: var(--gap-md); padding: 12px 20px 18px; border-top: 1px solid var(--border); }
.btn { height: 36px; padding: 0 18px; border-radius: var(--radius-pill); background: var(--surface-2); color: var(--text-1); font-size: var(--fs-13); }
.btn:hover:not(:disabled) { background: var(--surface-3); }
.btn--primary { background: var(--accent); color: var(--on-accent); }
.btn--primary:hover:not(:disabled) { background: var(--accent-hover); }
.btn:disabled { opacity: 0.6; cursor: default; }
</style>
