import { useEffect, useState, type ReactNode } from 'react'
import { CircleCheck, Clock3, X, ArrowUpRight, ChevronLeft, ChevronRight } from 'lucide-react'
import { api, err, fmt, label, methods, names, type Item, type Report, type Sample } from './data'
import { Diagnostics, letter } from './Diagnostics'

function Data({ v }: { v: unknown }) {
  return <pre>{typeof v === 'string' ? v : JSON.stringify(v, null, 2)}</pre>
}

export function Layer({
  title,
  close,
  children,
}: {
  title: string
  close: () => void
  children: ReactNode
}) {
  return (
    <div
      className="shade"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) close()
      }}
    >
      <section role="dialog" aria-modal="true" aria-label={title} className="drawer">
        <div className="between">
          <h2>{title}</h2>
          <button aria-label="关闭" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </section>
    </div>
  )
}

export function Inspect({
  id,
  revision,
  analyze,
  variant,
  open,
  retest,
}: {
  id: string
  revision: string
  analyze: () => void
  variant: number
  open: (x: Item) => void
  retest: (keys: string[]) => void
}) {
  const [data, set] = useState<Report>(),
    [error, fail] = useState(''),
    [v, pick] = useState(variant)
  useEffect(() => {
    let live = true
    api<typeof data>('inspect/' + id)
      .then((d) => live && set(d))
      .catch((e) => live && fail(err(e)))
    return () => {
      live = false
    }
  }, [id, revision])
  if (!data) return <p>{error || '正在加载实验摘要…'}</p>
  const { job: j, groups } = data,
    titles = j.labels.map(
      (m, i) =>
        (groups.length > 1 ? letter(i) + ' · ' : '') +
        (j.kind === 'rag' ? methods[j.retrievers?.[i] || j.retriever || 'overlap'] : label(m)),
    ),
    results = groups.map((x) => x.items.filter((t) => t.ok).length),
    complete = j.state === 'done' && !j.failed
  return (
    <>
      <div className="stamp">
        {new Date(j.created * 1000).toLocaleString('zh-CN', {
          month: 'long',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit',
        })}
      </div>
      <div className="brief">
        <span>{j.title}</span>
        <small>
          {[...new Set(j.labels.map(label))].join('、')}　·　{groups.length} 组　·　{j.total} 次执行
        </small>
      </div>
      <div className="state">
        {complete ? <CircleCheck /> : <Clock3 />}
        {complete ? '评测完成' : j.failed ? '含请求异常' : j.state}　{j.done} / {j.total}{' '}
        <button className="analyze" onClick={analyze}>
          对比分析与导出 <ArrowUpRight />
        </button>
      </div>
      {j.note && <p className="error">{j.note}</p>}
      <h2>评测结果</h2>
      {complete && (
        <p>
          共通过 <b>{results.reduce((a, b) => a + b, 0)}</b> 次，未通过{' '}
          <b>{j.done - results.reduce((a, b) => a + b, 0)}</b> 次。
          {groups.length > 1 && '选择实验组可查看对应的样本与执行轨迹。'}
        </p>
      )}
      <div className="scroll comparison">
        <table>
          <thead>
            <tr>
              <th>核心指标</th>
              {titles.map((t, i) => (
                <th key={i}>
                  <button aria-pressed={v === i} onClick={() => pick(i)}>
                    <i className={'dot c' + i} />
                    <span className="fullTitle">{t}</span>
                    <span className="shortTitle">
                      {t.replace('混合 + Qwen 重排', '重排').replace('混合 RRF', '混合')}
                    </span>
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {names.map((n, k) => (
              <tr key={k}>
                <td>{n}</td>
                {groups.map((_, i) => {
                  const value = j.metrics[i]?.[k]
                  return (
                    <td key={i}>
                      <button onClick={() => pick(i)}>
                        {value != null && k !== 4 && k !== 5 && (
                          <span className="track">
                            <i className={'c' + i} style={{ width: 100 * value + '%' }} />
                          </span>
                        )}
                        {value === 0 && k === 5 ? '$0' : fmt(value, k)}
                      </button>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {j.kind === 'rag' && (
        <details className="ranking">
          <summary>
            检索排序与证据 {j.indexing && ' · 索引准备 ' + j.indexing.ms + ' ms'} <ChevronRight />
          </summary>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>选择实验组</th>
                  <th>成功率</th>
                  {j.kind === 'rag' ? (
                    <>
                      <th>Recall@2</th>
                      {j.set === 'handbook' && <th>证据句@2</th>}
                      <th>MRR@2</th>
                      <th>nDCG@2</th>
                      <th>检索均时</th>
                    </>
                  ) : (
                    <>
                      <th>工具准确率</th>
                      <th>P95</th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody>
                {groups.map((x, i) => (
                  <tr className={v === i ? 'active' : ''} key={i}>
                    <td>
                      <button onClick={() => pick(i)}>
                        {label(j.labels[i])}{' '}
                        {j.kind === 'rag' && methods[j.retrievers?.[i] || j.retriever || 'overlap']}
                      </button>
                    </td>
                    <td>{fmt(j.metrics[i]?.[0])}</td>
                    {j.kind === 'rag' ? (
                      <>
                        <td>{fmt(j.metrics[i]?.[2])}</td>
                        {j.set === 'handbook' && <td>{fmt(x.ranking?.passage ?? null)}</td>}
                        <td>{fmt(x.ranking?.mrr ?? null)}</td>
                        <td>{fmt(x.ranking?.ndcg ?? null)}</td>
                        <td>{x.search_ms == null ? '—' : x.search_ms.toFixed(2) + ' ms'}</td>
                      </>
                    ) : (
                      <>
                        <td>{fmt(j.metrics[i]?.[1])}</td>
                        <td>{fmt(j.metrics[i]?.[4], 4)}</td>
                      </>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {j.set === 'handbook' && (
            <p>Recall@2 按文档 ID 计算。证据句@2 还要求命中的分块包含对应版本的完整参数句。</p>
          )}
        </details>
      )}
      <div className="variantTabs">
        {titles.map((t, i) => (
          <button key={i} className={i === v ? 'active' : ''} onClick={() => pick(i)}>
            {t} · {results[i]}/{groups[i].items.length}
          </button>
        ))}
      </div>
      <Diagnostics key={v} v={v} report={data} open={open} retest={retest} />
    </>
  )
}

export function Detail({ item }: { item: Item }) {
  const [active, select] = useState(item)
  return (
    <>
      {item.peers && item.peers.length > 1 && (
        <div className="peerList">
          <b>同题对照 · {item.key}</b>
          <div className="flex">
            {item.peers.map((x) => (
              <button
                className="chip"
                key={x.variant + ':' + x.pos}
                aria-pressed={active.variant === x.variant && active.pos === x.pos}
                onClick={() => select(x)}
              >
                {letter(x.variant)} · 第 {x.repeat} 轮{' '}
                <span className={x.ok ? 'pass' : 'fail'}>{x.ok ? '通过' : '失败'}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      <Trace key={active.variant + ':' + active.pos} item={active} />
    </>
  )
}

function Trace({ item: x }: { item: Item }) {
  const [data, set] = useState<Sample>(),
    [error, fail] = useState(''),
    [step, go] = useState(0)
  useEffect(() => {
    let live = true
    api<Sample>('sample/' + [x.id, x.variant, x.pos].join('/'))
      .then((d) => live && set(d))
      .catch((e) => live && fail(err(e)))
    return () => {
      live = false
    }
  }, [x])
  if (!data) return <p>{error || '正在加载 Trace…'}</p>
  const { case: c, result: r, replay } = data,
    t = r.trace[step]
  return (
    <>
      <small>
        {data.name} · {label(data.model)} · {c.id}
      </small>
      <h2>{c.question}</h2>
      <div className="flex">
        <span className={r.ok ? 'pass' : 'fail'}>{r.reason || x.reason}</span>
        <small>
          {Math.round(r.ms)} ms · {r.turns?.length || 0} {r.budget && '/ ' + r.budget} 轮推理
        </small>
      </div>
      {x.issue !== x.reason && <p>诊断提示 · {x.issue}</p>}
      {x.reported && <small>外部服务自报轨迹，未独立执行工具。</small>}
      <h3>参考答案</h3>
      <Data v={c.value} />
      <h3>实际回答</h3>
      <Data v={r.answer} />
      {x.checks && (
        <div className="flex">
          {Object.entries(x.checks)
            .filter(([, v]) => v != null)
            .map(([k, v]) => (
              <span key={k} className={v ? 'pass' : 'fail'}>
                {k}
              </span>
            ))}
        </div>
      )}
      {replay && (
        <p>
          {replay.matches
            ? '离线回放一致 · 工具输出、状态与库存均吻合'
            : '回放与当前规则不符 · 请核对历史版本和终态 ' + replay.changes.join(',')}
        </p>
      )}
      {r.retrieval && (
        <>
          <h3>检索证据 · {methods[r.retrieval.method]}</h3>
          <small>
            标注 {c.sources?.join(' / ')} · {r.retrieval.chunks} 个分块 · {r.retrieval.ms} ms
          </small>
          {r.retrieval.stages.map((s) => (
            <div key={s.name}>
              <p>
                {s.name.toUpperCase()} · {s.ms} ms
              </p>
              <div className="flex">
                {s.ranking.map((z, i) => (
                  <span
                    key={z.source}
                    className={c.sources?.includes(z.source) ? 'pass' : 'chip'}
                    title={'分块偏移 ' + z.offset + ' · 分值 ' + z.score}
                  >
                    #{i + 1} {z.source}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </>
      )}
      <div className="between">
        <h3>工具轨迹 · Trace</h3>
        {t && (
          <div className="flex">
            <button aria-label="上一步" disabled={!step} onClick={() => go(step - 1)}>
              <ChevronLeft />
            </button>
            {step + 1} / {r.trace.length}
            <button
              aria-label="下一步"
              disabled={step + 1 === r.trace.length}
              onClick={() => go(step + 1)}
            >
              <ChevronRight />
            </button>
          </div>
        )}
      </div>
      {t ? (
        <>
          <div className="flex">
            {r.trace.map((a, i) => (
              <button key={i} className={'chip ' + (i === step ? 'active' : '')} onClick={() => go(i)}>
                {i + 1} · {a.tool}
              </button>
            ))}
          </div>
          <p>
            {t.before && t.before + ' → ' + t.after} {t.ms != null && t.ms + ' ms'}
          </p>
          <Data v={{ 输入: t.input, 返回: t.output, 调用正确: t.correct }} />
        </>
      ) : (
        <p>没有工具调用记录</p>
      )}
      <details>
        <summary>终态与来源证据</summary>
        <Data v={r.evidence ?? r.sources} />
      </details>
      <details>
        <summary>逐轮消息与 Token</summary>
        <Data v={r.turns} />
      </details>
    </>
  )
}
