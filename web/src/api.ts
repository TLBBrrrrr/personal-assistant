import type { BootstrapData, ChatResult, FeihuaLine, Poem, PoetryMeta } from './types'
import { uid } from './utils'

const BASE = '/api'

/** 所有请求都带 Cookie（同源部署下凭证自动携带，显式声明更清晰）。 */
function request(path: string, init?: RequestInit): Promise<Response> {
  return fetch(`${BASE}${path}`, { credentials: 'include', ...init })
}

async function errorDetail(res: Response, fallback: string): Promise<string> {
  try {
    const data = await res.json()
    if (data?.detail) return typeof data.detail === 'string' ? data.detail : fallback
  } catch {
    /* ignore */
  }
  return fallback
}

export interface SessionInfo {
  authenticated: boolean
  username?: string
  is_owner?: boolean
}

/** 探测当前登录态。网络异常时返回未登录。 */
export async function checkSession(): Promise<SessionInfo> {
  try {
    const res = await request('/web/session')
    if (!res.ok) return { authenticated: false }
    return (await res.json()) as SessionInfo
  } catch {
    return { authenticated: false }
  }
}

/** 账号密码登录。凭证写入 httpOnly Cookie，由浏览器自动管理。 */
export async function login(username: string, password: string): Promise<void> {
  const res = await request('/web/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  if (!res.ok) {
    throw new Error(await errorDetail(res, '登录失败'))
  }
}

/** 注册新账号并自动登录，数据落到该用户独立目录。 */
export async function register(username: string, password: string): Promise<void> {
  const res = await request('/web/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  if (!res.ok) {
    throw new Error(await errorDetail(res, '注册失败'))
  }
}

/** 登出，清除服务端 Session 与 Cookie。 */
export async function logout(): Promise<void> {
  await request('/web/logout', { method: 'POST' })
}

/**
 * 拉取首页引导数据（事件档案 + 推荐 + 指标概览）。
 * 后端不可用时回退到 mock，便于独立预览 UI；401 时抛出以跳转登录。
 */
export async function fetchBootstrap(): Promise<BootstrapData> {
  try {
    const res = await request('/web/bootstrap')
    if (res.status === 401) throw new Error('未登录')
    if (!res.ok) throw new Error(`bootstrap ${res.status}`)
    return (await res.json()) as BootstrapData
  } catch (e) {
    if (e instanceof Error && e.message === '未登录') throw e
    return mockBootstrap()
  }
}

/** 对话。鉴权靠登录 Cookie，前端不接触任何密钥。 */
export async function sendChat(
  message: string,
  sessionId: string,
): Promise<ChatResult> {
  const res = await request('/web/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, session_id: sessionId }),
  })
  if (!res.ok) {
    throw new Error(await errorDetail(res, `请求失败（${res.status}）`))
  }
  return (await res.json()) as ChatResult
}

// ---------- 诗词模块 ----------
export async function poetryDaily(): Promise<Poem> {
  const res = await request('/web/poetry/daily')
  if (!res.ok) throw new Error(await errorDetail(res, '加载每日诗词失败'))
  return (await res.json()) as Poem
}

export async function poetrySearch(q: string, author: string, dynasty: string): Promise<Poem[]> {
  const params = new URLSearchParams({ q, author, dynasty })
  const res = await request(`/web/poetry/search?${params.toString()}`)
  if (!res.ok) throw new Error(await errorDetail(res, '检索失败'))
  return (await res.json()).items as Poem[]
}

export async function poetryFeihualing(char: string): Promise<FeihuaLine[]> {
  const res = await request(`/web/poetry/feihualing?char=${encodeURIComponent(char)}`)
  if (!res.ok) throw new Error(await errorDetail(res, '飞花令失败'))
  return (await res.json()).items as FeihuaLine[]
}

export async function poetryFavorites(): Promise<Poem[]> {
  const res = await request('/web/poetry/favorites')
  if (!res.ok) throw new Error(await errorDetail(res, '加载收藏失败'))
  return (await res.json()).items as Poem[]
}

export async function poetryMeta(): Promise<PoetryMeta> {
  const res = await request('/web/poetry/meta')
  if (!res.ok) throw new Error(await errorDetail(res, '加载筛选项失败'))
  return (await res.json()) as PoetryMeta
}

export async function poetryFavorite(id: string): Promise<void> {
  await request(`/web/poetry/${encodeURIComponent(id)}/favorite`, { method: 'POST' })
}

export async function poetryUnfavorite(id: string): Promise<void> {
  await request(`/web/poetry/${encodeURIComponent(id)}/favorite`, { method: 'DELETE' })
}

/** 编辑事件档案的部分字段。 */
export async function updateEvent(
  id: string,
  patch: { title?: string; content?: string; type?: string; tags?: string[]; occurred_at?: string },
): Promise<void> {
  const res = await request(`/web/events/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
  if (!res.ok) throw new Error(await errorDetail(res, `编辑失败（${res.status}）`))
}

/** 删除事件档案。 */
export async function deleteEvent(id: string): Promise<void> {
  const res = await request(`/web/events/${encodeURIComponent(id)}`, { method: 'DELETE' })
  if (!res.ok) throw new Error(await errorDetail(res, `删除失败（${res.status}）`))
}

// ---------- 佳明数据刷新 ----------
export interface GarminSyncStatus {
  running: boolean
  last_run_at: string | null
  last_summary: string
  last_error: string | null
  run_count: number
}

/** 触发一次后台佳明同步（立即返回，需轮询 syncStatus 等结果）。 */
export async function triggerGarminSync(): Promise<{ started: boolean; running: boolean }> {
  const res = await request('/web/garmin/sync', { method: 'POST' })
  if (!res.ok) throw new Error(await errorDetail(res, `触发同步失败（${res.status}）`))
  return res.json()
}

/** 查询最近一次同步状态。 */
export async function garminSyncStatus(): Promise<GarminSyncStatus> {
  const res = await request('/web/garmin/sync/status')
  if (!res.ok) throw new Error(await errorDetail(res, `查询同步状态失败（${res.status}）`))
  return res.json()
}

// ---------- Mock 回退数据（仅后端未启动时使用） ----------

function mockBootstrap(): BootstrapData {
  const now = Date.now()
  const iso = (offsetDays: number) =>
    new Date(now - offsetDays * 86_400_000).toISOString()
  return {
    events: [
      {
        id: 'm1',
        title: '完成季度方案评审',
        content: '把核心结论同步给了团队，下一步进入排期。',
        type: '工作',
        tags: ['工作', '评审'],
        mood: '充实',
        importance: 0.8,
        occurred_at: iso(0),
        occurred_start: iso(0),
        occurred_end: iso(0),
        occurred_precision: 'day',
      },
      {
        id: 'm2',
        title: '晨跑 8 公里',
        content: '沿江跑，配速比上次快了一点，状态不错。',
        type: '运动',
        tags: ['运动', '跑步'],
        mood: '愉快',
        importance: 0.6,
        occurred_at: iso(1),
        occurred_start: iso(1),
        occurred_end: iso(1),
        occurred_precision: 'day',
      },
      {
        id: 'm3',
        title: '读《深度工作》两章',
        content: '关于注意力残留的部分很有启发。',
        type: '生活',
        tags: ['阅读'],
        mood: null,
        importance: 0.5,
        occurred_at: iso(3),
        occurred_start: iso(3),
        occurred_end: iso(3),
        occurred_precision: 'day',
      },
    ],
    recommendations: [
      {
        id: 'r1',
        icon: 'moon',
        tone: 'purple',
        title: '昨晚睡眠偏少',
        text: '昨晚睡眠时长低于近期平均，今天适合安排轻度活动。',
        source: '睡眠数据',
      },
      {
        id: 'r2',
        icon: 'heart',
        tone: 'pink',
        title: 'HRV 保持稳定',
        text: '近一周 HRV 平稳，身体恢复状态良好。',
        source: 'HRV 数据',
      },
      {
        id: 'r3',
        icon: 'sparkles',
        tone: 'blue',
        title: '给今天的建议',
        text: '把方案评审的结论整理成三条待办，趁状态好推进。',
        source: '事件档案 + 指标',
      },
    ],
    metrics: [
      { kind: 'sleep', label: '睡眠', value: '7.2', unit: '小时', date: '昨天' },
      { kind: 'steps', label: '步数', value: '9,431', unit: '步', date: '今天' },
      { kind: 'rhr', label: '静息心率', value: '58', unit: 'bpm', date: '昨天' },
    ],
    stats: { event_count: 3, metric_count: 2422 },
  }
}

export function makeSessionId(): string {
  const key = 'assistant-session-id'
  let id = localStorage.getItem(key)
  if (!id) {
    id = `web-${uid()}`
    localStorage.setItem(key, id)
  }
  return id
}
