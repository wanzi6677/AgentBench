import { useState } from 'react'
import { ChevronRight } from 'lucide-react'
import { type Item, label, fmt } from './data'
export function Samples({ items, open }: { items: Item[]; open: (item: Item) => void }) {
  const [limit, more] = useState(10)
  return (
    <div className="list">
      {items.slice(0, limit).map((x) => (
        <button className="sample" key={[x.id, x.variant, x.pos].join()} onClick={() => open(x)}>
          <span className={x.ok ? 'pass' : 'fail'}>{x.reason}</span>
          <div>
            <strong>{x.question}</strong>
            <small>
              {x.key} · 第 {x.repeat} 轮　{label(x.model)}{' '}
              {x.ms != null ? ' · ' + Math.round(x.ms) + ' ms' : ''}{' '}
              {x.steps ? ' · ' + x.steps + ' 步' : ''}
            </small>
            {x.issue !== x.reason && <small>诊断 · {x.issue}</small>}
            {x.gold?.length > 0 && (
              <small>
                标注 {x.gold.join(' / ')}　返回顺序 {x.top.join(' → ') || '—'}{' '}
                {x.passage != null && ' · 证据句 ' + fmt(x.passage)}
              </small>
            )}
          </div>
          <ChevronRight size={17} />
        </button>
      ))}
      {!items.length && <p>当前筛选没有样本</p>}
      {items.length > limit && (
        <button className="chip" onClick={() => more(limit + 20)}>
          查看更多 · 余 {items.length - limit} 条
        </button>
      )}
    </div>
  )
}
