/**
 * 时长格式化工具。
 */

/** 把秒数格式化为 m:ss（超过 1 小时为 h:mm:ss）。 */
export function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds))
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  const pad = (n: number) => String(n).padStart(2, '0')
  return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`
}

/** 把毫秒时间戳格式化成「今天 / 昨天 / M月D日」。 */
export function formatRelativeDay(timestamp: number, now: number = Date.now()): string {
  const target = new Date(timestamp)
  const today = new Date(now)
  const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const diffDays = Math.round((startOfDay(today) - startOfDay(target)) / 86_400_000)
  if (diffDays <= 0) return '今天'
  if (diffDays === 1) return '昨天'
  return `${target.getMonth() + 1}月${target.getDate()}日`
}
