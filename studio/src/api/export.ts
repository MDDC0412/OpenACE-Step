/**
 * 导出接口地址构造。
 *
 * 后端直接把选中项打成一个 zip（音频 / 歌曲信息 / 可复现参数 / LRC），
 * 前端只需要拼好查询串再触发下载，不用自己处理二进制。
 */

import type { ExportOptions } from '@/types'

/** 默认勾选：音频 + 歌曲信息 + 歌词时间轴（参数文件是给复现用的，默认不勾） */
export const DEFAULT_EXPORT_OPTIONS: ExportOptions = {
  audio: true,
  info: true,
  params: false,
  lrc: true,
}

function query(options: ExportOptions): string {
  const params = new URLSearchParams({
    audio: options.audio ? '1' : '0',
    info: options.info ? '1' : '0',
    params: options.params ? '1' : '0',
    lrc: options.lrc ? '1' : '0',
  })
  return params.toString()
}

/** 单曲导出地址 */
export function trackExportUrl(trackId: string, options: ExportOptions): string {
  return `/api/tracks/${trackId}/export?${query(options)}`
}

/** 分轨组导出地址（一组所有音轨打进同一个 zip） */
export function groupExportUrl(groupId: string, options: ExportOptions): string {
  return `/api/groups/${groupId}/export?${query(options)}`
}

/** 只下载 LRC 纯文本（浏览器会直接显示/下载） */
export function lrcUrl(trackId: string): string {
  return `/api/tracks/${trackId}/lrc`
}
