<script setup lang="ts">
/**
 * ExportDialog —— 「按需导出」弹窗：勾要什么，打成一个 zip 下载。
 *
 * 后端负责打包（音频 / 歌曲信息 JSON / 可复现参数 / LRC 歌词时间轴），
 * 前端只拼查询串并触发浏览器下载。对分轨组也是一样的交互（一次导出整组）。
 */
import { computed, ref, watch } from 'vue'

import { DEFAULT_EXPORT_OPTIONS, groupExportUrl, lrcUrl, trackExportUrl } from '@/api/export'
import AppIcon from '@/components/ui/AppIcon.vue'
import type { ExportOptions } from '@/types'
import { useUiStore } from '@/stores/ui'

const props = defineProps<{
  open: boolean
  /** 'track' 单曲 / 'group' 分轨组 */
  kind: 'track' | 'group'
  id: string
  title: string
  /** 这首歌有没有 LRC（没有就禁用对应勾选并说明原因） */
  hasLrc: boolean
}>()

const emit = defineEmits<{ close: [] }>()

const ui = useUiStore()
const options = ref<ExportOptions>({ ...DEFAULT_EXPORT_OPTIONS })

// 每次打开重置成默认勾选（LRC 没有时自动取消）
watch(
  () => props.open,
  (open) => {
    if (!open) return
    options.value = { ...DEFAULT_EXPORT_OPTIONS, lrc: DEFAULT_EXPORT_OPTIONS.lrc && props.hasLrc }
  },
  { immediate: true },
)

const nothingSelected = computed(
  () => !options.value.audio && !options.value.info && !options.value.params && !options.value.lrc,
)

const lrcHint = computed(() =>
  props.hasLrc
    ? '这首歌生成时算出了时间戳歌词'
    : '这首歌没有时间轴歌词（纯器乐，或 turbo 生成时对齐不准）',
)

function toggle(key: keyof ExportOptions): void {
  if (key === 'lrc' && !props.hasLrc) return
  options.value = { ...options.value, [key]: !options.value[key] }
}

/** 触发下载：zip 走浏览器下载；只勾 LRC 时直接开那个纯文本地址 */
function download(): void {
  if (nothingSelected.value) {
    ui.notify('至少选择一项要导出的内容')
    return
  }
  const url =
    props.kind === 'group'
      ? groupExportUrl(props.id, options.value)
      : trackExportUrl(props.id, options.value)
  window.open(url, '_blank', 'noopener')
  emit('close')
}

/** 单独看/存一份 LRC（不进 zip 时的快捷入口） */
function openLrc(): void {
  window.open(lrcUrl(props.id), '_blank', 'noopener')
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="overlay" @click.self="emit('close')">
      <section class="dialog" role="dialog" aria-modal="true" aria-labelledby="export-title">
        <header class="dialog__head">
          <h2 id="export-title" class="dialog__title">导出 · {{ title }}</h2>
          <button type="button" class="dialog__close" aria-label="关闭" @click="emit('close')">
            <AppIcon name="close" :size="16" />
          </button>
        </header>

        <div class="body">
          <label class="option">
            <input type="checkbox" :checked="options.audio" @change="toggle('audio')" />
            <span class="option__main">
              <span class="option__name">音频文件</span>
              <span class="option__hint">原始格式（mp3 / flac…）</span>
            </span>
          </label>

          <label class="option">
            <input type="checkbox" :checked="options.info" @change="toggle('info')" />
            <span class="option__main">
              <span class="option__name">歌曲信息</span>
              <span class="option__hint">标题 / 描述 / 歌词 / BPM / 调性 / 时长 / Seed 等（.info.json）</span>
            </span>
          </label>

          <label class="option" :class="{ 'is-disabled': !hasLrc }" :aria-disabled="!hasLrc">
            <input type="checkbox" :checked="options.lrc" :disabled="!hasLrc" @change="toggle('lrc')" />
            <span class="option__main">
              <span class="option__name">
                歌词时间轴（LRC）
                <button v-if="hasLrc" type="button" class="link" @click.stop.prevent="openLrc">单独下载</button>
              </span>
              <span class="option__hint">{{ lrcHint }}</span>
            </span>
          </label>

          <label class="option">
            <input type="checkbox" :checked="options.params" @change="toggle('params')" />
            <span class="option__main">
              <span class="option__name">可复现参数</span>
              <span class="option__hint">完整提交参数（.params.json），用于复现同一首歌</span>
            </span>
          </label>
        </div>

        <footer class="dialog__foot">
          <button type="button" class="btn" @click="emit('close')">取消</button>
          <button type="button" class="btn btn--primary" :disabled="nothingSelected" @click="download">
            <AppIcon name="download" :size="15" />
            <span>下载 zip</span>
          </button>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.overlay {
  position: fixed;
  inset: 0;
  z-index: var(--z-toast);
  display: grid;
  place-items: center;
  padding: var(--gap-3xl);
  background: rgb(0 0 0 / 62%);
}

.dialog {
  display: flex;
  flex-direction: column;
  width: min(460px, 100%);
  max-height: 86vh;
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  background: var(--surface);
  box-shadow: var(--shadow-pop);
  overflow: hidden;
}

.dialog__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-md);
  padding: 18px 20px 6px;
}

.dialog__title {
  overflow: hidden;
  color: var(--text-1);
  font-size: var(--fs-16);
  font-weight: var(--fw-semibold);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.dialog__close {
  display: grid;
  place-items: center;
  flex: none;
  width: 30px;
  height: 30px;
  border-radius: var(--radius-pill);
  color: var(--text-3);
}

.dialog__close:hover {
  background: var(--surface-2);
  color: var(--text-1);
}

.body {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 12px 16px;
  overflow-y: auto;
}

.option {
  display: flex;
  align-items: flex-start;
  gap: var(--gap-md);
  padding: 10px 8px;
  border-radius: var(--radius-thumb);
  cursor: pointer;
}

.option:hover {
  background: var(--surface-2);
}

.option.is-disabled {
  cursor: default;
  opacity: 0.55;
}

.option input {
  margin-top: 2px;
  accent-color: var(--accent);
}

.option__main {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.option__name {
  color: var(--text-1);
  font-size: var(--fs-14);
}

.option__hint {
  color: var(--text-4);
  font-size: var(--fs-11);
  line-height: 1.5;
}

.link {
  margin-left: 6px;
  color: var(--accent);
  font-size: var(--fs-11);
}

.dialog__foot {
  display: flex;
  justify-content: flex-end;
  gap: var(--gap-md);
  padding: 12px 20px 18px;
  border-top: 1px solid var(--border);
}

.btn {
  display: inline-flex;
  align-items: center;
  gap: var(--gap-md);
  height: 36px;
  padding: 0 18px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-1);
  font-size: var(--fs-13);
}

.btn:hover:not(:disabled) {
  background: var(--surface-3);
}

.btn--primary {
  background: var(--accent);
  color: var(--on-accent);
}

.btn--primary:hover:not(:disabled) {
  background: var(--accent-hover);
}

.btn:disabled {
  opacity: 0.5;
  cursor: default;
}
</style>
