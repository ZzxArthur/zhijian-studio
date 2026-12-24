import { useEffect, useState } from 'react'
import {
  ChevronDown,
  ChevronUp,
  CircleAlert,
  LoaderCircle,
  ReplaceAll,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react'
import { api, toast } from './shared'
import './risk.css'

type Fields = Record<string, string>
export type Hit = {
  field: string
  start: number
  end: number
  word: string
  category: string
  replacement: string
}
type Result = { size: number; hits: Hit[]; patch: Fields }

export default function RiskCheck({
  fields,
  onReplace,
  compact = false,
}: {
  fields: Fields
  onReplace: (patch: Fields, applied: Hit[]) => void
  compact?: boolean
}) {
  const request = JSON.stringify({ fields })
  const [check, setCheck] = useState<{ request: string; result?: Result; error?: string }>()
  const [attempt, setAttempt] = useState(0)
  const [expanded, setExpanded] = useState(!compact)

  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      api<Result>('/api/config/sensitive_words/scan', {
        method: 'POST',
        body: request,
        signal: controller.signal,
      })
        .then((result) => {
          if (!controller.signal.aborted) setCheck({ request, result })
        })
        .catch((err) => {
          if (!controller.signal.aborted) setCheck({ request, error: err.message })
        })
    }, 260)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [request, attempt])

  // Text edits invalidate the old patch immediately, before the next debounced request.
  const current = check?.request === request ? check : undefined
  if (!current) {
    return (
      <div className="risk-check" role="status">
        <LoaderCircle size={17} /> 正在检查敏感词…
      </div>
    )
  }
  if (!current.result) {
    return (
      <div className="risk-check risk-warning" role="alert">
        <CircleAlert size={17} />
        <span>词库检查失败。{current.error}</span>
        <button
          type="button"
          className="btn small"
          onClick={() => {
            setCheck(undefined)
            setAttempt(attempt + 1)
          }}
        >
          重试
        </button>
      </div>
    )
  }

  const { size, hits, patch } = current.result
  if (!size) {
    return (
      <div className="risk-check risk-warning" role="status">
        <ShieldAlert size={17} /> 词库为空，请在「方向与配置」添加敏感词后再检查。
      </div>
    )
  }
  if (!hits.length) {
    return (
      <div className="risk-check risk-clear" role="status">
        <ShieldCheck size={17} />
        <strong>{compact ? '敏感词体检 · 0 处' : '未发现风险词'}</strong>
        {!compact && <span>已对照本地词库 {size} 条，发布前仍需人工核对。</span>}
      </div>
    )
  }

  const counts: Record<string, number> = {}
  const characters: Record<string, string[]> = {}
  for (const hit of hits) {
    counts[hit.category] = (counts[hit.category] || 0) + 1
    // Offsets are Unicode code points, so an emoji counts as one character here too.
    characters[hit.field] ??= Array.from(fields[hit.field])
  }
  const replacements = hits.filter((hit) => hit.replacement)
  const suggested = replacements.length

  function replace(changes: Fields, applied: Hit[]) {
    onReplace(changes, applied)
    toast('已在编辑稿中替换 ' + applied.length + ' 处，请核对语意后保存')
  }

  return (
    <section className="risk-panel" aria-label="本地敏感词检查">
      <div className="risk-bar">
        <button
          type="button"
          className="risk-toggle"
          onClick={() => setExpanded(!expanded)}
          aria-expanded={expanded}
        >
          <ShieldAlert size={18} />
          <strong>
            {compact ? '敏感词体检 · ' : '发现 '}
            {hits.length} 处{!compact && '风险词'}
          </strong>
          {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
        </button>
        <div className="risk-counts" role="status" hidden={compact && !expanded}>
          {Object.entries(counts).map(([name, n]) => (
            <span key={name}>
              {name} · {n}
            </span>
          ))}
        </div>
        {suggested > 0 && (!compact || expanded) && (
          <button type="button" className="btn small" onClick={() => replace(patch, replacements)}>
            <ReplaceAll size={15} /> 一键替换为安全词（{suggested}）
          </button>
        )}
      </div>
      {expanded && (
        <>
          <p className="risk-hint">
            仅按本地词库提示，请结合上下文复核。
            {suggested < hits.length && '其中 ' + (hits.length - suggested) + ' 处需人工处理。'}
          </p>
          <ol className="risk-lines">
            {hits.map((hit) => {
              const { field, start, end, word, category, replacement } = hit
              const text = characters[field]
              return (
                <li key={field + '-' + start}>
                  <div>
                    <b>
                      {field} · 第 {start + 1} 字
                    </b>
                    <span>{category}</span>
                  </div>
                  <p>
                    {start > 14 && '…'}
                    {text.slice(Math.max(0, start - 14), start).join('')}
                    <mark>{word}</mark>
                    {text.slice(end, end + 14).join('')}
                    {text.length > end + 14 && '…'}
                  </p>
                  {replacement ? (
                    <button
                      type="button"
                      className="risk-suggest"
                      title={'仅替换「' + field + '」中的此处'}
                      onClick={() =>
                        replace(
                          {
                            [field]:
                              text.slice(0, start).join('') + replacement + text.slice(end).join(''),
                          },
                          [hit],
                        )
                      }
                    >
                      替换为「{replacement}」
                    </button>
                  ) : (
                    <span className="muted">人工复核</span>
                  )}
                </li>
              )
            })}
          </ol>
        </>
      )}
    </section>
  )
}
