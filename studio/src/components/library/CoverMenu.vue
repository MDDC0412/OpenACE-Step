<script setup lang="ts">
/**
 * CoverMenu —— 作品封面操作弹层：提示词生成 / 上传图片 / 移除封面。
 *
 * 触发按钮默认是「封面」（image 图标）；父级可用 #trigger 插槽换成自己的按钮
 * （例如 TrackRow 的「更多」），弹层以该按钮位置为锚点展开。
 * 操作成功后统一 emit('updated', track)，父级负责刷新列表 / 结果卡。
 */

import { onBeforeUnmount, onMounted, ref } from 'vue'

import { deleteCover, generateCover, uploadCover } from '@/api/cover'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useUiStore } from '@/stores/ui'
import type { Track } from '@/types'

/** placement 展开方向：默认向下；靠近面板底部的入口（TrackRow / ResultPanel）向上展开 */
const props = withDefaults(defineProps<{ track: Track; placement?: 'bottom' | 'top' }>(), {
  placement: 'bottom',
})
const emit = defineEmits<{ updated: [track: Track] }>()

const ui = useUiStore()
const open = ref(false)
const root = ref<HTMLElement | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
/** 正在进行的操作；非 null 时所有入口禁用，避免重复提交 */
const busy = ref<'generate' | 'upload' | 'remove' | null>(null)

function toggle(): void {
  open.value = !open.value
}

/** 点击外部关闭（参考 ModelSelect 的写法） */
function onPointerDown(event: PointerEvent): void {
  if (!open.value) return
  const target = event.target as Node | null
  if (root.value && target && !root.value.contains(target)) open.value = false
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') open.value = false
}

onMounted(() => {
  document.addEventListener('pointerdown', onPointerDown)
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onPointerDown)
  document.removeEventListener('keydown', onKeydown)
})

/** 统一执行一次异步操作：加锁 → 抛 updated → 收起弹层 → toast 结果 */
async function run(
  kind: 'generate' | 'upload' | 'remove',
  task: () => Promise<Track>,
  okText: string,
  failText: string,
): Promise<void> {
  if (busy.value !== null) return
  busy.value = kind
  try {
    emit('updated', await task())
    open.value = false
    ui.notify(okText)
  } catch (error) {
    ui.notify(error instanceof Error && error.message ? error.message : failText)
  } finally {
    busy.value = null
  }
}

/** 用提示词生成：不传 prompt，由后端用 caption 拼 album cover 专用模板（传了会覆盖模板） */
function generate(): void {
  void run('generate', () => generateCover(props.track.id), '封面已生成', '封面生成失败')
}

function pickFile(): void {
  if (busy.value === null) fileInput.value?.click()
}

function onFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = '' // 清空后同一个文件再次选择仍能触发 change
  if (!file) return
  void run('upload', () => uploadCover(props.track.id, file), '封面已上传', '封面上传失败')
}

function remove(): void {
  void run('remove', () => deleteCover(props.track.id), '封面已移除', '移除封面失败')
}
</script>

<template>
  <div ref="root" class="cover-menu">
    <!-- 默认触发按钮：封面（image 图标）；父级传 #trigger 时用父级按钮做锚点 -->
    <button
      v-if="!$slots.trigger"
      class="cover-menu__trigger"
      type="button"
      aria-label="封面"
      aria-haspopup="menu"
      :aria-expanded="open"
      @click.stop="toggle"
    >
      <AppIcon name="image" :size="20" />
    </button>
    <span v-else class="cover-menu__trigger" @click.stop="toggle">
      <slot name="trigger" />
    </span>

    <Transition name="cover-pop">
      <div v-if="open" class="cover-menu__panel" :class="`is-${placement}`" role="menu" aria-label="封面操作" @click.stop>
        <button class="cover-menu__item" type="button" role="menuitem" :disabled="busy !== null" @click="generate">
          <span v-if="busy === 'generate'" class="cover-menu__spinner" />
          <AppIcon v-else name="sparkles" :size="16" />
          <span class="cover-menu__text">{{ busy === 'generate' ? '生成中…（可能需要 1–2 分钟）' : '用提示词生成' }}</span>
        </button>
        <button class="cover-menu__item" type="button" role="menuitem" :disabled="busy !== null" @click="pickFile">
          <span v-if="busy === 'upload'" class="cover-menu__spinner" />
          <AppIcon v-else name="upload" :size="16" />
          <span class="cover-menu__text">{{ busy === 'upload' ? '上传中…' : '上传图片' }}</span>
        </button>
        <button v-if="track.cover_url" class="cover-menu__item" type="button" role="menuitem" :disabled="busy !== null" @click="remove">
          <span v-if="busy === 'remove'" class="cover-menu__spinner" />
          <AppIcon v-else name="trash" :size="16" />
          <span class="cover-menu__text">{{ busy === 'remove' ? '移除中…' : '移除封面' }}</span>
        </button>

        <input ref="fileInput" class="cover-menu__file" type="file" accept="image/png,image/jpeg,image/webp" @change="onFileChange" />
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.cover-menu { position: relative; display: flex; flex: none; }
.cover-menu__trigger {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-3);
  transition: color var(--dur) var(--ease-out);
}
.cover-menu__trigger:hover { color: var(--text-1); }
.cover-menu__panel {
  position: absolute;
  right: 0;
  z-index: var(--z-dropdown);
  width: 240px;
  padding: var(--gap-sm);
  border: 1px solid var(--border);
  border-radius: var(--radius-tile);
  background: var(--surface-2);
  box-shadow: var(--shadow-pop);
}
.cover-menu__panel.is-bottom { top: calc(100% + 8px); }
.cover-menu__panel.is-top { bottom: calc(100% + 8px); }
.cover-menu__item {
  display: flex;
  align-items: center;
  gap: var(--gap-md);
  width: 100%;
  padding: 10px 12px;
  border-radius: var(--radius-thumb);
  color: var(--text-2);
  font-size: var(--fs-13);
  text-align: left;
  transition:
    background var(--dur) var(--ease-out),
    color var(--dur) var(--ease-out);
}
.cover-menu__item:hover:not(:disabled) { background: var(--surface-3); color: var(--text-1); }
.cover-menu__item:disabled { color: var(--text-4); cursor: not-allowed; }
.cover-menu__text { min-width: 0; line-height: var(--lh-normal); }
.cover-menu__spinner {
  flex: none;
  width: 16px;
  height: 16px;
  border: 2px solid var(--surface-4);
  border-top-color: var(--text-1);
  border-radius: var(--radius-pill);
  animation: cover-spin 0.8s linear infinite;
}
@keyframes cover-spin {
  to { transform: rotate(360deg); }
}
.cover-menu__file { display: none; }
.cover-pop-enter-active,
.cover-pop-leave-active {
  transition: opacity var(--dur-fast) var(--ease-out), transform var(--dur-fast) var(--ease-out);
}
.cover-pop-enter-from,
.cover-pop-leave-to { opacity: 0; transform: translateY(4px); }
</style>
