/**
 * 创作流程状态机（灵感 / 自定义 → 润色 → 提交 → SSE 进度 → 结果）。
 *
 * 抽成 composable 是为了让 CreateView 只负责排版：
 *   idle →（灵感）polishing → preview → submitting → generating → done / failed
 *   idle →（自定义）submitting → generating → done / failed
 * 桥接层进度只有「运行中/完成」两态（上游没有百分比），所以进度条用不定量动画 +
 * 已用时，避免假装有精确进度。
 */

import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import { apiDelete, ApiError } from '@/api/client'
import { subscribeTrack } from '@/api/events'
import { submitGenerate } from '@/api/generate'
import { fetchHealth } from '@/api/library'
import { isLlmUnavailable, polishInspiration } from '@/api/llm'
import { useLibraryStore } from '@/stores/library'
import { useUiStore } from '@/stores/ui'
import type { CreateMode, GeneratePayload, ModelOption, PolishResult, Track } from '@/types'

export type FlowStage =
  | 'idle'
  | 'polishing'
  | 'preview'
  | 'submitting'
  | 'generating'
  | 'done'
  | 'failed'

/** 本机 6GB 显存：只有 2B turbo 可用，XL 仅占位 */
export const MODELS: ModelOption[] = [
  { value: 'acestep-v15-turbo', label: 'ACE-Step v1.5 Turbo', available: true, hint: '2B · 本机可用（默认）' },
  { value: 'acestep-v15-xl', label: 'ACE-Step v1.5 XL', available: false, hint: '占位：本机 6GB 显存不可用' },
]

/** 默认时长（秒），与桥接层下限一致 */
const DEFAULT_DURATION = 30

export function useCreateFlow() {
  const library = useLibraryStore()
  const ui = useUiStore()

  const mode = ref<CreateMode>('inspiration')
  const model = ref(MODELS.find((item) => item.available)?.value ?? '')
  const prompt = ref('')
  const stage = ref<FlowStage>('idle')
  /** 润色草稿（可编辑后提交） */
  const draft = ref<PolishResult | null>(null)
  const polishedBy = ref<string | null>(null)
  const result = ref<Track | null>(null)
  const error = ref<string | null>(null)
  const elapsed = ref(0)
  /** LLM 是否已配置；null = 还没问到（桥接没启动时不提示） */
  const llmReady = ref<boolean | null>(null)

  let unsubscribe: (() => void) | null = null
  let elapsedTimer: ReturnType<typeof setInterval> | null = null
  let startedAt = 0
  let lastPayload: GeneratePayload | null = null

  const busy = computed(
    () => stage.value === 'polishing' || stage.value === 'submitting' || stage.value === 'generating',
  )
  const running = computed(() => stage.value === 'generating' || stage.value === 'submitting')
  const hasPanel = computed(() => stage.value !== 'idle')

  const buttonLabel = computed(() => {
    switch (stage.value) {
      case 'polishing':
        return '润色中…'
      case 'preview':
        return '开始生成'
      case 'submitting':
      case 'generating':
        return '生成中…'
      case 'done':
        return '再来一次'
      case 'failed':
        return '重试'
      default:
        return '生成'
    }
  })

  const busyLabel = computed(() =>
    stage.value === 'polishing' ? '润色中…' : stage.value === 'submitting' ? '提交中…' : '生成中…',
  )

  function stopElapsed(): void {
    if (elapsedTimer !== null) {
      clearInterval(elapsedTimer)
      elapsedTimer = null
    }
  }

  function startElapsed(): void {
    stopElapsed()
    startedAt = Date.now()
    elapsed.value = 0
    elapsedTimer = setInterval(() => {
      elapsed.value = Math.round((Date.now() - startedAt) / 1000)
    }, 1000)
  }

  function detach(): void {
    unsubscribe?.()
    unsubscribe = null
    stopElapsed()
  }

  /** 回到初始态（保留提示词，方便改一改再生成） */
  function reset(): void {
    detach()
    stage.value = 'idle'
    draft.value = null
    polishedBy.value = null
    result.value = null
    error.value = null
    elapsed.value = 0
  }

  function setMode(value: string): void {
    const next = value === 'custom' ? 'custom' : 'inspiration'
    if (next === mode.value) return
    mode.value = next
    // 切页签不打断进行中的任务，但清掉另一种模式的中间态
    if (!busy.value && stage.value !== 'done') reset()
  }

  /** 编辑润色草稿（PolishPanel 的 v-model） */
  function updateDraft(value: PolishResult): void {
    draft.value = value
  }

  function payloadFromDraft(): GeneratePayload | null {
    const current = draft.value
    if (!current || !current.caption.trim()) return null
    return {
      caption: current.caption.trim(),
      lyrics: current.lyrics,
      mode: 'inspiration',
      bpm: current.bpm,
      key_scale: current.key_scale,
      time_signature: current.time_signature,
      duration: current.duration || DEFAULT_DURATION,
      model: model.value,
    }
  }

  /** 第一步：把一句话润色成参数；LLM 不可用时降级为「直接用原话当 caption」 */
  async function runPolish(): Promise<void> {
    const text = prompt.value.trim()
    if (!text) {
      ui.notify('先写一句灵感描述')
      return
    }
    stage.value = 'polishing'
    error.value = null
    try {
      const polished = await polishInspiration(text)
      draft.value = polished
      polishedBy.value = polished.model
      stage.value = 'preview'
    } catch (err) {
      if (isLlmUnavailable(err)) {
        // 降级：不阻塞出歌，直接用用户原话作为描述
        draft.value = {
          caption: text,
          lyrics: '[instrumental]',
          bpm: null,
          key_scale: '',
          time_signature: '',
          duration: DEFAULT_DURATION,
          language: '',
          model: '',
        }
        polishedBy.value = null
        stage.value = 'preview'
        ui.notify('润色服务不可用，已用你的原话作为描述，可直接生成或手改')
        return
      }
      error.value = err instanceof ApiError ? err.message : '润色失败'
      stage.value = 'failed'
    }
  }

  /** 第二步：提交生成并订阅进度 */
  async function submit(payload: GeneratePayload): Promise<void> {
    stage.value = 'submitting'
    error.value = null
    lastPayload = payload
    try {
      const track = await submitGenerate(payload)
      result.value = track
      library.upsert(track)
      stage.value = 'generating'
      startElapsed()
      unsubscribe = subscribeTrack(track.id, {
        onSnapshot: (snapshot) => {
          result.value = snapshot
          library.upsert(snapshot)
        },
        onDone: (done) => {
          detach()
          result.value = done
          library.upsert(done)
          stage.value = 'done'
          void library.refresh()
        },
        onError: (message) => {
          detach()
          error.value = message
          stage.value = 'failed'
        },
      })
    } catch (err) {
      error.value = err instanceof ApiError ? err.message : '提交失败'
      stage.value = 'failed'
    }
  }

  /**
   * 主按钮：灵感模式先润色再生成（两次点击），自定义模式直接提交。
   * `customPayload` 由 CustomForm 的 expose 提供。
   */
  async function generate(customPayload?: GeneratePayload): Promise<void> {
    if (busy.value) return
    if (mode.value === 'custom') {
      if (!customPayload || !customPayload.caption.trim()) {
        ui.notify('先写歌曲描述')
        return
      }
      if (stage.value === 'done') reset()
      await submit(customPayload)
      return
    }
    if (stage.value === 'polishing' || stage.value === 'submitting') return
    if (stage.value === 'idle' || stage.value === 'done' || stage.value === 'failed') {
      if (stage.value !== 'idle') reset()
      await runPolish()
      return
    }
    if (stage.value === 'preview') {
      const payload = payloadFromDraft()
      if (!payload) {
        ui.notify('描述不能为空')
        return
      }
      await submit(payload)
    }
  }

  /** 重新润色（用当前提示词覆盖草稿） */
  async function repolish(): Promise<void> {
    if (busy.value) return
    draft.value = null
    polishedBy.value = null
    stage.value = 'idle'
    await runPolish()
  }

  /** 失败后重试上一次提交 */
  async function retry(): Promise<void> {
    if (!lastPayload || busy.value) return
    await submit(lastPayload)
  }

  /** 结果区「再来一次」：用当前草稿参数重新生成（换新随机种子） */
  async function resubmit(): Promise<void> {
    if (busy.value) return
    const payload = payloadFromDraft()
    if (!payload) {
      reset()
      return
    }
    await submit(payload)
  }

  /** 结果区「改参数」：回到润色预览（草稿仍在） */
  function editParams(): void {
    if (draft.value) stage.value = 'preview'
    else reset()
  }

  /** 取消：断开 SSE 并让桥接层丢弃该行（DELETE 会同时取消轮询） */
  async function cancel(): Promise<void> {
    const trackId = result.value?.id
    detach()
    if (trackId) {
      try {
        await apiDelete(`/api/tracks/${trackId}`)
      } catch {
        /* 任务可能已结束或已被删除，忽略 */
      }
      library.removeTrack(trackId)
    }
    stage.value = 'idle'
    result.value = null
    error.value = null
    ui.notify('已取消生成')
  }

  onBeforeUnmount(detach)

  // 探测 LLM 是否配置：未配置时在创作区给出明确提示（P3 验收项）
  onMounted(async () => {
    try {
      const health = await fetchHealth()
      llmReady.value = health.llm.configured
    } catch {
      llmReady.value = null
    }
  })

  return {
    llmReady,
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
    setMode,
    updateDraft,
    generate,
    repolish,
    retry,
    resubmit,
    editParams,
    cancel,
    reset,
  }
}
