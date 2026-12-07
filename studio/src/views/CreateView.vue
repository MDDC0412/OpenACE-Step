<script setup lang="ts">
/**
 * CreateView —— 中间创作区编排。
 *
 * 顶部：分段控件（灵感/自定义）+ 模型下拉。
 * 灵感：大输入卡 → 生成按钮 → 2×2 快捷卡。
 * 自定义：参数表单（可滚动）→ 生成按钮。
 * P2 全部为 mock：点「生成」只走 2 秒 loading，不提交任何请求。
 */

import { computed, onBeforeUnmount, ref } from 'vue'

import CustomForm from '@/components/create/CustomForm.vue'
import GenerateButton from '@/components/create/GenerateButton.vue'
import ModelSelect from '@/components/create/ModelSelect.vue'
import PromptBox from '@/components/create/PromptBox.vue'
import QuickActions from '@/components/create/QuickActions.vue'
import SegmentedTabs from '@/components/create/SegmentedTabs.vue'
import { useUiStore } from '@/stores/ui'
import type { CreateMode, ModelOption } from '@/types'

/** mock loading 时长（毫秒） */
const MOCK_GENERATE_MS = 2000

const MODES: { value: CreateMode; label: string }[] = [
  { value: 'inspiration', label: '灵感' },
  { value: 'custom', label: '自定义' },
]

// P2 用 mock 选项：value 用上游模型 ID（/release_task 认的是 ID，不是展示名）。
// 默认取「本机可用」的 2B turbo —— 参考图里是 XL，但本机 6GB 显存跑不了 4B（见 AGENT.md §2）。
const MODELS: ModelOption[] = [
  {
    value: 'acestep-v15-turbo',
    label: 'ACE-Step v1.5 Turbo',
    available: true,
    hint: '2B · 本机可用（默认）',
  },
  {
    value: 'acestep-v15-xl',
    label: 'ACE-Step v1.5 XL',
    available: false,
    hint: '占位：本机 6GB 显存不可用',
  },
]

const ui = useUiStore()

const mode = ref<CreateMode>('inspiration')
const model = ref(MODELS.find((option) => option.available)?.value ?? MODELS[0]?.value ?? '')
const prompt = ref('')
const activeAction = ref<string | null>(null)
/** loading 只属于发起它的那个页签，切页签不能互相串 */
const busyMode = ref<CreateMode | null>(null)

let timer: ReturnType<typeof setTimeout> | null = null

const busy = computed(() => busyMode.value === mode.value)
const selectedModel = computed(() => MODELS.find((option) => option.value === model.value))

function setMode(value: string): void {
  mode.value = value === 'custom' ? 'custom' : 'inspiration'
}

function selectAction(id: string): void {
  activeAction.value = activeAction.value === id ? null : id
}

function generate(): void {
  if (busy.value) return
  // P2 只走 mock；这一句是给 P3 留的：不可用模型不发请求
  if (selectedModel.value && !selectedModel.value.available) {
    ui.notify('该模型在本机不可用，请切换为 Turbo (2B)')
    return
  }
  busyMode.value = mode.value
  timer = setTimeout(() => {
    busyMode.value = null
    timer = null
    ui.notify('已提交生成（P2 mock，未接后端）')
  }, MOCK_GENERATE_MS)
}

onBeforeUnmount(() => {
  if (timer !== null) clearTimeout(timer)
})
</script>

<template>
  <section class="create">
    <header class="create__header">
      <SegmentedTabs :model-value="mode" :options="MODES" @update:model-value="setMode" />
      <ModelSelect v-model="model" :options="MODELS" />
    </header>

    <div v-show="mode === 'inspiration'" class="create__body">
      <div class="create__prompt">
        <PromptBox v-model="prompt" />
      </div>
      <GenerateButton :busy="busy" @click="generate" />
      <QuickActions :active-id="activeAction" @select="selectAction" />
    </div>

    <div v-show="mode === 'custom'" class="create__body create__body--custom">
      <div class="create__form">
        <CustomForm />
      </div>
      <GenerateButton :busy="busy" @click="generate" />
    </div>
  </section>
</template>

<style scoped>
.create {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  padding: 37px var(--pad-panel-create) 4px;
  border-radius: var(--radius-panel);
  background: var(--surface);
  overflow: hidden;
}

.create__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-2xl);
  height: var(--h-seg);
  flex: none;
}

.create__body {
  display: flex;
  flex-direction: column;
  gap: 37px;
  flex: 1;
  min-height: 0;
  margin-top: 38px;
}

.create__prompt {
  flex: 1 1 auto;
  min-height: 200px;
}

.create__body--custom {
  gap: var(--gap-3xl);
}

.create__form {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding-right: var(--gap-xs);
}
</style>
