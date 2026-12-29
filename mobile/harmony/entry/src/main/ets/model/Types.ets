// 后端 /web/bootstrap 与 /web/chat 的 ArkTS 数据模型镜像（对照 web/src/types.ts）

export interface EventItem {
  id: string;
  title: string;
  content: string;
  type: string;
  tags: string[];
  mood: string | null;
  importance: number;
  occurred_at: string;
  occurred_start: string | null;
  occurred_end: string | null;
  occurred_precision: string;
}

export interface Recommendation {
  id: string;
  icon: string;
  tone: string;
  title: string;
  text: string;
  source: string;
}

export interface MetricSummary {
  kind: string;
  label: string;
  value: string;
  unit: string;
  date: string;
}

export interface BootstrapStats {
  event_count: number;
  metric_count: number;
}

export interface BootstrapData {
  events: EventItem[];
  recommendations: Recommendation[];
  metrics: MetricSummary[];
  stats: BootstrapStats;
}

export interface ChatResult {
  reply: string;
  session_id: string;
  turn_count: number;
  hook_notes: string[];
}

export interface SessionState {
  authenticated: boolean;
  username?: string;
  is_owner?: boolean;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  created_at: string;
}

// ---------- 诗词模块 ----------
export interface Poem {
  id: string;
  title: string;
  author: string;
  dynasty: string;
  content: string;
  translation: string;
  appreciation: string;
  tags: string[];
  favorited: boolean;
}

export interface FeihuaLine {
  id: string;
  title: string;
  author: string;
  dynasty: string;
  lines: string[];
}

export interface PoetryMeta {
  authors: string[];
  dynasties: string[];
  total: number;
}

// ---------- 佳明同步 ----------
export interface GarminSyncStatus {
  running: boolean;
  last_run_at: string | null;
  last_summary: string;
  last_error: string | null;
  run_count: number;
}
