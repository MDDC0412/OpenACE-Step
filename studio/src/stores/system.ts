/**
 * 本机环境信息 store：缓存 `/api/health` 里的显卡信息。
 *
 * 界面文案不再写死「6GB 显存」——真实显存由桥接层用 nvidia-smi 读出（不初始化 CUDA），
 * 换机器时文案自动跟着变；读不到时退回中性说法，不编造硬件参数。
 */

import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { fetchHealth } from '@/api/library'
import type { GpuInfo } from '@/types'

export const useSystemStore = defineStore('system', () => {
  const gpu = ref<GpuInfo | null>(null)
  const loaded = ref(false)
  let pending: Promise<void> | null = null

  /** 只拉一次（页面生命周期内不变）；失败也标记已尝试，避免反复请求 */
  async function ensure(): Promise<void> {
    if (loaded.value) return
    if (pending) return pending
    pending = (async () => {
      try {
        const health = await fetchHealth()
        gpu.value = health.gpu ?? null
      } catch {
        gpu.value = null
      } finally {
        loaded.value = true
        pending = null
      }
    })()
    return pending
  }

  /** 形如「NVIDIA GeForce RTX 3060 Laptop GPU · 6GB」；读不到时给中性文案 */
  const gpuLabel = computed(() => {
    const info = gpu.value
    if (!info?.available || !info.name) return '本机显卡'
    const memory = info.memory_gb ? ` · ${info.memory_gb}GB` : ''
    return `${info.name}${memory}`
  })

  /** 显存容量文案（只在真读到数值时使用） */
  const vramLabel = computed(() => {
    const memory = gpu.value?.memory_gb
    return memory ? `${memory}GB 显存` : '当前显存'
  })

  return { gpu, loaded, ensure, gpuLabel, vramLabel }
})
