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
import { CREATE_MODES, type CreateMode, type GeneratePayload, type ModelOption, type PolishResult, type Track } from '@/types'

export type FlowStage =
  | 'idle'
  | 'polishing'
  | 'preview'
  | 'submitting'
  | 'generating'
  | 'done'
  | 'failed'

/**
 * 模型下拉选项：`''` = 自动（按任务类型挑）。
 * 本机 6GB 只有 2B 的 turbo / base 两个模型，切换约 9 秒，见 `stores/models.ts`。
 */
export const MODELS: ModelOption[] = [
  { value: '', label: '自动（按任务）', available: true, hint: '生成用 turbo，分轨/加层用 base' },
  { value: 'acestep-v15-turbo', label: 'v1.5 Turbo', available: true, hint: '生成 / 翻唱 / 重绘 · 快' },
  { value: 'acestep-v15-base', label: 'v1.5 Base', available: true, hint: '分轨 / 加层 / 续写 · 慢' },
]

/** 默认时长（秒），与桥接层下限一致 */
const DEFAULT_DURATION = 30

/** LLM 返回的语言名 → 上游 vocal_language 代码（上游字段是枚举式短码） */
const LANGUAGE_CODES: Record<string, string> = {
  中文: 'zh',
  汉语: 'zh',
  chinese: 'zh',
  英文: 'en',
  english: 'en',
  日文: 'ja',
  日语: 'ja',
  japanese: 'ja',
  韩文: 'ko',
  韩语: 'ko',
  korean: 'ko',
  西班牙语: 'es',
  spanish: 'es',
}

function toLanguageCode(language: string | undefined): string {
  if (!language) return ''
  const key = language.trim().toLowerCase()
  return LANGUAGE_CODES[key] ?? LANGUAGE_CODES[language.trim()] ?? ''
}

export function useCreateFlow() {
  const library = useLibraryStore()
  const ui = useUiStore()

  const mode = ref<CreateMode>('inspiration')
  /** 模型选择：'' = 自动（桥接层按 task_type 决定用 turbo 还是 base） */
  const model = ref('')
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
  /** 当前这一轮的令牌：取消/重开时自增，用来丢弃过期的异步结果 */
  let runId = 0

  const busy = computed(
    () => stage.value === 'polishing' || stage.value === 'submitting' || stage.value === 'generating',
  )
  const running = computed(() => stage.value === 'generating' || stage.value === 'submitting')
  /** 润色中不显示下方面板（按钮自带「润色中…」状态），避免输入卡突然收缩 */
  const hasPanel = computed(() => stage.value !== 'idle' && stage.value !== 'polishing')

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
    // 上一次提交的参数必须一起清掉：否则切页签后「重试」会把另一个模式的任务重发一遍
    lastPayload = null
  }

  function setMode(value: string): void {
    // 白名单与页签清单同源（types.CREATE_MODES），不在这里另抄一份
    const next = (CREATE_MODES as readonly string[]).includes(value)
      ? (value as CreateMode)
      : 'inspiration'
    if (next === mode.value) return
    mode.value = next
    // 切页签不打断进行中的任务；空闲时清掉中间态（上一个页签的结果不属于新页签）
    if (!busy.value) reset()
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
      vocal_language: toLanguageCode(current.language),
    }
  }

  /** 第一步：把一句话润色成参数；LLM 不可用时降级为「直接用原话当 caption」 */
  async function runPolish(): Promise<void> {
    const text = prompt.value.trim()
    if (!text) {
      ui.notify('先写一句灵感描述')
      return
    }
    const myRun = ++runId
    stage.value = 'polishing'
    error.value = null
    try {
      const polished = await polishInspiration(text)
      if (myRun !== runId) return
      draft.value = polished
      polishedBy.value = polished.model
      stage.value = 'preview'
    } catch (err) {
      if (myRun !== runId) return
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
    const myRun = ++runId
    stage.value = 'submitting'
    error.value = null
    lastPayload = { ...payload, model: payload.model ?? model.value }
    try {
      const track = await submitGenerate(lastPayload)
      // 期间用户点了「取消」就别再推进状态
      if (myRun !== runId) return
      result.value = track
      library.upsert(track)
      stage.value = 'generating'
      startElapsed()
      unsubscribe = subscribeTrack(track.id, {
        onSnapshot: (snapshot) => {
          if (myRun !== runId) return
          result.value = snapshot
          library.upsert(snapshot)
        },
        onDone: (done) => {
          if (myRun !== runId) return
          detach()
          result.value = done
          library.upsert(done)
          stage.value = 'done'
          void library.refresh()
        },
        onError: (message) => {
          if (myRun !== runId) return
          detach()
          error.value = message
          stage.value = 'failed'
        },
      })
    } catch (err) {
      if (myRun !== runId) return
      error.value = err instanceof ApiError ? err.message : '提交失败'
      stage.value = 'failed'
    }
  }

  /**
   * 主按钮：灵感模式先润色再生成（两次点击）；自定义/翻唱/重绘直接提交表单参数。
   * `formPayload` 由 CustomForm / EditForm 的 expose 提供。
   */
  async function generate(formPayload?: GeneratePayload): Promise<void> {
    if (busy.value) return
    if (mode.value !== 'inspiration') {
      if (!formPayload || !formPayload.caption.trim()) {
        ui.notify('先写歌曲描述')
        return
      }
      if (stage.value === 'done') reset()
      await submit(formPayload)
      return
    }
    if (stage.value === 'preview') {
      const payload = payloadFromDraft()
      if (!payload) {
        ui.notify('描述不能为空')
        return
      }
      await submit(payload)
      return
    }
    // 失败后主按钮就是「重试」，与进度面板里的重试保持同一行为
    if (stage.value === 'failed') {
      await retry()
      return
    }
    if (stage.value === 'done') reset()
    await runPolish()
  }

  /** 重新润色（用当前提示词覆盖草稿） */
  async function repolish(): Promise<void> {
    if (busy.value) return
    draft.value = null
    polishedBy.value = null
    stage.value = 'idle'
    await runPolish()
  }

  /** 失败后重试：有上次提交就重提，只有润色失败过就重新润色 */
  async function retry(): Promise<void> {
    if (busy.value) return
    if (lastPayload) {
      await submit(lastPayload)
      return
    }
    if (draft.value) {
      const payload = payloadFromDraft()
      if (payload) {
        await submit(payload)
        return
      }
    }
    await runPolish()
  }

  /**
   * 结果区「再来一次」：用同一套参数重新生成（换新随机种子）。
   * 翻唱/重绘没有「润色草稿」，直接重发上一次的 payload 才是对的行为。
   */
  async function resubmit(): Promise<void> {
    if (busy.value) return
    if (mode.value !== 'inspiration' && lastPayload) {
      await submit(lastPayload)
      return
    }
    const payload = payloadFromDraft()
    if (!payload) {
      reset()
      return
    }
    await submit(payload)
  }

  /** 结果区「改参数」：回到润色预览（草稿仍在）；高级编辑模式的参数在表单里，直接回闲置态 */
  function editParams(): void {
    if (mode.value !== 'inspiration') {
      reset()
      return
    }
    if (draft.value) stage.value = 'preview'
    else reset()
  }

  /** 取消：作废本轮令牌 + 断开 SSE + 让桥接层丢弃该行（DELETE 会同时取消轮询） */
  async function cancel(): Promise<void> {
    // 先作废令牌：提交/润色请求即使在飞行中，回来后也不会再把状态推回 generating
    runId += 1
    const trackId = result.value?.id
    detach()
    lastPayload = null
    stage.value = 'idle'
    result.value = null
    error.value = null
    ui.notify('已取消生成')
    if (!trackId) return
    try {
      await apiDelete(`/api/tracks/${trackId}`)
    } catch {
      /* 任务可能已结束或已被删除，忽略 */
    }
    library.removeTrack(trackId)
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
