/**
 * 全局轻提示 store。
 *
 * 用于「操作成功 / 失败 / 暂不支持」这类一次性反馈（例如封面生成失败、删除结果）。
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
