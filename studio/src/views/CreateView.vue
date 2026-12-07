<script setup lang="ts">
/**
 * CreateView —— 中间创作区。
 *
 * 排版只负责区域划分，状态机在 `composables/useCreateFlow.ts`：
 *   主分段：灵感 / 自定义 / 翻唱 / 重绘
 *   高级（二级菜单，需 base 模型）：分轨 / 加层 / 续写
 * 模型切换在这里提前触发（`stores/models.ts`），让用户在填表时模型就已经换好，
 * 点「生成」时通常不必再等那 9 秒。
 */

import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import AdvancedMenu from '@/components/create/AdvancedMenu.vue'
import CustomForm from '@/components/create/CustomForm.vue'
import EditForm from '@/components/create/EditForm.vue'
import ExtractForm from '@/components/create/ExtractForm.vue'
import GenerateButton from '@/components/create/GenerateButton.vue'
import ModelSelect from '@/components/create/ModelSelect.vue'
import PolishPanel from '@/components/create/PolishPanel.vue'
import ProgressPanel from '@/components/create/ProgressPanel.vue'
import PromptBox from '@/components/create/PromptBox.vue'
import ResultPanel from '@/components/create/ResultPanel.vue'
import SegmentedTabs from '@/components/create/SegmentedTabs.vue'
import StemToolForm from '@/components/create/StemToolForm.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { useCreateFlow } from '@/composables/useCreateFlow'
import { useModelsStore } from '@/stores/models'
import { useSettingsStore } from '@/stores/settings'
import { useUiStore } from '@/stores/ui'
import {
  ADVANCED_MODES,
  PRIMARY_MODES,
  type CreateMode,
  type ModelOption,
  type Track,
} from '@/types'

const BASE_MODEL = 'acestep-v15-base'
const TURBO_MODEL = 'acestep-v15-turbo'

/** 页签文案与模式清单分开：清单只有一份（types），这里只负责中文名与悬停说明 */
const MODE_LABELS: Record<CreateMode, string> = {
  inspiration: '灵感',
  custom: '自定义',
  cover: '翻唱',
  repaint: '重绘',
  extract: '分轨',
  lego: '加层',
  complete: '续写',
}

/** 鼠标悬停时告诉用户「这个模式要你填什么、和别的模式差在哪」 */
const MODE_HINTS: Record<CreateMode, string> = {
  inspiration: '一句话交给 AI：先扩写成完整的风格 / 歌词 / 参数，确认后再生成',
  custom: '自己写描述和歌词、自己设参数，不经 AI 改写（描述仍是必填的提示词）',
  cover: '上传一首歌，按你的描述换风格重做一版；旋律与结构参考原曲，还原强度可调',
  repaint: '上传音频并框选一段，只重画这一段，其余部分保留原曲',
  extract: '把整首歌拆成人声 / 鼓 / 贝斯等独立音轨（需要 base 模型）',
  lego: '在已有歌曲上补一层，例如只生成一条贝斯（需要 base 模型）',
  complete: '给一段没写完的音频，让模型顺着补完（需要 base 模型）',
}

const MODES = PRIMARY_MODES.map((value) => ({
  value,
  label: MODE_LABELS[value],
  hint: MODE_HINTS[value],
}))
const ADVANCED_OPTIONS = ADVANCED_MODES.map((value) => ({
  value,
  label: MODE_LABELS[value],
  hint: MODE_HINTS[value],
}))

const {
  mode,
  model,
  prompt,
  stage,
  draft,
  polishedBy,
  result,
  error,
  elapsed,
  busy,
  busyLabel,
  running,
  hasPanel,
  buttonLabel,
  llmReady,
  setMode,
  updateDraft,
  generate,
  repolish,
  retry,
  resubmit,
  regenerateForLrc,
  editParams,
  cancel,
} = useCreateFlow()

const customForm = ref<InstanceType<typeof CustomForm> | null>(null)
const editForm = ref<InstanceType<typeof EditForm> | null>(null)
const stemForm = ref<InstanceType<typeof StemToolForm> | null>(null)
const extractForm = ref<InstanceType<typeof ExtractForm> | null>(null)
const settings = useSettingsStore()
const ui = useUiStore()
const models = useModelsStore()

/** 翻唱/重绘共用同一套「高级编辑」区块 */
const isEditMode = computed(() => mode.value === 'cover' || mode.value === 'repaint')
/** 加层/续写共用一套「给音频补内容」表单 */
const isStemToolMode = computed(() => mode.value === 'lego' || mode.value === 'complete')
const isExtractMode = computed(() => mode.value === 'extract')
const isAdvancedMode = computed(() => (ADVANCED_MODES as readonly string[]).includes(mode.value))

/** 模型下拉：自动 + 两个真实模型；base 没下载时不可选 */
const modelOptions = computed<ModelOption[]>(() => [
  {
    value: '',
    label: '自动（按任务）',
    available: true,
    hint: models.loaded ? `当前已加载 ${models.loaded.replace('acestep-v15-', '')}` : '生成用 turbo，分轨用 base',
  },
  { value: TURBO_MODEL, label: 'v1.5 Turbo', available: true, hint: '生成 / 翻唱 / 重绘 · 快' },
  {
    value: BASE_MODEL,
    label: 'v1.5 Base',
    available: models.has(BASE_MODEL),
    hint: models.has(BASE_MODEL) ? '分轨 / 加层 / 续写 · 慢' : '权重未下载',
  },
])

/**
 * 这一轮真正要用的模型：
 * 高级功能（分轨/加层/续写）**固定用 base** —— 即使下拉里选了 turbo 也不会用它，
 * 否则会先白切一次 turbo、提交时又切回 base，白白多等一次切换。
 */
const targetModel = computed(() =>
  isAdvancedMode.value ? BASE_MODEL : model.value || TURBO_MODEL,
)

/** 需要 base 但机器上没有权重时，提前把话说清楚 */
const missingBase = computed(() => isAdvancedMode.value && !models.has(BASE_MODEL) && !models.loading)

/** 模型切换状态提示（切换约 9 秒，提前开始切换后这里通常一闪而过） */
const warmingLabel = computed(() => {
  const target = models.warming
  if (!target) return ''
  return `正在准备 ${target.replace('acestep-v15-', '')} 模型…`
})

const extractBusy = ref(false)
const buttonBusy = computed(() => busy.value || extractBusy.value)

/** 翻唱 / 重绘的主按钮文案：闲置态要写明这次要做什么 */
const editLabel = computed(() => {
  if (stage.value === 'done') return '再来一次'
  if (stage.value === 'failed') return '重试'
  if (busy.value) return busyLabel.value
  return mode.value === 'cover' ? '开始翻唱' : '开始重绘'
})

const stemLabel = computed(() => {
  if (stage.value === 'done') return '再来一次'
  if (stage.value === 'failed') return '重试'
  if (busy.value) return busyLabel.value
  return mode.value === 'lego' ? '开始加层' : '开始续写'
})

const extractLabel = computed(() => (extractBusy.value ? '提交中…' : '开始提取'))

/** LLM 是否可用：设置弹窗里读到的最新值优先，其次开机时探测的 health */
const showLlmHint = computed(
  () => !hasPanel.value && (settings.view?.llm.ready ?? llmReady.value) === false,
)

/**
 * 切页签/换模型时：还没提交就把模型切换放到后台，尽量让用户感觉不到等待。
 * 加 700ms 防抖：来回点几个页签时不会连续触发两次 9 秒的模型切换。
 * 生成进行中先不切（桥接层也会拒绝，但少发一次请求更干净），等任务结束再补。
 */
let warmTimer: ReturnType<typeof setTimeout> | null = null
function scheduleWarm(delay: number): void {
  if (warmTimer !== null) clearTimeout(warmTimer)
  warmTimer = setTimeout(() => {
    warmTimer = null
    void models.ensure(targetModel.value)
  }, delay)
}

watch([() => mode.value, () => model.value], () => {
  if (buttonBusy.value) return
  scheduleWarm(700)
})

// 生成结束后，如果当前页签需要的模型还没加载，这时再补一次预热
watch(buttonBusy, (busyNow) => {
  if (!busyNow) scheduleWarm(300)
})

onBeforeUnmount(() => {
  if (warmTimer !== null) clearTimeout(warmTimer)
})

onMounted(() => {
  void models.initialize(targetModel.value)
})

/** 灵感按钮：第一次点击润色，第二次提交 */
function onInspirationClick(): void {
  void generate()
}

/** 结果卡里改了封面/元数据：同步给状态机，避免「再来一次」用旧对象 */
function onResultUpdated(track: Track): void {
  result.value = track
}

/** 自定义按钮：直接取表单参数提交 */
function onCustomClick(): void {
  void generate(customForm.value?.payload)
}

/** 翻唱/重绘按钮：先过一遍表单的必填检查再提交 */
function onEditClick(): void {
  const problem = editForm.value?.problem
  if (problem) {
    ui.notify(problem)
    return
  }
  void generate(editForm.value?.payload)
}

/** 加层/续写按钮 */
function onStemClick(): void {
  const problem = stemForm.value?.problem
  if (problem) {
    ui.notify(problem)
    return
  }
  void generate(stemForm.value?.payload)
}

/** 分轨按钮：表单自己提交（一次出多条，不走单曲状态机） */
function onExtractClick(): void {
  const problem = extractForm.value?.problem
  if (problem) {
    ui.notify(problem)
    return
  }
  void extractForm.value?.submit()
}
</script>

<template>
  <section class="create">
    <!-- 没有左侧导航栏了，品牌标识放在创作区顶部；模型下拉也放这一行，给页签腾出宽度 -->
    <header class="create__brand">
      <AppIcon name="music" :size="20" />
      <span>ACE Music</span>
      <div class="create__right">
        <span v-if="warmingLabel" class="create__warming">{{ warmingLabel }}</span>
        <ModelSelect v-model="model" :options="modelOptions" />
      </div>
    </header>

    <div class="create__header">
      <div class="create__modes">
        <SegmentedTabs :model-value="mode" :options="MODES" @update:model-value="setMode" />
        <AdvancedMenu
          :model-value="mode"
          :options="ADVANCED_OPTIONS"
          :active="isAdvancedMode"
          @select="setMode"
        />
      </div>
    </div>

    <p v-if="missingBase" class="create__hint">
      高级功能需要 base 模型，但本机 checkpoints 里还没有它（约 4.6GB）。
      先下载 base 模型权重（约 4.6GB），完成后这里会自动可用。
    </p>
    <p v-else-if="models.error" class="create__hint create__hint--error">
      模型切换失败：{{ models.error }}（生成仍会按任务自动重试一次）
    </p>

    <div v-show="mode === 'inspiration'" class="create__body">
      <div class="create__prompt" :class="{ 'is-compact': hasPanel }">
        <PromptBox v-model="prompt" :disabled="busy" />
      </div>

      <p v-if="showLlmHint" class="create__hint">
        未配置 LLM 润色：生成时会直接用你的原话作为描述。
        <button type="button" class="create__hint-link" @click="settings.openDialog()">去设置</button>
        里填 Base URL / 模型 / Key，之后会自动扩写成结构化参数。
      </p>

      <div v-if="hasPanel && mode === 'inspiration'" class="create__panel">
        <PolishPanel
          v-if="stage === 'preview' && draft"
          :model-value="draft"
          :model-name="polishedBy"
          :repolishing="false"
          @update:model-value="updateDraft"
          @repolish="repolish"
        />
        <ProgressPanel
          v-else-if="stage === 'submitting' || stage === 'generating' || stage === 'failed'"
          :elapsed="elapsed"
          :error="error"
          :running="running"
          :submitting="stage === 'submitting'"
          @cancel="cancel"
          @retry="retry"
        />
        <ResultPanel
          v-else-if="stage === 'done' && result"
          :track="result"
          @updated="onResultUpdated"
          @again="resubmit"
          @retry-lrc="regenerateForLrc"
          @edit="editParams"
        />
      </div>

      <GenerateButton :busy="busy" :label="buttonLabel" :busy-label="busyLabel" @click="onInspirationClick" />
    </div>

    <div v-show="mode === 'custom'" class="create__body create__body--custom">
      <ProgressPanel
        v-if="mode === 'custom' && (stage === 'submitting' || stage === 'generating' || stage === 'failed')"
        :elapsed="elapsed"
        :error="error"
        :running="running"
        :submitting="stage === 'submitting'"
        @cancel="cancel"
        @retry="retry"
      />
      <ResultPanel
        v-else-if="mode === 'custom' && stage === 'done' && result"
        :track="result"
        @again="resubmit"
        @retry-lrc="regenerateForLrc"
        @edit="editParams"
      />
      <div class="create__form">
        <CustomForm ref="customForm" />
      </div>
      <GenerateButton :busy="busy" :label="buttonLabel" :busy-label="busyLabel" @click="onCustomClick" />
    </div>

    <div v-show="isEditMode" class="create__body create__body--custom">
      <ProgressPanel
        v-if="isEditMode && (stage === 'submitting' || stage === 'generating' || stage === 'failed')"
        :elapsed="elapsed"
        :error="error"
        :running="running"
        :submitting="stage === 'submitting'"
        @cancel="cancel"
        @retry="onEditClick"
      />
      <ResultPanel
        v-else-if="isEditMode && stage === 'done' && result"
        :track="result"
        @again="resubmit"
        @retry-lrc="regenerateForLrc"
        @edit="editParams"
      />
      <div class="create__form">
        <EditForm ref="editForm" :mode="mode === 'repaint' ? 'repaint' : 'cover'" />
      </div>
      <GenerateButton :busy="busy" :label="editLabel" :busy-label="busyLabel" @click="onEditClick" />
    </div>

    <div v-show="isStemToolMode" class="create__body create__body--custom">
      <ProgressPanel
        v-if="isStemToolMode && (stage === 'submitting' || stage === 'generating' || stage === 'failed')"
        :elapsed="elapsed"
        :error="error"
        :running="running"
        :submitting="stage === 'submitting'"
        @cancel="cancel"
        @retry="onStemClick"
      />
      <ResultPanel
        v-else-if="isStemToolMode && stage === 'done' && result"
        :track="result"
        @again="resubmit"
        @retry-lrc="regenerateForLrc"
        @edit="editParams"
      />
      <div class="create__form">
        <StemToolForm ref="stemForm" :mode="mode === 'complete' ? 'complete' : 'lego'" />
      </div>
      <GenerateButton :busy="busy" :label="stemLabel" :busy-label="busyLabel" @click="onStemClick" />
    </div>

    <div v-show="isExtractMode" class="create__body create__body--custom">
      <div class="create__form">
        <ExtractForm ref="extractForm" @busy="extractBusy = $event" />
      </div>
      <GenerateButton :busy="buttonBusy" :label="extractLabel" busy-label="提交中…" @click="onExtractClick" />
    </div>
  </section>
</template>

<style scoped>
.create {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  padding: 24px var(--pad-panel-create) 4px;
  border-radius: var(--radius-panel);
  background: var(--surface);
  overflow: hidden;
}

/* 品牌行：左标识、右模型下拉；高度与分段控件一致，视觉上成为一条顶栏 */
.create__brand {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: none;
  height: var(--h-seg);
  padding: 0 2px;
  color: var(--text-1);
  font-size: var(--fs-16);
  font-weight: var(--fw-semibold);
  letter-spacing: -0.2px;
}

/* 顶部右侧：模型切换提示 + 模型下拉 */
.create__right {
  display: flex;
  align-items: center;
  gap: var(--gap-md);
  margin-left: auto;
}

/* 模型切换提示：不抢版面，只在切换那几秒出现 */
.create__warming {
  color: var(--text-4);
  font-size: var(--fs-11);
  font-weight: var(--fw-regular);
  letter-spacing: 0;
  white-space: nowrap;
}

.create__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-lg);
  height: var(--h-seg);
  flex: none;
  margin-top: 12px;
}

.create__modes {
  display: flex;
  align-items: center;
  gap: var(--gap-sm);
  min-width: 0;
}

.create__body {
  display: flex;
  flex-direction: column;
  gap: var(--gap-2xl);
  flex: 1;
  min-height: 0;
  margin-top: 24px;
}

.create__prompt {
  flex: 1 1 auto;
  min-height: 0;
}

/* 出现预览/进度/结果面板时，输入卡让位给下方内容 */
.create__prompt.is-compact {
  flex: 0 0 132px;
}

.create__panel {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  /* 面板贴边滚动时不裁掉圆角描边 */
  padding-right: 2px;
}

.create__body--custom {
  gap: var(--gap-3xl);
}

/* 提示文案（LLM 未配置 / base 未下载）：只在闲置态出现，不挤占结果区 */
.create__hint {
  flex: none;
  font-size: var(--fs-12);
  line-height: 1.7;
  color: var(--text-3);
}

.create__hint code {
  padding: 1px 4px;
  border-radius: 4px;
  background: var(--surface-2);
  color: var(--text-2);
  font-size: var(--fs-11);
}

.create__hint--error {
  color: var(--danger);
}

.create__hint-link {
  padding: 0 2px;
  color: var(--accent);
  font-size: var(--fs-12);
  text-decoration: underline;
  text-underline-offset: 2px;
}

.create__form {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding-right: var(--gap-xs);
}
</style>
