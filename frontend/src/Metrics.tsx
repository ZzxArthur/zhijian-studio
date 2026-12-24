import { useEffect, useState, type FormEvent } from 'react'
import {
  ArrowDown,
  ArrowUpRight,
  Bookmark,
  ChartColumn,
  CheckCircle2,
  Heart,
  RotateCcw,
  Save,
  Trash2,
} from 'lucide-react'
import { api, modes, styles, toast, type Issue, type Style } from './shared'
import './metrics.css'

const platforms = ['xiaohongshu', 'wechat'] as const
type Platform = (typeof platforms)[number]
const labels = { xiaohongshu: '小红书', wechat: '公众号' }
const measures = {
  xiaohongshu: ['views', 'likes', 'collects', 'comments', 'follows'],
  wechat: ['views', 'likes', 'wows', 'shares', 'follows', 'collects', 'comments'],
} as const
type Measure = (typeof measures)[Platform][number]
const fields = {
  views: '曝光',
  likes: '点赞',
  collects: '收藏',
  comments: '评论',
  follows: '涨粉',
  wows: '在看',
  shares: '转发',
}
type Counts = Record<Measure, number | null>
type Entry = Counts & {
  status: 'draft' | 'published'
  published_at: string | null
  notes: string
}
type Metric = Entry & { updated_at: string; published_style: Style | null }
export type Metrics = Partial<Record<Platform, Metric>>
type Summary = { count: number; averages: Counts; samples: Record<Measure, number> }
type Report = {
  platform: Platform
  total: number
  overall: Summary
  by_mode: Record<string, Summary>
  by_style: Record<string, Summary>
  items: (Pick<Issue, 'id' | 'day' | 'topic' | 'mode' | 'style'> & { metric: Metric })[]
}

function editable(item?: Metric): Entry {
  return {
    status: item?.status ?? 'draft',
    published_at: item?.published_at ?? null,
    views: item?.views ?? null,
    likes: item?.likes ?? null,
    collects: item?.collects ?? null,
    comments: item?.comments ?? null,
    follows: item?.follows ?? null,
    wows: item?.wows ?? null,
    shares: item?.shares ?? null,
    notes: item?.notes ?? '',
  }
}

function field(key: Measure, platform: Platform) {
  if (platform === 'wechat' && key === 'views') return '阅读'
  if (platform === 'wechat' && key === 'follows') return '新增关注'
  return fields[key]
}

const decimal = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 1 })
const compact = new Intl.NumberFormat('zh-CN', { notation: 'compact', maximumFractionDigits: 1 })
const display = (value: number | null) => (value === null ? '—' : decimal.format(value))
const short = (value: number | null) => (value === null ? '—' : compact.format(value))
const localTime = (time: string) => time.slice(0, 16).replace('T', ' ')

function PlatformSwitch({ platform, choose }: { platform: Platform; choose: (next: Platform) => void }) {
  return (
    <div className="segmented" role="group" aria-label="内容平台">
      {platforms.map((id) => (
        <button
          type="button"
          aria-label={labels[id]}
          key={id}
          onClick={() => choose(id)}
          className={id === platform ? 'active' : ''}
          aria-pressed={id === platform}
        >
          {labels[id]}
        </button>
      ))}
    </div>
  )
}

export function PublishedBadge({ metrics }: { metrics: Metrics }) {
  const published = platforms.filter((p) => metrics[p]?.status === 'published')
  if (!published.length) return null
  return (
    <span className="pm-badge">
      <span>
        <CheckCircle2 size={13} />
        已发布
      </span>
      {published.map((id) => {
        const { likes, collects } = metrics[id]!
        const stats = '点赞 ' + display(likes) + '，收藏 ' + display(collects)
        return (
          <span key={id} aria-label={labels[id] + stats} title={labels[id] + stats}>
            {labels[id]}
            {likes !== null && (
              <em>
                <Heart size={12} />
                {compact.format(likes)}
              </em>
            )}
            {collects !== null && (
              <em>
                <Bookmark size={12} />
                {compact.format(collects)}
              </em>
            )}
          </span>
        )
      })}
    </span>
  )
}

export async function markXhsPublished(issueId: string, metrics: Metrics): Promise<Metrics> {
  const xiaohongshu = await api<Metric>('/api/metrics/' + issueId + '/xiaohongshu/publish', {
    method: 'POST',
  })
  return { ...metrics, xiaohongshu }
}

export function PublishPanel({
  platform,
  issueId,
  metrics,
  onChange,
  onDirty,
}: {
  platform: Platform
  issueId: string
  metrics: Metrics
  onChange: (next: Metrics) => void
  onDirty: (dirty: boolean) => void
}) {
  const [draft, setDraft] = useState<Entry>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const saved = metrics[platform]
  const base = editable(saved)
  const entry = draft ?? base
  const published = entry.status === 'published'

  function change(patch: Partial<Entry>) {
    const value = { ...entry, ...patch }
    const changed = JSON.stringify(base) !== JSON.stringify(value)
    setDraft(changed ? value : undefined)
    onDirty(changed)
    setError('')
  }

  async function persist(remove: boolean) {
    const label = labels[platform]
    if (
      remove &&
      !window.confirm('确认删除本期的' + label + '发布数据和复盘笔记？稿件和另一个平台不会受到影响。')
    )
      return
    setBusy(true)
    setError('')
    const path = '/api/metrics/' + issueId + '/' + platform
    const next = { ...metrics }
    try {
      if (remove) {
        await api(path, { method: 'DELETE' })
        delete next[platform]
      } else {
        next[platform] = await api<Metric>(path, { method: 'PUT', body: JSON.stringify(entry) })
      }
      setDraft(undefined)
      onDirty(false)
      onChange(next)
      toast(label + (remove ? '复盘已删除' : '复盘已保存'))
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  function save(e: FormEvent) {
    e.preventDefault()
    if (draft && !busy) void persist(false)
  }

  return (
    <form
      className="pm-entry"
      data-platform={platform}
      aria-label={labels[platform] + '发布与复盘'}
      onSubmit={save}
    >
      <fieldset disabled={busy}>
        <div className="pm-row">
          <div className="segmented" role="group" aria-label="发布状态">
            <button
              type="button"
              className={!published ? 'active' : ''}
              aria-pressed={!published}
              onClick={() => change({ status: 'draft', published_at: null })}
            >
              草稿
            </button>
            <button
              type="button"
              className={published ? 'active' : ''}
              aria-pressed={published}
              onClick={() =>
                !published &&
                change({
                  status: 'published',
                  published_at:
                    saved?.published_at ??
                    new Date()
                      .toLocaleString('sv-SE', { timeZone: 'Asia/Shanghai' })
                      .slice(0, 16)
                      .replace(' ', 'T'),
                })
              }
            >
              <CheckCircle2 size={15} />
              已发布
            </button>
          </div>
          <a className="pm-link" href={'#metrics?platform=' + platform}>
            <ChartColumn size={15} />
            数据复盘
          </a>
        </div>
        {published && (
          <div className="pm-status">
            <label className="field">
              <span>
                发布时间 <small>北京时间</small>
              </span>
              <input
                type="datetime-local"
                required
                value={entry.published_at?.slice(0, 16) ?? ''}
                onChange={(e) => change({ published_at: e.target.value || null })}
              />
            </label>
            {saved?.published_style && (
              <div className="field">
                <span>发布时模板</span>
                <strong>{styles[saved.published_style]}</strong>
              </div>
            )}
          </div>
        )}
        <p className="pm-note">仅在本地登记，已发布的数据才参与统计。未录入的指标可留空。</p>
        <div className="pm-grid">
          {measures[platform].map((key) => (
            <label key={key} className="field">
              <span>
                {field(key, platform)}
                {key === 'follows' && platform === 'xiaohongshu' ? '数' : ''}
              </span>
              <input
                type="number"
                min={0}
                max={Number.MAX_SAFE_INTEGER}
                step={1}
                inputMode="numeric"
                placeholder="未录入"
                value={entry[key] ?? ''}
                onChange={(e) =>
                  change({ [key]: e.target.value === '' ? null : e.target.valueAsNumber })
                }
              />
            </label>
          ))}
        </div>
        <label className="field">
          <span>复盘笔记</span>
          <textarea
            rows={3}
            placeholder="读者在评论里提到了什么？下次想试试哪种写法？"
            value={entry.notes}
            onChange={(e) => change({ notes: e.target.value })}
          />
        </label>
        {error && (
          <p className="pm-error" role="alert">
            {error}
          </p>
        )}
        <div className="pm-actions">
          {saved && (
            <button type="button" className="btn ghost danger" onClick={() => persist(true)}>
              <Trash2 size={15} />
              删除记录
            </button>
          )}
          <span className="pm-note" role="status">
            {draft ? '有未保存的修改' : saved ? '更新于 ' + localTime(saved.updated_at) : '尚未登记'}
          </span>
          {draft && (
            <button type="button" className="btn" onClick={() => change(base)}>
              撤销修改
            </button>
          )}
          <button type="submit" className="btn primary" disabled={!draft}>
            <Save size={15} />
            {busy ? '处理中…' : '保存' + labels[platform] + '复盘'}
          </button>
        </div>
      </fieldset>
    </form>
  )
}

function Comparison({
  title,
  names,
  groups,
  platform,
  order,
}: {
  title: string
  names: Record<string, string>
  groups: Record<string, Summary>
  platform: Platform
  order: Measure
}) {
  const columns = [order, ...measures[platform].filter((key) => key !== order)]
  const rows = Object.entries(groups).sort(
    ([, a], [, b]) => (b.averages[order] ?? -1) - (a.averages[order] ?? -1),
  )
  const high = rows[0][1].averages[order] || 1
  return (
    <section className="panel pm-comparison">
      <h2>
        {title}
        <small>{rows.length} 组</small>
      </h2>
      <div className="pm-scroll" tabIndex={0} role="region" aria-label={title + '平均数据'}>
        <table>
          <thead>
            <tr>
              <th scope="col">{title}</th>
              <th scope="col">已发布</th>
              {columns.map((key) => (
                <th key={key} scope="col" aria-sort={key === order ? 'descending' : undefined}>
                  {key === order && <ArrowDown size={13} />}平均{field(key, platform)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([name, row]) => (
              <tr key={name}>
                <th scope="row">
                  {names[name] || name}
                  <div className="pm-bar" aria-hidden="true">
                    <i style={{ width: ((row.averages[order] || 0) / high) * 100 + '%' }} />
                  </div>
                </th>
                <td>{row.count}</td>
                {columns.map((key) => (
                  <td
                    key={key}
                    className={key === order ? 'selected' : ''}
                    title={'已录入 ' + row.samples[key] + ' / ' + row.count + ' 篇'}
                  >
                    {display(row.averages[key])}
                    {row.samples[key] > 0 && row.samples[key] < row.count && (
                      <small>（{row.samples[key]} 篇）</small>
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

export default function MetricsPage() {
  const [platform, select] = useState<Platform>(() =>
    new URLSearchParams(location.hash.split('?')[1]).get('platform') === 'wechat'
      ? 'wechat'
      : 'xiaohongshu',
  )
  const [order, setOrder] = useState<Measure>('views')
  const [report, setReport] = useState<Report>()
  const [error, setError] = useState('')
  const [attempt, retry] = useState(0)
  useEffect(() => {
    let current = true
    setError('')
    setReport(undefined)
    api<Report>('/api/metrics/stats?platform=' + platform)
      .then((data) => {
        if (current) setReport(data)
      })
      .catch((e: Error) => {
        if (current) setError(e.message)
      })
    return () => {
      current = false
    }
  }, [platform, attempt])

  return (
    <div className="pm-page" data-platform={platform}>
      <div className="pm-row">
        <PlatformSwitch
          platform={platform}
          choose={(next) => {
            select(next)
            if (next !== platform) setOrder('views')
          }}
        />
        <a className="btn" href={'#archive//metrics?platform=' + platform}>
          登记发布数据
          <ArrowUpRight size={16} />
        </a>
      </div>
      {error ? (
        <div className="panel empty" role="alert">
          <p>{error}</p>
          <button className="btn" onClick={() => retry((n) => n + 1)}>
            <RotateCcw size={15} />
            重试
          </button>
        </div>
      ) : !report || report.platform !== platform ? (
        <div className="panel empty" role="status">
          正在汇总{labels[platform]}数据…
        </div>
      ) : !report.total ? (
        <section className="panel empty pm-empty">
          <ChartColumn size={32} />
          <h2>{labels[platform]}还没有发布记录</h2>
          <p>
            在「审核与发布」中选一期稿件，展开{labels[platform]}的复盘面板，选择已发布并保存。
            <br />
            填入数据后，这里会按生成模式和卡片模板对比平均表现。
          </p>
          <a className="btn primary" href={'#archive//metrics?platform=' + platform}>
            去登记
            <ArrowUpRight size={15} />
          </a>
        </section>
      ) : (
        <>
          <section className="pm-overview panel" aria-label="平台概览">
            <div>
              <span>已发布</span>
              <strong>
                {report.total} <small>篇</small>
              </strong>
            </div>
            {measures[platform].map((key) => (
              <div key={key}>
                <span>平均{field(key, platform)}</span>
                <strong title={display(report.overall.averages[key])}>
                  {short(report.overall.averages[key])}
                </strong>
                <small>{report.overall.samples[key]} 篇已录入</small>
              </div>
            ))}
          </section>
          <div className="pm-row">
            <p className="pm-note">
              仅统计{labels[platform]}已发布稿件。每项按实际录入篇数计算，0 计入平均，空白显示为「—」。
            </p>
            <label className="pm-sort">
              排序
              <select value={order} onChange={(e) => setOrder(e.target.value as Measure)}>
                {measures[platform].map((key) => (
                  <option key={key} value={key}>
                    平均{field(key, platform)}从高到低
                  </option>
                ))}
              </select>
            </label>
          </div>
          <Comparison
            title="生成模式"
            names={modes}
            groups={report.by_mode}
            platform={platform}
            order={order}
          />
          <Comparison
            title="卡片模板"
            names={styles}
            groups={report.by_style}
            platform={platform}
            order={order}
          />
          <section className="panel pm-history">
            <h2>
              发布明细<small>按发布时间排列</small>
            </h2>
            {report.items.map(({ id, day, topic, mode, style, metric }) => (
              <a
                key={id}
                href={'#archive/' + id + '/metrics?platform=' + platform}
                className="pm-record"
              >
                <div className="pm-headline">
                  <div>
                    <time>{localTime(metric.published_at!)}</time>
                    <span>{modes[mode]}</span>
                    <span>{styles[style] || style}</span>
                  </div>
                  <h3>{topic}</h3>
                  <small>
                    归档于 {day}
                    {id.includes('~') && ' · 版本 ' + id.split('~')[1]}
                  </small>
                  {metric.notes && <p>{metric.notes}</p>}
                </div>
                <div className="pm-data">
                  {measures[platform].map((key) => (
                    <div key={key}>
                      <small>{field(key, platform)}</small>
                      <strong title={display(metric[key])}>{short(metric[key])}</strong>
                    </div>
                  ))}
                </div>
                <ArrowUpRight size={17} />
              </a>
            ))}
          </section>
        </>
      )}
    </div>
  )
}
