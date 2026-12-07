/**
 * 时长格式化工具。
 */

/** 把秒数格式化为 m:ss（超过 1 小时为 h:mm:ss）；空值/非法值按 0 处理。 */
export function formatDuration(seconds: number | null | undefined): string {
  const value = Number(seconds)
  const total = Number.isFinite(value) ? Math.max(0, Math.floor(value)) : 0
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  const pad = (n: number) => String(n).padStart(2, '0')
  return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`
}
