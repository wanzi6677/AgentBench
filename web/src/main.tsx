import { useEffect, useState, useRef } from 'react'
import { createRoot } from 'react-dom/client'
import {
  PanelLeft,
  SquarePen,
  Search,
  ChartNoAxesCombined,
  Database,
  FlaskConical,
  Layers3,
  Route,
  Boxes,
  ChevronDown,
  ArrowUpRight,
  ArrowUp,
  RefreshCw,
  SlidersHorizontal,
  Activity,
  Coins,
  ClipboardList,
  FileChartColumn,
  Download,
  Plus,
  Folder,
  Settings2,
  BookOpen,
} from 'lucide-react'
import { api, busy, err, label, fmt, type Index, type Item } from './data'
import { Inspect, Detail, Layer } from './Inspector'
import './style.css'
import { mountAnalysis } from '../../app.js'
import analysisCss from '../../app.css?inline'
const nav = [
  '评测报告',
  '实验记录',
  '数据集',
  'RAG 对照',
  'MCP 履约',
  '模型与 Agent',
  '能力矩阵',
  '对比分析',
  '执行轨迹',
  '用量与成本',
  '指标说明',
]
const routes = [
  'report',
  'runs',
  'sets',
  'rag',
  'mcp',
  'models',
  'matrix',
  'overview',
  'trace',
  'cost',
  'book',
]
const icons = [
  FileChartColumn,
  FlaskConical,
  Database,
  Layers3,
  Route,
  Boxes,
  ChartNoAxesCombined,
  ClipboardList,
  Activity,
  Coins,
  BookOpen,
]
const params = new URLSearchParams(location.search)
const initialId = params.get('run') || ''
const initialPage = Math.max(
  0,
  routes.indexOf(params.get('view') || (initialId ? 'overview' : 'report')),
)
const advanced = (n: number) => n !== 0 && n !== 3 && n !== 4
function App() {
  const [index, update] = useState<Index>(),
    [error, fail] = useState(''),
    [menu, toggle] = useState(false),
    [page, show] = useState(initialPage),
    [job, inspect] = useState(initialId),
    [item, detail] = useState<Item>(),
    [search, find] = useState(''),
    [scope, range] = useState(''),
    [prompt, edit] = useState('')
  const host = useRef<HTMLDivElement>(null)
  const analysis = useRef<ReturnType<typeof mountAnalysis> | null>(null)
  function create(key: string) {
    toggle(false)
    analysis.current?.create(key, prompt).catch((e: unknown) => fail(err(e)))
  }
  useEffect(() => {
    const el = host.current!
    const root = el.shadowRoot || el.attachShadow({ mode: 'open' })
    root.innerHTML =
      '<style>' +
      analysisCss +
      '</style><div id="page" hidden></div><dialog id="modal"></dialog><div id="toast" hidden></div>'
    analysis.current = mountAnalysis(
      root,
      (name: string, id?: string) => {
        show(routes.indexOf(name))
        if (id) inspect(id)
      },
      refresh,
    )
    if (advanced(initialPage)) go(initialPage, initialId)
    return () => analysis.current?.destroy()
  }, [])
  useEffect(() => {
    const url = new URL(location.href)
    url.searchParams.set('view', routes[page])
    if (job) url.searchParams.set('run', job)
    else url.searchParams.delete('run')
    history.replaceState(null, '', url)
  }, [page, job])
  const active = index?.jobs.some(busy),
    health = index?.health
  async function refresh() {
    try {
      update(await api<Index>('console'))
      fail('')
    } catch (e) {
      fail(err(e))
    }
  }
  useEffect(() => {
    refresh()
  }, [])
  useEffect(() => {
    if (active) {
      const handle = setInterval(refresh, 3500)
      return () => clearInterval(handle)
    }
  }, [active])
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (item) detail(undefined)
        else toggle(false)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [item])

  function go(n: number, id?: string) {
    if (advanced(n))
      analysis.current?.visit(routes[n], id || current?.id).catch((e: unknown) => fail(err(e)))
    else analysis.current?.hide()
    show(n)
    toggle(false)
    fail('')
    document.querySelector('main')?.scrollTo(0, 0)
  }
  function open(id: string) {
    inspect(id)
    range('')
    go(0)
  }
  const jobs =
    index?.jobs.filter((j) =>
      page === 3 ? j.kind === 'rag' : page === 4 ? j.set === 'fulfill' : true,
    ) || []
  const current = index?.jobs.find((j) => j.id === job) || index?.jobs[0]
  const selected = scope || (current && index?.sets[current.set] ? current.set : 'tools')
  const recent =
    index?.jobs.filter((j) =>
      (j.name + j.title + j.labels.join()).toLowerCase().includes(search.toLowerCase()),
    ) || []
  return (
    <div className={'shell ' + (menu ? 'opened' : '')}>
      {menu && <div className="scrim" onClick={() => toggle(false)} />}
      <aside>
        <div className="brand">
          Agent Bench
          <button
            title="搜索实验"
            aria-label="搜索实验"
            onClick={() => document.getElementById('lookup')?.focus()}
          >
            <Search />
          </button>
        </div>
        <nav>
          <button
            disabled={!index}
            onClick={() => {
              toggle(false)
              create(page === 3 ? 'rag' : page === 4 ? 'fulfill' : selected)
            }}
          >
            <SquarePen />
            新建评测
          </button>
          {[0, 1, 6, 7, 8, 9, 2, 5, 3, 4].map((i) => {
            const Icon = icons[i]
            return (
              <button key={i} className={page === i ? 'active' : ''} onClick={() => go(i)}>
                <Icon />
                {nav[i]}
              </button>
            )
          })}
        </nav>
        <div className="recent">
          <Folder />
          最近实验
        </div>
        <label className="lookup">
          <Search />
          <input
            id="lookup"
            type="search"
            placeholder="搜索实验或模型"
            value={search}
            onChange={(e) => find(e.target.value)}
          />
        </label>
        <div className="history">
          {recent.map((j) => (
            <button
              key={j.id}
              title={j.name + ' · ' + j.labels.map(label).join(' / ')}
              className={!page && j.id === current?.id ? 'active' : ''}
              onClick={() => open(j.id)}
            >
              <span>{j.name}</span>
              {busy(j) && <i />}
            </button>
          ))}
          {!recent.length && <small>{search ? '找不到匹配的实验' : '暂无实验'}</small>}
        </div>
        <button className="user" onClick={() => go(10)}>
          <i>AB</i>指标说明
          <BookOpen />
        </button>
      </aside>
      <main>
        <header>
          <button aria-label="切换侧栏" onClick={() => toggle(!menu)}>
            <PanelLeft />
          </button>
          {!page && current ? (
            <button className="title" onClick={() => go(1)}>
              <b>{current.name}</b>
              <ChevronDown />
            </button>
          ) : (
            <b>{nav[page]}</b>
          )}
          <button
            className="status"
            title="刷新工作空间"
            onClick={() => {
              refresh()
              if (advanced(page)) go(page)
            }}
          >
            <i className={health?.worker && (!health.postgres || health.redis) ? 'online' : ''} />
            {!health
              ? '连接中'
              : !health.postgres
                ? '本地文件模式'
                : health.worker && health.redis
                  ? '本地服务在线'
                  : '服务部分离线'}
          </button>
          {!page && current ? (
            <>
              <a
                aria-label="下载实验 JSON"
                title="下载实验 JSON"
                download={current.id + '.json'}
                href={'/api/run/' + current.id}
              >
                <Download />
              </a>
              <button title="对比分析" aria-label="打开对比分析" onClick={() => go(7)}>
                <SlidersHorizontal />
              </button>
            </>
          ) : (
            <button
              disabled={!index}
              onClick={() => create(page === 3 ? 'rag' : page === 4 ? 'fulfill' : selected)}
            >
              <Plus />
              新建评测
            </button>
          )}
        </header>
        {error && (
          <div className="error" role="alert">
            {error} <button onClick={refresh}>重试</button>
          </div>
        )}
        <div ref={host} className="analysisRoot" />
        {!page ? (
          <div className="document">
            <section className="report">
              {current ? (
                <Inspect
                  key={current.id}
                  id={current.id}
                  revision={current.done + current.state}
                  analyze={() => go(7)}
                  variant={0}
                  open={detail}
                  retest={(keys) =>
                    analysis.current?.retest(current.id, keys).catch((e: unknown) => fail(err(e)))
                  }
                />
              ) : (
                <h2>{index ? '创建第一场评测' : '正在加载实验…'}</h2>
              )}
            </section>
            {index && (
              <div className="composerDock">
                <div className="composer">
                  <textarea
                    value={prompt}
                    onChange={(e) => edit(e.target.value)}
                    aria-label="附加提示词"
                    placeholder="为下一次评测添加提示词（可选）"
                    maxLength={1200}
                  />
                  <div className="controls">
                    <button title="新建评测" aria-label="新建评测" onClick={() => create(selected)}>
                      <Plus />
                    </button>
                    <label>
                      <Database />
                      <select
                        aria-label="评测题集"
                        value={selected}
                        onChange={(e) => range(e.target.value)}
                      >
                        {Object.entries(index.sets).map(([k, v]) => (
                          <option key={k} value={k}>
                            {v.name} · {v.n} 题
                          </option>
                        ))}
                      </select>
                      <ChevronDown />
                    </label>
                    <button className="config" onClick={() => create(selected)}>
                      <Settings2 />
                      配置模型
                    </button>
                    <button
                      className="send"
                      title="检查评测配置"
                      aria-label="检查评测配置"
                      onClick={() => create(selected)}
                    >
                      <ArrowUp />
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        ) : advanced(page) ? null : (
          <section className="work">
            <div className="between">
              <h1>{nav[page]}</h1>
              <button className="chip" onClick={refresh}>
                <RefreshCw />
                刷新
              </button>
            </div>
            <>
              <p>
                {page === 3
                  ? '在同一份标注上比较召回、排序与回答，点击实验查看逐题证据。'
                  : page === 4
                    ? '核对独立 MCP 环境中的审批、库存、故障与最终状态。'
                    : '查看本地队列、历史实验与七项核心指标。'}
              </p>
              {jobs.map((j) => (
                <div className="run" key={j.id}>
                  <button onClick={() => open(j.id)}>
                    <div>
                      <b>{j.name}</b>
                      <small>
                        {j.title} · {new Date(j.created * 1000).toLocaleDateString()} · {j.done}/
                        {j.total}
                      </small>
                    </div>
                    <div>
                      <span>
                        {busy(j)
                          ? j.phase
                          : j.failed
                            ? '含请求异常'
                            : j.state === 'done'
                              ? '成功率 ' + j.metrics.map((m) => fmt(m[0])).join(' / ')
                              : j.state}
                      </span>
                      <small>{[...new Set(j.labels.map(label))].join(' · ')}</small>
                    </div>
                    <ArrowUpRight />
                  </button>
                  {j.engine === 'postgres' && ['stopped', 'error'].includes(j.state) && (
                    <button
                      className="chip"
                      onClick={() => {
                        if (confirm('将从已保存的检查点继续。未保存的调用可能重试并计费，确认继续？'))
                          api('resume', { id: j.id })
                            .then(refresh)
                            .catch((e) => fail(err(e)))
                      }}
                    >
                      继续
                    </button>
                  )}
                  {busy(j) && (
                    <button
                      className="chip"
                      onClick={() =>
                        api('stop', { id: j.id })
                          .then(refresh)
                          .catch((e) => fail(err(e)))
                      }
                    >
                      停止
                    </button>
                  )}
                </div>
              ))}
              {!jobs.length && <p>暂无实验，点击右上方新建。</p>}
            </>
          </section>
        )}
      </main>
      {item && (
        <Layer title="样本详情" close={() => detail(undefined)}>
          <Detail item={item} />
        </Layer>
      )}
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
