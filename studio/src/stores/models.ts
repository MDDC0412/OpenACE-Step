/**
 * 模型状态 store：谁已加载、正在切换哪个、有哪些模型可用。
 *
 * 「无感切换」的核心在这里：`ensure(model)` 会在用户**还没提交**时就把切换放后台，
 * 页面轮询 `/api/models` 直到切换完成，因此点「生成」时通常只需等推理本身。
 * 6GB 显存无法让两个模型同时常驻，所以切换（约 9 秒）是物理代价，只能被提前掉。
 */

import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { fetchModels, warmModel } from '@/api/models'
import type { ModelInfo, ModelsState } from '@/types'

const POLL_INTERVAL_MS = 1500
/** 切换失败的提示保留多久（避免一直挂在界面上） */
const ERROR_TTL_MS = 20_000

export const useModelsStore = defineStore('models', () => {
  const state = ref<ModelsState | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  /** 因为「别的模型正在切」而被推迟的目标：等当前切换结束后自动补上 */
  const pending = ref<string | null>(null)
  let timer: ReturnType<typeof setInterval> | null = null
  let errorAt = 0
  /** 防止轮询重叠：上一次 /api/models 还没回来就不再发 */
  let refreshing = false

  const models = computed<ModelInfo[]>(() => state.value?.models ?? [])
  const loaded = computed(() => state.value?.loaded ?? null)
  const warming = computed(() => state.value?.warming ?? null)

  /** 某个模型是否在本机有权重（没有就不该出现在下拉里） */
  function has(name: string): boolean {
    return models.value.some((item) => item.name === name)
  }

  function stopPolling(): void {
    if (timer !== null) {
      clearInterval(timer)
      timer = null
    }
  }

  function startPolling(): void {
    if (timer !== null) return
    timer = setInterval(() => {
      void refresh().then(() => {
        if (!warming.value) stopPolling()
      })
    }, POLL_INTERVAL_MS)
  }

  /** 读一次状态；顺带处理「排队中的预热目标」 */
  async function refresh(): Promise<void> {
    if (refreshing) return
    refreshing = true
    loading.value = true
    try {
      const next = await fetchModels()
      state.value = next
      if (next.last_error) {
        error.value = next.last_error
        errorAt = Date.now()
      } else if (error.value && Date.now() - errorAt > ERROR_TTL_MS) {
        error.value = null
      }
      // 切换结束后，把被推迟的目标补上（否则用户快速切页签时 base 永远不会被提前加载）
      if (!next.warming && pending.value) {
        if (next.loaded === pending.value) pending.value = null
        else void ensure(pending.value)
      }
    } catch (err) {
      error.value = err instanceof Error ? err.message : '读取模型状态失败'
      errorAt = Date.now()
    } finally {
      refreshing = false
      loading.value = false
    }
  }

  /**
   * 确保 `model` 已加载；需要时在后台开始切换并轮询进度。
   * 调用方可以「不等」它——它返回的是 Promise，但前端通常在事件里 void 掉。
   */
  async function ensure(model: string): Promise<void> {
    if (!model || !has(model)) return
    if (loaded.value === model && !warming.value) return
    if (warming.value === model) {
      startPolling()
      return
    }
    if (warming.value) {
      // 正在切别的模型：记下来，等它切完再补
      pending.value = model
      startPolling()
      return
    }
    try {
      const result = await warmModel(model)
      if (result.warming) {
        state.value = state.value ? { ...state.value, warming: result.warming } : state.value
        startPolling()
      }
    } catch (err) {
      error.value = err instanceof Error ? err.message : '切换模型失败'
      errorAt = Date.now()
    }
  }

  /** 初始化：读一次状态，并把 `model` 需要的切换提前开起来 */
  async function initialize(model: string): Promise<void> {
    await refresh()
    await ensure(model)
  }

  return {
    state, models, loaded, warming, loading, error, pending,
    has, refresh, ensure, initialize,
  }
})
