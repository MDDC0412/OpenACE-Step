/**
 * 页面设置 store：控制设置弹窗与配置读写（LLM 润色 / 图片模型）。
 *
 * 配置存在后端（页面改的值优先于 .env），保存后即时生效，不需要重启服务。
 */

import { ref } from 'vue'
import { defineStore } from 'pinia'

import { ApiError } from '@/api/client'
import {
  fetchSettings,
  saveSettings,
  testConnections,
  type SettingsPatch,
  type SettingsView,
  type TestResult,
} from '@/api/settings'

export const useSettingsStore = defineStore('settings', () => {
  const open = ref(false)
  const view = ref<SettingsView | null>(null)
  const loading = ref(false)
  const saving = ref(false)
  const testing = ref(false)
  const error = ref<string | null>(null)
  const testResult = ref<TestResult | null>(null)

  function openDialog(): void {
    open.value = true
    testResult.value = null
    error.value = null
    void load()
  }

  function closeDialog(): void {
    open.value = false
    testResult.value = null
    error.value = null
  }

  async function load(): Promise<void> {
    loading.value = true
    error.value = null
    try {
      view.value = await fetchSettings()
    } catch (err) {
      error.value = err instanceof ApiError ? err.message : '读取设置失败'
    } finally {
      loading.value = false
    }
  }

  async function save(patch: SettingsPatch): Promise<boolean> {
    saving.value = true
    error.value = null
    try {
      view.value = await saveSettings(patch)
      return true
    } catch (err) {
      error.value = err instanceof ApiError ? err.message : '保存失败'
      return false
    } finally {
      saving.value = false
    }
  }

  /** 测试连接；传 patch 时按页面上「当前输入值」测（不保存） */
  async function runTest(patch?: SettingsPatch): Promise<void> {
    testing.value = true
    testResult.value = null
    error.value = null
    try {
      testResult.value = await testConnections(patch)
    } catch (err) {
      error.value = err instanceof ApiError ? err.message : '测试失败'
    } finally {
      testing.value = false
    }
  }

  return { open, view, loading, saving, testing, error, testResult, openDialog, closeDialog, load, save, runTest }
})
