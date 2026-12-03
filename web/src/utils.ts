/**
 * 生成唯一 id。crypto.randomUUID 仅在安全上下文（HTTPS / localhost）可用，
 * 公网 HTTP 访问 IP 时不存在，故做降级：优先 randomUUID，否则用时间戳+随机数。
 */
export function uid(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

export function relativeTime(iso: string): string {
  const then = new Date(iso).getTime()
  if (Number.isNaN(then)) return ''
  const diff = Date.now() - then
  const min = Math.floor(diff / 60_000)
  if (min < 1) return '刚刚'
  if (min < 60) return `${min} 分钟前`
  const hour = Math.floor(min / 60)
  if (hour < 24) return `${hour} 小时前`
  const day = Math.floor(hour / 24)
  if (day === 1) return '昨天'
  if (day < 7) return `${day} 天前`
  return new Date(iso).toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' })
}

export function greeting(): string {
  const h = new Date().getHours()
  if (h < 6) return '夜深了'
  if (h < 12) return '早上好'
  if (h < 14) return '中午好'
  if (h < 18) return '下午好'
  return '晚上好'
}

export const typeColor: Record<string, string> = {
  工作: 'bg-blue-500',
  运动: 'bg-orange-500',
  生活: 'bg-green-500',
  学习: 'bg-purple-500',
  阅读: 'bg-purple-500',
  情绪: 'bg-pink-500',
}

export function typeDot(type: string): string {
  return typeColor[type] ?? 'bg-gray-400'
}
