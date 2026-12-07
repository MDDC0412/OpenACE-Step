/**
 * 作品库列表的分组：同一 `group_id` 的分轨结果折叠成一条「分轨结果」。
 *
 * 纯函数，方便单测与复用；顺序保持「哪条先出现在列表里，哪组就先出现」。
 */

import type { Track } from '@/types'

export type LibraryEntry =
  | { kind: 'track'; key: string; track: Track }
  | { kind: 'stemGroup'; key: string; tracks: Track[] }

/** 把作品列表折叠成「单曲 + 分轨组」交错的有序条目 */
export function groupTracks(tracks: Track[]): LibraryEntry[] {
  const entries: LibraryEntry[] = []
  const seenGroups = new Set<string>()
  for (const track of tracks) {
    const groupId = track.group_id
    if (!groupId) {
      entries.push({ kind: 'track', key: track.id, track })
      continue
    }
    if (seenGroups.has(groupId)) continue
    seenGroups.add(groupId)
    entries.push({
      kind: 'stemGroup',
      key: `group:${groupId}`,
      tracks: tracks.filter((item) => item.group_id === groupId),
    })
  }
  return entries
}
