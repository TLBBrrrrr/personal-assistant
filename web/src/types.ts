// 后端 /web/bootstrap 与 /web/chat 的前端类型镜像

export interface EventItem {
  id: string
  title: string
  content: string
  type: string
  tags: string[]
  mood: string | null
  importance: number
  occurred_at: string
  occurred_start: string | null
  occurred_end: string | null
  occurred_precision: 'minute' | 'day' | 'week' | 'month' | 'season' | 'year' | 'unknown'
}

export interface Recommendation {
  id: string
  icon: string
  tone: 'blue' | 'green' | 'orange' | 'purple' | 'pink'
  title: string
  text: string
  source: string
}

export interface MetricSummary {
  kind: string
  label: string
  value: string
  unit: string
  date: string
}

export interface BootstrapData {
  events: EventItem[]
  recommendations: Recommendation[]
  metrics: MetricSummary[]
  stats: {
    event_count: number
    metric_count: number
  }
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  created_at: string
  pending?: boolean
}

export interface ChatResult {
  reply: string
  session_id: string
  turn_count: number
  hook_notes: string[]
}

// ---------- 诗词模块 ----------
export interface Poem {
  id: string
  title: string
  author: string
  dynasty: string
  content: string
  translation?: string
  appreciation?: string
  tags: string[]
  favorited: boolean
}

export interface FeihuaLine {
  id: string
  title: string
  author: string
  dynasty: string
  lines: string[]
}

export interface PoetryMeta {
  authors: string[]
  dynasties: string[]
  total: number
}
