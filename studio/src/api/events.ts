/**
 * 进度订阅：`GET /api/tracks/{id}/events` 的 SSE 封装。
 *
 * 事件协议（桥接层 routes_events.py）：
 *   snapshot → { type:'snapshot', track }
 *   progress → { type:'progress', status:'running' }
 *   status   → { type:'status', status:'running' }
 *   done     → { type:'done', track }（终态，随后 close）
 *   error    → { type:'error', message }
 *   close    → 流结束
 */

import { toTrack, type RawTrack } from '@/api/mappers'
import type { Track } from '@/types'

interface ServerEvent {
  type: 'snapshot' | 'progress' | 'status' | 'done' | 'error' | 'close'
  track?: RawTrack
  status?: string
  message?: string
}

export interface TrackEventHandlers {
  /** 首次连上时的快照（含当前状态） */
  onSnapshot?: (track: Track) => void
  /** 仍在生成中（高频，只用于更新「已用时」这类展示） */
  onProgress?: () => void
  /** 生成完成 */
  onDone?: (track: Track) => void
  /** 任务失败或连接异常 */
  onError?: (message: string) => void
  /** 流结束（无论成败） */
  onClose?: () => void
}

/** 订阅某作品进度，返回取消订阅函数 */
export function subscribeTrack(trackId: string, handlers: TrackEventHandlers): () => void {
  const source = new EventSource(`/api/tracks/${trackId}/events`)
  let finished = false
  let reportedError = false

  const finish = (): void => {
    if (finished) return
    finished = true
    source.close()
    handlers.onClose?.()
  }

  /** 快照或 done 里若已是终态，直接收尾（服务端对已完成任务只发 snapshot + close） */
  const settleIfTerminal = (track: Track): boolean => {
    if (track.status === 'succeeded') {
      handlers.onDone?.(track)
      finish()
      return true
    }
    if (track.status === 'failed') {
      reportedError = true
      handlers.onError?.(track.error || '生成失败')
      finish()
      return true
    }
    return false
  }

  source.onmessage = (message: MessageEvent<string>) => {
    let event: ServerEvent
    try {
      event = JSON.parse(message.data) as ServerEvent
    } catch {
      return
    }
    switch (event.type) {
      case 'snapshot': {
        if (!event.track) break
        const snapshot = toTrack(event.track)
        if (settleIfTerminal(snapshot)) break
        handlers.onSnapshot?.(snapshot)
        break
      }
      case 'progress':
      case 'status':
        handlers.onProgress?.()
        break
      case 'done':
        if (event.track) handlers.onDone?.(toTrack(event.track))
        finish()
        break
      case 'error':
        reportedError = true
        handlers.onError?.(event.message ?? '生成失败')
        // 服务端正常情况下会补 close；这里主动收尾，避免漏发 close 时 EventSource 自动重连后反复订阅
        finish()
        break
      case 'close':
        finish()
        break
      default:
        break
    }
  }

  source.onerror = () => {
    // 浏览器会自动重连；只有从未收到任何事件或已终态时才提示，避免刷屏
    if (finished) return
    if (!reportedError && source.readyState === EventSource.CLOSED) {
      reportedError = true
      handlers.onError?.('进度连接已断开，可刷新作品库查看结果')
      finish()
    }
  }

  return finish
}
