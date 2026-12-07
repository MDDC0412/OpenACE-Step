<script setup lang="ts">
/**
 * TrackMenu —— 作品行「更多」菜单。
 *
 * scope="all"：封面（生成/上传/移除）+ 风格和歌词 + 详情 + 下载 + 删除（带确认）
 * scope="cover"：只保留封面三项（结果卡用）
 *
 * 弹层用 Teleport 挂到 body + fixed 定位，避免被作品库的滚动容器裁掉；
 * 靠近视口底部时自动向上展开。
 *
 * 成功后 emit('updated', track)（元数据/封面变更）或 emit('deleted', id)，父级负责刷新。
 */

import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

import { deleteCover, generateCover, uploadCover } from '@/api/cover'
import { deleteTrack, updateTrack, type TrackPatch } from '@/api/library'
import ConfirmDialog from '@/components/ui/ConfirmDialog.vue'
import ExportDialog from '@/components/library/ExportDialog.vue'
import TrackInfoDialog from '@/components/library/TrackInfoDialog.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { usePlayerStore } from '@/stores/player'
import { useUiStore } from '@/stores/ui'
import type { Track } from '@/types'

const props = withDefaults(defineProps<{ track: Track; scope?: 'all' | 'cover' }>(), { scope: 'all' })
const emit = defineEmits<{ updated: [track: Track]; deleted: [id: string] }>()

const ui = useUiStore()
const player = usePlayerStore()

const open = ref(false)
const root = ref<HTMLElement | null>(null)
const panelEl = ref<HTMLElement | null>(null)
const panelStyle = ref<Record<string, string>>({})
const fileInput = ref<HTMLInputElement | null>(null)

/** 正在执行的操作；非 null 时其余入口禁用，避免重复提交 */
const busy = ref<'generate' | 'upload' | 'remove' | 'delete' | null>(null)
const infoOpen = ref(false)
const infoEditable = ref(true)
const confirmOpen = ref(false)
const exportOpen = ref(false)
const saving = ref(false)

const PANEL_WIDTH = 248
/** 弹层大致高度：8 项 × 约 38px + 内边距，用于判断向上还是向下展开 */
const PANEL_ESTIMATED_HEIGHT = 370

/** 删除确认文案（含换行，ConfirmDialog 用 pre-line 渲染） */
const deleteMessage = computed(
  () => `确定删除《${props.track.title}》吗？\n音频文件和封面会一起删除，无法恢复。`,
)

/** 根据触发按钮位置摆放弹层（fixed 坐标，贴右对齐） */
function placePanel(): void {
  const rect = root.value?.getBoundingClientRect()
  if (!rect) return
  const left = Math.min(
    window.innerWidth - PANEL_WIDTH - 12,
    Math.max(12, rect.right - PANEL_WIDTH),
  )
  const openUp = rect.bottom + PANEL_ESTIMATED_HEIGHT > window.innerHeight - 12
  panelStyle.value = openUp
    ? { left: `${left}px`, bottom: `${window.innerHeight - rect.top + 8}px` }
    : { left: `${left}px`, top: `${rect.bottom + 8}px` }
}

function toggle(): void {
  open.value = !open.value
  if (open.value) void nextTick(placePanel)
}

function close(): void {
  open.value = false
}

function onPointerDown(event: PointerEvent): void {
  if (!open.value) return
  const target = event.target as Node | null
  if (!target) return
  if (root.value?.contains(target) || panelEl.value?.contains(target)) return
  open.value = false
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') open.value = false
}

onMounted(() => {
  document.addEventListener('pointerdown', onPointerDown)
  document.addEventListener('keydown', onKeydown)
  window.addEventListener('resize', placePanel)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onPointerDown)
  document.removeEventListener('keydown', onKeydown)
  window.removeEventListener('resize', placePanel)
})

function failText(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback
}

async function runCover(
  kind: 'generate' | 'upload' | 'remove',
  task: () => Promise<Track>,
  okText: string,
): Promise<void> {
  if (busy.value !== null) return
  busy.value = kind
  try {
    emit('updated', await task())
    close()
    ui.notify(okText)
  } catch (error) {
    ui.notify(failText(error, '封面操作失败'))
  } finally {
    busy.value = null
  }
}

/** 用提示词生成：不传 prompt，由后端用 caption 拼 album cover 专用模板 */
function generate(): void {
  void runCover('generate', () => generateCover(props.track.id), '封面已生成')
}

function pickFile(): void {
  if (busy.value === null) fileInput.value?.click()
}

function onFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  void runCover('upload', () => uploadCover(props.track.id, file), '封面已上传')
}

function removeCover(): void {
  void runCover('remove', () => deleteCover(props.track.id), '封面已移除')
}

/** 打开作品信息弹窗：editable=false 为只读「详情」 */
function openInfo(editable: boolean): void {
  infoEditable.value = editable
  infoOpen.value = true
  close()
}

async function saveInfo(patch: TrackPatch): Promise<void> {
  if (Object.keys(patch).length === 0) {
    infoOpen.value = false
    return
  }
  saving.value = true
  try {
    emit('updated', await updateTrack(props.track.id, patch))
    infoOpen.value = false
    ui.notify('已保存')
  } catch (error) {
    ui.notify(failText(error, '保存失败'))
  } finally {
    saving.value = false
  }
}

function download(): void {
  const url = props.track.download_url
  close()
  if (!url) {
    ui.notify('该作品还没有可下载的音频')
    return
  }
  window.open(url, '_blank', 'noopener')
}

function askDelete(): void {
  confirmOpen.value = true
  close()
}

/** 打开「导出」弹窗（勾选音频 / 歌曲信息 / 参数 / LRC） */
function openExport(): void {
  exportOpen.value = true
  close()
}

async function confirmDelete(): Promise<void> {
  if (busy.value !== null) return
  busy.value = 'delete'
  try {
    await deleteTrack(props.track.id)
    // 删的是当前曲目就清空播放器；只是队列里的其它作品则从队列剔除（否则「下一首」会加载到已删音频）
    player.removeFromQueue(props.track.id)
    confirmOpen.value = false
    emit('deleted', props.track.id)
    ui.notify('作品已删除')
  } catch (error) {
    ui.notify(failText(error, '删除失败'))
  } finally {
    busy.value = null
  }
}
</script>

<template>
  <div ref="root" class="menu">
    <button
      v-if="!$slots.trigger"
      class="menu__trigger"
      type="button"
      aria-label="更多操作"
      aria-haspopup="menu"
      :aria-expanded="open"
      @click.stop="toggle"
    >
      <AppIcon name="more" :size="20" />
    </button>
    <span v-else class="menu__trigger" @click.stop="toggle">
      <slot name="trigger" />
    </span>

    <Teleport to="body">
      <Transition name="menu-pop">
        <div
          v-if="open"
          ref="panelEl"
          class="menu__panel"
          :style="panelStyle"
          role="menu"
          aria-label="作品操作"
          @click.stop
        >
          <button class="menu__item" type="button" role="menuitem" :disabled="busy !== null" @click="generate">
            <span v-if="busy === 'generate'" class="menu__spinner" />
            <AppIcon v-else name="sparkles" :size="16" />
            <span class="menu__text">{{ busy === 'generate' ? '生成中…（可能需要 1–2 分钟）' : '用提示词生成封面' }}</span>
          </button>
          <button class="menu__item" type="button" role="menuitem" :disabled="busy !== null" @click="pickFile">
            <span v-if="busy === 'upload'" class="menu__spinner" />
            <AppIcon v-else name="upload" :size="16" />
            <span class="menu__text">{{ busy === 'upload' ? '上传中…' : '上传封面图片' }}</span>
          </button>
          <button
            v-if="track.cover_url"
            class="menu__item"
            type="button"
            role="menuitem"
            :disabled="busy !== null"
            @click="removeCover"
          >
            <span v-if="busy === 'remove'" class="menu__spinner" />
            <AppIcon v-else name="trash" :size="16" />
            <span class="menu__text">{{ busy === 'remove' ? '移除中…' : '移除封面' }}</span>
          </button>

          <template v-if="scope === 'all'">
            <div class="menu__divider" role="separator" />
            <button class="menu__item" type="button" role="menuitem" @click="openInfo(true)">
              <AppIcon name="music" :size="16" />
              <span class="menu__text">编辑歌曲信息</span>
            </button>
            <button class="menu__item" type="button" role="menuitem" @click="openInfo(false)">
              <AppIcon name="search" :size="16" />
              <span class="menu__text">详情</span>
            </button>
            <button class="menu__item" type="button" role="menuitem" @click="download">
              <AppIcon name="download" :size="16" />
              <span class="menu__text">下载</span>
            </button>
            <button class="menu__item" type="button" role="menuitem" @click="openExport">
              <AppIcon name="queue" :size="16" />
              <span class="menu__text">导出…（含歌词时间轴）</span>
            </button>
            <div class="menu__divider" role="separator" />
            <button class="menu__item menu__item--danger" type="button" role="menuitem" @click="askDelete">
              <AppIcon name="trash" :size="16" />
              <span class="menu__text">删除</span>
            </button>
          </template>
        </div>
      </Transition>
    </Teleport>

    <input
      ref="fileInput"
      class="menu__file"
      type="file"
      accept="image/png,image/jpeg,image/webp"
      @change="onFileChange"
    />

    <TrackInfoDialog
      :open="infoOpen"
      :track="track"
      :editable="infoEditable"
      :saving="saving"
      @save="saveInfo"
      @close="infoOpen = false"
    />
    <ExportDialog
      :open="exportOpen"
      kind="track"
      :id="track.id"
      :title="track.title"
      :has-lrc="track.has_lrc"
      @close="exportOpen = false"
    />
    <ConfirmDialog
      :open="confirmOpen"
      title="删除作品"
      :message="deleteMessage"
      confirm-label="删除"
      danger
      :busy="busy === 'delete'"
      @confirm="confirmDelete"
      @cancel="confirmOpen = false"
    />
  </div>
</template>

<style scoped>
.menu { position: relative; display: flex; flex: none; }
.menu__trigger {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-3);
  transition: color var(--dur) var(--ease-out);
}
.menu__trigger:hover { color: var(--text-1); }
.menu__panel {
  position: fixed;
  z-index: var(--z-dropdown);
  width: 248px;
  padding: var(--gap-sm);
  border: 1px solid var(--border);
  border-radius: var(--radius-tile);
  background: var(--surface-2);
  box-shadow: var(--shadow-pop);
}
.menu__item {
  display: flex;
  align-items: center;
  gap: var(--gap-md);
  width: 100%;
  padding: 9px 12px;
  border-radius: var(--radius-thumb);
  color: var(--text-2);
  font-size: var(--fs-13);
  text-align: left;
  transition: background var(--dur) var(--ease-out), color var(--dur) var(--ease-out);
}
.menu__item:hover:not(:disabled) { background: var(--surface-3); color: var(--text-1); }
.menu__item:disabled { color: var(--text-4); cursor: not-allowed; }
.menu__item--danger { color: var(--danger); }
.menu__item--danger:hover:not(:disabled) { background: var(--danger); color: var(--text-1); }
.menu__text { min-width: 0; line-height: var(--lh-normal); }
.menu__divider { height: 1px; margin: 4px 6px; background: var(--border); }
.menu__spinner {
  flex: none;
  width: 16px;
  height: 16px;
  border: 2px solid var(--surface-4);
  border-top-color: var(--text-1);
  border-radius: var(--radius-pill);
  animation: menu-spin 0.8s linear infinite;
}
@keyframes menu-spin { to { transform: rotate(360deg); } }
.menu__file { display: none; }
.menu-pop-enter-active,
.menu-pop-leave-active {
  transition: opacity var(--dur-fast) var(--ease-out), transform var(--dur-fast) var(--ease-out);
}
.menu-pop-enter-from,
.menu-pop-leave-to { opacity: 0; transform: translateY(4px); }
</style>
