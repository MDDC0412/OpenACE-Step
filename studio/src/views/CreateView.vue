<script setup lang="ts">
/**
 * CreateView —— 中间创作区。
 *
 * 排版只负责区域划分，状态机在 `composables/useCreateFlow.ts`：
 * 灵感：输入卡 →（润色预览 / 进度 / 结果）→ 生成按钮
 * 自定义：参数表单（可滚动）→ 生成按钮
 */

import { computed, ref } from 'vue'

import CustomForm from '@/components/create/CustomForm.vue'
import EditForm from '@/components/create/EditForm.vue'
import GenerateButton from '@/components/create/GenerateButton.vue'
import ModelSelect from '@/components/create/ModelSelect.vue'
import PolishPanel from '@/components/create/PolishPanel.vue'
import ProgressPanel from '@/components/create/ProgressPanel.vue'
import PromptBox from '@/components/create/PromptBox.vue'
import ResultPanel from '@/components/create/ResultPanel.vue'
import SegmentedTabs from '@/components/create/SegmentedTabs.vue'
import AppIcon from '@/components/ui/AppIcon.vue'
import { MODELS, useCreateFlow } from '@/composables/useCreateFlow'
import { useSettingsStore } from '@/stores/settings'
import { useUiStore } from '@/stores/ui'
import { CREATE_MODES, type CreateMode, type Track } from '@/types'

/** 页签文案与模式清单分开：清单只有一份（types.CREATE_MODES），这里只负责中文名 */
const MODE_LABELS: Record<CreateMode, string> = {
  inspiration: '灵感',
  custom: '自定义',
  cover: '翻唱',
  repaint: '重绘',
}

const MODES = CREATE_MODES.map((value) => ({ value, label: MODE_LABELS[value] }))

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
  editParams,
  cancel,
} = useCreateFlow()

const customForm = ref<InstanceType<typeof CustomForm> | null>(null)
const editForm = ref<InstanceType<typeof EditForm> | null>(null)
const settings = useSettingsStore()
const ui = useUiStore()

/** 翻唱/重绘共用同一套「高级编辑」区块，判断集中在这里 */
const isEditMode = computed(() => mode.value === 'cover' || mode.value === 'repaint')

/** 翻唱 / 重绘的主按钮文案：闲置态要写明这次要做什么 */
const editLabel = computed(() => {
  if (stage.value === 'done') return '再来一次'
  if (stage.value === 'failed') return '重试'
  if (busy.value) return busyLabel.value
  return mode.value === 'cover' ? '开始翻唱' : '开始重绘'
})

/** LLM 是否可用：设置弹窗里读到的最新值优先，其次开机时探测的 health */
const showLlmHint = computed(
  () => !hasPanel.value && (settings.view?.llm.ready ?? llmReady.value) === false,
)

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

/** 翻唱/重绘按钮：先过一遍表单的必填检查，再提交 */
function onEditClick(): void {
  const problem = editForm.value?.problem
  if (problem) {
    ui.notify(problem)
    return
  }
  void generate(editForm.value?.payload)
}
</script>

<template>
  <section class="create">
    <!-- 没有左侧导航栏了，品牌标识放在创作区顶部 -->
    <header class="create__brand">
      <AppIcon name="music" :size="20" />
      <span>ACE Music</span>
    </header>

    <div class="create__header">
      <SegmentedTabs :model-value="mode" :options="MODES" @update:model-value="setMode" />
      <ModelSelect v-model="model" :options="MODELS" />
    </div>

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
        @edit="editParams"
      />
      <div class="create__form">
        <EditForm ref="editForm" :mode="mode === 'repaint' ? 'repaint' : 'cover'" />
      </div>
      <GenerateButton :busy="busy" :label="editLabel" :busy-label="busyLabel" @click="onEditClick" />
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

/* 品牌（原左侧导航栏的内容，现在只剩标识本身） */
.create__brand {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: none;
  height: 34px;
  padding: 0 2px;
  color: var(--text-1);
  font-size: var(--fs-16);
  font-weight: var(--fw-semibold);
  letter-spacing: -0.2px;
}

.create__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-2xl);
  height: var(--h-seg);
  flex: none;
  margin-top: 12px;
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

/* LLM 未配置时的说明（只在闲置态出现，不挤占结果区） */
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
