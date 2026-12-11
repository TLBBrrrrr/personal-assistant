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

/**
 * 事件类型 → 展示信息。
 * 后端 type 存英文枚举（experience/feeling/note/decision/milestone），
 * 这里同时保留中文别名，兼容早期用中文 type 写入的旧记录。
 */
type TypeInfo = { color: string; label: string }

const TYPE_INFO: Record<string, TypeInfo> = {
  experience: { color: 'bg-blue-500', label: '经历' },
  feeling: { color: 'bg-pink-500', label: '感受' },
  note: { color: 'bg-gray-500', label: '笔记' },
  decision: { color: 'bg-orange-500', label: '决定' },
  milestone: { color: 'bg-purple-500', label: '里程碑' },
  summary: { color: 'bg-teal-500', label: '总结' },
  // 中文别名（旧数据兼容）
  经历: { color: 'bg-blue-500', label: '经历' },
  感受: { color: 'bg-pink-500', label: '感受' },
  笔记: { color: 'bg-gray-500', label: '笔记' },
  决定: { color: 'bg-orange-500', label: '决定' },
  里程碑: { color: 'bg-purple-500', label: '里程碑' },
  总结: { color: 'bg-teal-500', label: '总结' },
  工作: { color: 'bg-blue-500', label: '工作' },
  运动: { color: 'bg-orange-500', label: '运动' },
  生活: { color: 'bg-green-500', label: '生活' },
  学习: { color: 'bg-purple-500', label: '学习' },
  阅读: { color: 'bg-purple-500', label: '阅读' },
  情绪: { color: 'bg-pink-500', label: '情绪' },
}

export function typeDot(type: string): string {
  return TYPE_INFO[type]?.color ?? 'bg-gray-400'
}

/** 事件类型的中文展示名，未知类型原样返回。 */
export function typeLabel(type: string): string {
  return TYPE_INFO[type]?.label ?? type
}
