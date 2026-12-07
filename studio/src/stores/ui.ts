/**
 * 全局轻提示 store。
 *
 * P2 里未被实现的入口（探索 / MCP / 开发者 / 升级 / 上传 …）统一调用
 * `notify('暂未开放')` 给出反馈，避免点了没反应。P3 起可换成更完整的通知中心。
 */

import { ref } from 'vue'
import { defineStore } from 'pinia'

const TOAST_MS = 2000

export const useUiStore = defineStore('ui', () => {
  const message = ref('')
  const visible = ref(false)
  let timer: ReturnType<typeof setTimeout> | null = null

  /** 弹出一条轻提示，2 秒后自动消失 */
  function notify(text: string): void {
    message.value = text
    visible.value = true
    if (timer !== null) clearTimeout(timer)
    timer = setTimeout(() => {
      visible.value = false
      timer = null
    }, TOAST_MS)
  }

  return { message, visible, notify }
})
