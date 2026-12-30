export type Item = {
  checks: Record<string, boolean | null>
  issue: string
  repeat: number
  reported?: boolean
  peers?: Item[]
  passage?: number
  id: string
  variant: number
  pos: number
  key: string
  question: string
  reason: string
  model: string
  ok: boolean
  ms: number
  steps: number
  gold: string[]
  top: string[]
}
export type Job = {
  id: string
  set: string
  name: string
  title: string
  kind: string
  engine?: string
  state: string
  created: number
  labels: string[]
  metrics: (number | null)[][]
  done: number
  total: number
  phase: string
  failed: boolean
  repeats: number
  workers: number
  note?: string
  retriever?: string
  retrievers?: string[]
  indexing?: { ms: number; new_vectors: number }
}
export type Index = {
  jobs: Job[]
  sets: Record<string, { kind: string; name: string; n: number; examples: string[] }>
  health: { worker: boolean; redis: boolean; postgres: boolean }
}
export type Group = {
  prompt: string
  diagnosis: {
    counts: Record<string, { passed: number; total: number }>
    stability: Record<string, string[]> | null
    reported: number
    rounds: { round: number; passed: number; total: number }[]
    latency: { first: number; median: number; p95: number; rest: number | null }
  } | null
  items: Item[]
  ranking?: { passage?: number; mrr: number; ndcg: number; precision: number }
  search_ms?: number
}
export type Pair = {
  base: number
  pick: number
  improved: string[]
  regressed: string[]
  ties: number
  delta: number
  interval: number[] | null
  p_holm: number
}
export type Report = {
  job: Job
  groups: Group[]
  stats: { pairs: Pair[] } | null
}
export type Sample = {
  name: string
  model: string
  case: { question: string; value: unknown; id: string; sources?: string[] }
  result: {
    ok: boolean
    reason: string
    ms: number
    answer: string
    turns: unknown[]
    checks?: Record<string, boolean>
    budget?: number
    evidence: unknown
    sources: unknown[]
    trace: {
      tool: string
      input: unknown
      output: unknown
      ms?: number
      correct: boolean
      before: string
      after: string
    }[]
    retrieval?: {
      method: string
      ms: number
      chunks: number
      stages: {
        name: string
        ms: number
        ranking: { source: string; score: number; offset: number }[]
      }[]
    }
  }
  replay?: { matches: boolean; changes: number[] }
}
export const names = [
  '任务成功率',
  '工具准确率',
  '召回率 @2',
  '回答有据率',
  'P95 延迟',
  '单任务成本',
  '故障恢复率',
]
export const fmt = (x: number | null, m = 0) =>
  x == null
    ? '—'
    : m === 4
      ? Math.round(x) + ' ms'
      : m === 5
        ? '$' + x.toFixed(5)
        : +(100 * x).toFixed(1) + '%'
export const label = (s: string) =>
  s.replace('qwen2.5-7b-instruct', 'Qwen 2.5 7B').replace('qwen3-8b', 'Qwen 3 8B')
export const methods: Record<string, string> = {
  overlap: '字符重合',
  bm25: 'BM25',
  dense: 'Nomic',
  hybrid: '混合 RRF',
  rerank: '混合 + Qwen 重排',
}
export const busy = (j: Job) => ['running', 'queued', 'stopping'].includes(j.state)
export async function api<T>(path: string, data?: unknown, ticket?: string): Promise<T> {
  const r = await fetch(
    '/api/' + path,
    data
      ? {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            ...(ticket ? { 'Idempotency-Key': ticket } : {}),
          },
          body: JSON.stringify(data),
        }
      : {},
  )
  if (!r.ok) throw Error((await r.json().catch(() => null))?.error || '请求失败 · ' + r.status)
  return r.json()
}
export const err = (e: unknown) => (e instanceof Error ? e.message : '无法连接本机服务')
