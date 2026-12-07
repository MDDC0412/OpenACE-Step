/**
 * 歌词接口：`GET /api/tracks/{id}/lrc` 返回 LRC 纯文本。
 *
 * 没有歌词时间轴时后端返回 404（纯器乐、或这次没对齐出来），调用方按「没有」处理。
 */

import { apiGetText } from '@/api/client'

/** 拉取一首歌的 LRC 文本 */
export function fetchLyrics(trackId: string): Promise<string> {
  return apiGetText(`/api/tracks/${trackId}/lrc`)
}
