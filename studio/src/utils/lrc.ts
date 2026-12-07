/**
 * LRC 解析：把 `[mm:ss.xx]歌词` 变成按时间排序的行数组。
 *
 * 只做展示需要的部分：
 * - 支持一行多时间标签（`[00:01.00][00:03.00]歌词`）；
 * - 忽略元信息标签（`[ar:]` / `[ti:]` / `[offset:]` 等）；
 * - 忽略纯结构标签行（`[Verse]` / `[Chorus]` 不是唱词，滚起来会突兀）。
 */

export interface LyricLine {
  /** 秒 */
  time: number
  text: string
}

const TIME_TAG = /\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]/g
const META_TAG = /^\[(ar|ti|al|by|offset|length|re|ve|kana):/i
const STRUCTURE_TAG = /^\[[^\]]*\]$/

/** 解析 LRC 文本；没有可用行时返回空数组。 */
export function parseLrc(raw: string): LyricLine[] {
  const lines: LyricLine[] = []
  for (const rawLine of raw.split(/\r?\n/)) {
    const line = rawLine.trim()
    if (!line || META_TAG.test(line)) continue
    TIME_TAG.lastIndex = 0
    const times: number[] = []
    let cursor = 0
    let match: RegExpExecArray | null
    while ((match = TIME_TAG.exec(line)) !== null) {
      const minutes = Number(match[1])
      const seconds = Number(match[2])
      const fraction = match[3] ? Number(`0.${match[3]}`) : 0
      times.push(minutes * 60 + seconds + fraction)
      cursor = TIME_TAG.lastIndex
    }
    if (times.length === 0) continue
    const text = line.slice(cursor).trim()
    if (!text || STRUCTURE_TAG.test(text)) continue
    for (const time of times) lines.push({ time, text })
  }
  lines.sort((a, b) => a.time - b.time)
  return lines.filter(
    (line, index) =>
      index === 0 || line.time !== lines[index - 1].time || line.text !== lines[index - 1].text,
  )
}

/** 当前播放位置对应的行号（没有则返回 -1）。 */
export function activeLineIndex(lines: LyricLine[], position: number): number {
  if (lines.length === 0) return -1
  // 提前一点点切到下一句，听感上更接近「正在唱」
  const at = position + 0.15
  let low = 0
  let high = lines.length - 1
  let found = -1
  while (low <= high) {
    const mid = (low + high) >> 1
    if (lines[mid].time <= at) {
      found = mid
      low = mid + 1
    } else {
      high = mid - 1
    }
  }
  return found
}
