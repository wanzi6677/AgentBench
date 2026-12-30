import { useState } from 'react'
import { Download, ChevronRight } from 'lucide-react'
import { type Report, type Item, fmt } from './data'
import { Samples } from './Results'

const ms = (n: number | null) => fmt(n, 4)
const pp = (n: number) => (n > 0 ? '+' : '') + (100 * n).toFixed(1)
export const letter = (i: number) => String.fromCharCode(65 + i)

export function Diagnostics({
  report,
  v,
  open,
  retest,
}: {
  report: Report
  v: number
  open: (x: Item) => void
  retest: (keys: string[]) => void
}) {
  const [scope, select] = useState(''),
    [q, type] = useState(''),
    [round, pick] = useState(0)
  const { groups, job, stats } = report
  const { items, diagnosis: d, prompt } = groups[v]
  if (!d) return <p>该组暂时没有执行记录。</p>
  const pair = stats?.pairs.find((p) => p.base === 0 && p.pick === (v || 1))
  const issues = new Map<string, number>()
  for (const x of items)
    if (!x.ok || x.issue === '自报轨迹冲突') issues.set(x.issue, (issues.get(x.issue) ?? 0) + 1)
  const outcomes = {
    ...d.stability,
    ...(pair ? { 较基线改善: pair.improved, 较基线退步: pair.regressed } : {}),
  } as Record<string, string[]>
  const keys = new Set(outcomes[scope])
  const needle = q.trim().toLowerCase()
  const matches = items.filter(
    (x) =>
      (!round || x.repeat === round) &&
      (!scope ||
        (scope === '仅失败'
          ? !x.ok
          : scope.startsWith('未通过 · ')
            ? x.checks[scope.slice(6)] === false
            : scope in outcomes
              ? keys.has(x.key)
              : x.issue === scope)) &&
      (x.key + x.question + x.reason + x.issue).toLowerCase().includes(needle),
  )
  const selected = [...new Set(matches.map((x) => x.key))]
  const recovered = d.counts['报错后取值']
  function toggle(s: string) {
    select(s === scope ? '' : s)
  }
  function tag(s: string, n: number, unit: string) {
    return (
      <button key={s} disabled={!n} aria-pressed={scope === s} onClick={() => toggle(s)}>
        {s}{' '}
        <b>
          {n}
          {unit}
        </b>
      </button>
    )
  }
  function drill(x: Item) {
    open({ ...x, peers: groups.flatMap((g) => g.items.filter((y) => y.key === x.key)) })
  }
  return (
    <>
      <section className="diagnostic">
        <div className="between">
          <h3>分项诊断 · {letter(v)} 组</h3>
          <a download={'diagnostics-' + job.id + '.json'} href={'/api/inspect/' + job.id}>
            <Download />
            导出诊断
          </a>
        </div>
        <div className="checkGrid">
          {Object.entries(d.counts).map(([s, { passed, total }]) => {
            const filter = '未通过 · ' + s
            return (
              <button
                key={s}
                aria-pressed={scope === filter}
                disabled={passed === total}
                onClick={() => toggle(filter)}
                title={passed === total ? '该项全部通过' : '筛选未通过此项的样本'}
              >
                <span>{s}</span>
                <strong>
                  {passed}
                  <small> / {total}</small>
                </strong>
                <span className="meter">
                  <i style={{ width: (100 * passed) / total + '%' }} />
                </span>
              </button>
            )
          })}
        </div>
        {d.reported > 0 && (
          <p>含 {d.reported} 条外部自报记录。快照校验只核对返回内容与故障顺序，无法证明实际调用。</p>
        )}
        {recovered && (
          <p>
            工具报错的 {recovered.total} 次任务中，{recovered.passed} 次随后取回正确值，
            {items.filter((x) => x.checks['报错后取值'] != null && x.ok).length} 次最终严格通过。
          </p>
        )}
        {!stats && <p>实验未完整结束或含异常，仅展示已有记录，不做组间检验和跨轮归纳。</p>}
        <small>各项独立计数。点击未满分的项目筛选失败记录，诊断不改变严格评分。</small>
        {issues.size > 0 && (
          <div className="focusTags">{[...issues].map(([name, n]) => tag(name, n, ' 次'))}</div>
        )}
        {pair && (
          <div className="pairRead">
            <div className="between">
              <b>{letter(pair.pick)} 组相对 A 组 · 严格通过率</b>
              <strong>{pp(pair.delta)} 个百分点</strong>
            </div>
            <div className="focusTags">
              {tag('较基线改善', pair.improved.length, ' 题')}
              {tag('较基线退步', pair.regressed.length, ' 题')}
              <small>持平 {pair.ties} 题</small>
            </div>
            <small>
              按题配对{job.repeats > 1 ? '，先合并各轮通过率' : ''} ·{' '}
              {job.repeats > 1 ? '双侧符号检验' : '精确 McNemar'} · Holm 校正 p{' '}
              {pair.p_holm < 0.0001 ? '< 0.0001' : '= ' + pair.p_holm.toFixed(4)}
              {pair.interval
                ? ' · 差值 95% 区间 ' + pair.interval.map(pp).join(' 至 ') + ' 个百分点'
                : ' · 样本变异不足，未估算区间'}
            </small>
          </div>
        )}
        {d.stability && (
          <div className="roundRead">
            <b>跨轮稳定性</b>
            <div className="focusTags">
              {Object.entries(d.stability).map(([key, ids]) => tag(key, ids.length, ' 题'))}
            </div>
            <small>
              {d.rounds
                .map((r) => '第 ' + r.round + ' 轮通过 ' + r.passed + '/' + r.total)
                .join('　·　')}
            </small>
          </div>
        )}
        <details>
          <summary>
            延迟与实验配置 · {job.repeats} 轮 · 并发 {job.workers}
            <ChevronRight />
          </summary>
          <div className="latencies">
            {Object.entries({
              首条: d.latency.first,
              中位数: d.latency.median,
              '原始 P95': d.latency.p95,
              '去首条 P95': d.latency.rest,
            }).map(([name, t]) => (
              <div key={name}>
                <small>{name}</small>
                <b>{ms(t)}</b>
              </div>
            ))}
          </div>
          <small>
            本组共 {items.length} 条。{items.length < 20 ? '不足 20 条，最近秩 P95 等于最大值。' : ''}
            首条可能包含模型加载时间，去首条仅供参考。
          </small>
          <b>附加提示词 · {letter(v)} 组</b>
          {prompt ? <pre>{prompt}</pre> : <small>未添加，使用数据集默认指令。</small>}
        </details>
      </section>
      <div className="between">
        <b>
          样本明细 · {matches.length} / {items.length}
        </b>
        <div className="flex">
          {job.repeats > 1 && (
            <select aria-label="筛选轮次" value={round} onChange={(e) => pick(Number(e.target.value))}>
              <option value={0}>全部轮次</option>
              {d.rounds.map((r) => (
                <option key={r.round} value={r.round}>
                  第 {r.round} 轮
                </option>
              ))}
            </select>
          )}
          <button
            className={'chip ' + (scope === '仅失败' ? 'active' : '')}
            onClick={() => toggle('仅失败')}
          >
            仅失败 · {items.filter((x) => !x.ok).length}
          </button>
        </div>
      </div>
      <input placeholder="搜索题号、问题或失败原因" value={q} onChange={(e) => type(e.target.value)} />
      {(scope || q || round > 0) && (
        <div className="between">
          <small>
            {scope || '当前筛选'} · {matches.length} 条
          </small>
          <div className="flex">
            {selected.length > 0 && (
              <button className="clearDiag" onClick={() => retest(selected)}>
                配置重测 · {selected.length} 题
              </button>
            )}
            <button
              className="clearDiag"
              onClick={() => {
                select('')
                pick(0)
                type('')
              }}
            >
              清除筛选
            </button>
          </div>
        </div>
      )}
      <Samples key={scope + ':' + round + ':' + q} items={matches} open={drill} />
    </>
  )
}
