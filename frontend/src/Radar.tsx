import { useEffect, useReducer, useRef, useState, type FormEvent } from 'react'
import {
  ArrowRight,
  BookOpenCheck,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ClipboardPlus,
  ExternalLink,
  Flame,
  Inbox,
  LoaderCircle,
  MessagesSquare,
  RefreshCw,
  Rss,
  Search,
  Settings2,
  Trash2,
  X,
} from 'lucide-react'
import { api, Modal, toast } from './shared'
import './radar.css'

const hotPlatforms = {
  zhihu: '知乎',
  weibo: '微博',
  douyin: '抖音',
  baidu: '百度热搜',
  toutiao: '今日头条',
  tieba: '贴吧',
  douban: '豆瓣',
  bilibili: 'B站',
}
export const radarPlatforms = {
  xiaohongshu: '小红书',
  ...hotPlatforms,
  wechat: '公众号',
  reddit: 'Reddit',
  v2ex: 'V2EX',
  other: '其他',
}
type Platform = keyof typeof radarPlatforms
const groupLabels = {
  hot: '平台热榜',
  reddit: 'Reddit 脑洞与冷知识',
  community: '社区热议',
  feeds: '公众号与资讯订阅',
}
const tabs = {
  all: '全部',
  xiaohongshu: radarPlatforms.xiaohongshu,
  ...hotPlatforms,
  wechat: radarPlatforms.wechat,
  reddit: 'Reddit 脑洞',
  community: '社区热议',
}
const targets = {
  xhs_spark: { label: '小红书大字报', tab: 'xhs' },
  xhs_cards: { label: '小红书多页卡片', tab: 'xhs' },
  douyin: { label: '抖音图文', tab: 'douyin' },
  zhihu: { label: '知乎回答', tab: 'zhihu' },
  toutiao: { label: '微头条', tab: 'toutiao' },
  wechat: { label: '公众号', tab: 'article' },
}
type Target = keyof typeof targets
const stages = {
  collect: '读取素材',
  generate: '撰写稿件',
  render: '排版配图',
  package: '打包归档',
  done: '已完成',
}
type Job = {
  id: string
  radar_id: number
  target_platform: Target | 'auto'
  status: 'running' | 'success' | 'failed'
  stage: keyof typeof stages
  logs: string[]
  output_id: string | null
}
type Item = {
  id: number
  match_score?: number
  match_label?: string
  title: string
  platform: Platform
  source_name: string
  summary: string
  content: string
  url: string
  top_comments: string[]
  heat: string
  published_at: string | null
  collected_at: string
  status: 'new' | 'used' | 'ignored'
}
type Source = {
  name: string
  kind: 'dailyhot' | 'reddit' | 'rss'
  enabled: boolean
  platform: Platform
  last_fetch_at: string | null
  ok: boolean | null
  count: number
  added: number
  fallback: boolean
  error: string | null
}
type Report = { added: number; sources: Source[] }
type List = {
  items: Item[]
  has_skills: boolean
  preferred_keywords: string[]
  avoid_keywords: string[]
  counts: Record<string, number>
  sources: Source[]
  daily_source_names: string[] | null
  total: number
}
const pageSize = 12
const clock = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
})
function dateText(value: string) {
  return clock.format(new Date(value))
}

function published(value: string) {
  const mins = Math.floor((Date.now() - Date.parse(value)) / 60000)
  const date = dateText(value)
  if (mins < 0 || mins >= 1440) return date
  const ago = mins >= 60 ? Math.floor(mins / 60) + '小时前' : mins ? mins + '分钟前' : '刚刚'
  return ago + ' · ' + date.slice(5)
}

function ClipForm({ close, saved }: { close: () => void; saved: () => void }) {
  const [pending, setPending] = useState(false)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    const field = (name: string) => String(form.get(name) || '').trim()
    const platform = field('platform') as Platform
    const time = field('published_at')
    if (!field('title')) return toast('请填写素材标题', 'error')
    setPending(true)
    try {
      const result = await api<{ added: number }>('/api/radar/ingest', {
        method: 'POST',
        body: JSON.stringify({
          title: field('title'),
          platform,
          url: field('url'),
          content: field('content'),
          source_name: field('source_name') || '手动收录',
          published_at: time ? time + ':00+08:00' : null,
          heat: field('heat'),
          top_comments: field('top_comments')
            .split(/\r?\n/)
            .map((s) => s.trim())
            .filter(Boolean),
        }),
      })
      toast(result.added ? '已收进纸间热点雷达' : '这条素材已经收录')
      if (result.added) saved()
      close()
    } catch (error) {
      toast((error as Error).message, 'error')
    } finally {
      setPending(false)
    }
  }
  return (
    <Modal title="手动粘贴爆款" width={640} onClose={() => !pending && close()}>
      <form onSubmit={submit}>
        <fieldset className="rd-form" disabled={pending}>
          <label className="field">
            来源平台
            <select name="platform">
              {Object.entries(radarPlatforms).map(([id, name]) => (
                <option value={id} key={id}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            来源名称
            <input name="source_name" placeholder="账号名或讨论社区" />
          </label>
          <label className="field rd-full">
            素材标题
            <input name="title" required placeholder="填写原文标题或提炼一句话" />
          </label>
          <label className="field rd-full">
            原文链接
            <input type="url" name="url" placeholder="https://（可留空）" />
          </label>
          <label className="field rd-full">
            正文
            <textarea name="content" rows={5} placeholder="粘贴文章、笔记或回答正文" />
          </label>
          <label className="field rd-full">
            精选热评
            <textarea
              name="top_comments"
              rows={3}
              placeholder="每行一条，建议去掉用户名等个人信息"
            />
          </label>
          <label className="field">
            发布时间（北京时间）
            <input name="published_at" type="datetime-local" />
          </label>
          <label className="field">
            热度
            <input name="heat" placeholder="例如 1.2 万赞" />
          </label>
          <div className="rd-full rd-actions">
            <button type="button" className="btn" onClick={close}>
              取消
            </button>
            <button className="btn primary" type="submit">
              {pending ? '正在收录…' : '收进热点雷达'}
            </button>
          </div>
        </fieldset>
      </form>
    </Modal>
  )
}

function CollectPanel({
  sources,
  dailyNames,
  preferred,
  avoid,
  onSaved,
  collected,
  paste,
}: {
  sources: Source[]
  dailyNames: string[] | null
  preferred: string[]
  avoid: string[]
  onSaved: (names: string[]) => void
  collected: () => void
  paste: () => void
}) {
  const [selection, setSelection] = useState<string[]>()
  const saves = useRef(Promise.resolve())
  const [collapsed, collapse] = useState(false)
  const [collecting, setCollecting] = useState(false)
  const [report, setReport] = useState<Report>()
  const [include, setInclude] = useState('')
  const [exclude, setExclude] = useState('')
  const groups: Record<keyof typeof groupLabels, Source[]> = {
    hot: [], reddit: [], community: [], feeds: [],
  }
  for (const source of sources) {
    const { platform, kind } = source
    if (platform === 'reddit') groups.reddit.push(source)
    else if (platform === 'v2ex' || (platform === 'douban' && kind === 'rss'))
      groups.community.push(source)
    else if (platform === 'wechat' || platform === 'other') groups.feeds.push(source)
    else groups.hot.push(source)
  }
  const names = sources.map((s) => s.name)
  const defaults = sources.filter((s) => s.enabled).map((s) => s.name)
  const chosen = (selection ?? dailyNames ?? defaults).filter((name) => names.includes(name))
  const failed = report?.sources.filter((s) => !s.ok).length

  function choose(next: string[]) {
    setSelection(next)
    // 连续勾选时按点击顺序写入，保留最后一次勾选直到保存完成。
    saves.current = saves.current.then(async () => {
      try {
        const saved = await api<{ source_names: string[] }>('/api/radar/schedule', {
          method: 'PUT',
          body: JSON.stringify({ source_names: next }),
        })
        onSaved(saved.source_names)
      } catch (error) {
        toast('每日采集设置未保存，' + (error as Error).message, 'error')
      }
      setSelection((current) => (current === next ? undefined : current))
    })
  }

  async function collect() {
    const keywords = (input: string) =>
      input
        .split(/[,，、;；\n]/)
        .map((s) => s.trim())
        .filter(Boolean)
    setCollecting(true)
    setReport(undefined)
    try {
      const result = await api<Report>('/api/radar/fetch', {
        method: 'POST',
        body: JSON.stringify({
          source_names: chosen,
          include_keywords: keywords(include),
          exclude_keywords: keywords(exclude),
        }),
      })
      setReport(result)
      collected()
    } catch (error) {
      toast((error as Error).message, 'error')
    } finally {
      setCollecting(false)
    }
  }
  return (
    <section className="rd-board panel">
      <div className="rd-head">
        <button
          className="rd-caption"
          onClick={() => collapse(!collapsed)}
          aria-expanded={!collapsed}
        >
          <Rss size={18} />
          采集控制台
          <small>
            已选 {chosen.length} / {names.length}
          </small>
          <ChevronDown size={16} />
        </button>
        <div className="rd-actions">
          <a href="#settings/sources" className="rd-link">
            <Settings2 />
            管理来源
          </a>
          <button className="btn small" onClick={paste}>
            <ClipboardPlus size={15} />
            手动粘贴爆款
          </button>
        </div>
      </div>
      <fieldset hidden={collapsed} disabled={collecting || !sources.length}>
        <div className="rd-origins">
          {(Object.keys(groupLabels) as (keyof typeof groupLabels)[]).map((group) => {
            const subset = groups[group]
            if (!subset.length) return null
            return (
              <section key={group} className={group === 'hot' ? 'rd-hot-sources' : undefined}>
                <h3>{groupLabels[group]}</h3>
                {subset.map((s) => (
                  <label
                    key={s.name}
                    title={
                      s.last_fetch_at
                        ? '上次采集 ' + dateText(s.last_fetch_at) + ' ' + (s.error || '')
                        : s.name
                    }
                  >
                    <input
                      type="checkbox"
                      aria-label={s.name}
                      checked={chosen.includes(s.name)}
                      onChange={(e) =>
                        choose(
                          e.target.checked
                            ? [...chosen, s.name]
                            : chosen.filter((name) => name !== s.name),
                        )
                      }
                    />
                    <span>{s.name}</span>
                    <small className={s.ok === false ? 'rd-danger' : s.ok ? 'rd-ok' : ''}>
                      {s.last_fetch_at
                        ? dateText(s.last_fetch_at).slice(11) +
                          (s.ok ? ' · ' + s.count + ' 条' : ' · 失败')
                        : '未采集'}
                    </small>
                  </label>
                ))}
              </section>
            )
          })}
        </div>
        <div className="rd-shortcuts">
          <button onClick={() => choose(names)}>全选</button>
          <button onClick={() => choose([])}>清空</button>
          <button onClick={() => choose(defaults)}>恢复默认</button>
          <span role="status" hidden={!sources.length}>
            {selection
              ? '正在保存勾选…'
              : chosen.length
                ? '每天北京时间 08:00 采集，勾选自动保存，清空暂停'
                : '每日采集已暂停，勾选后恢复每天北京时间 08:00 采集'}
            {' · 关键词仅用于本次手动采集'}
          </span>
        </div>
        <div className="rd-learned">
          {preferred.length || avoid.length ? (
            <button className="rd-link" onClick={() => {
              setInclude(preferred.join('，'))
              setExclude(avoid.join('，'))
              toast(`已填入 ${preferred.length} 个包含词、${avoid.length} 个排除词`)
            }}>
              <BookOpenCheck /> 按已学爆款关键词一键填入筛选
            </button>
          ) : (
            <a className="rd-link" href="#skills"><BookOpenCheck /> 去爆款学习，提炼筛选词</a>
          )}
          {(include || exclude) && (
            <button className="rd-link" onClick={() => { setInclude(''); setExclude('') }}>
              清空筛选词
            </button>
          )}
        </div>
        <div className="rd-keywords">
          <label className="field">
            包含关键词
            <input
              value={include}
              onChange={(e) => setInclude(e.target.value)}
              placeholder="命中任一词，逗号分隔"
            />
          </label>
          <label className="field">
            排除关键词
            <input
              value={exclude}
              onChange={(e) => setExclude(e.target.value)}
              placeholder="优先排除，逗号分隔"
            />
          </label>
          <button className="btn primary" disabled={!chosen.length} onClick={collect}>
            {collecting ? (
              <LoaderCircle className="animate-spin" size={16} />
            ) : (
              <RefreshCw size={16} />
            )}
            {collecting ? '正在采集…' : '立即采集选中源'}
          </button>
        </div>
      </fieldset>
      {report && (
        <details className="rd-report" open={!!failed}>
          <summary>
            本次采集 {report.sources.length} 个来源，新增 {report.added} 条
            {failed ? <span className="rd-danger">　{failed} 个来源异常</span> : '　查看明细'}
          </summary>
          {report.sources.map((s) => (
            <p key={s.name} className={s.ok ? 'rd-ok' : 'rd-danger'}>
              {s.name}　
              {s.ok
                ? '获取 ' +
                  s.count +
                  ' 条，新增 ' +
                  s.added +
                  ' 条' +
                  (s.fallback ? '（已改用 RSS）' : '')
                : s.error}
            </p>
          ))}
        </details>
      )}
    </section>
  )
}

function RadarItem({
  item,
  busy,
  generate,
  update,
  remove,
}: {
  item: Item
  busy: boolean
  generate: (target: Target) => void
  update: (status: Item['status']) => void
  remove: () => void
}) {
  const [more, setMore] = useState(false)
  const main: Target[] =
    item.platform === 'xiaohongshu'
      ? ['zhihu', 'toutiao', 'wechat']
      : ['xhs_spark', 'xhs_cards', 'wechat']
  const others = (Object.keys(targets) as Target[]).filter((key) => !main.includes(key))
  const text = item.summary || item.content
  const expandable = text.length > 50 || (item.content && item.content !== text)
  return (
    <article className="rd-item">
      <div className="rd-material">
        <header>
          <strong data-platform={item.platform}>{radarPlatforms[item.platform]}</strong>
          {item.match_score !== undefined && (
            <span className="rd-match" data-high={item.match_score > 50}
              title="按各平台已学主题词和降权词计算，分数不代表实际流量">
              <b>{item.match_score} 分</b> {item.match_label}
            </span>
          )}
          <span>{item.source_name}</span>
          {item.published_at ? (
            <time dateTime={item.published_at} title={'发布于 ' + dateText(item.published_at)}>
              {published(item.published_at)}
            </time>
          ) : (
            <span>发布时间未知</span>
          )}
          {item.heat && (
            <span className="rd-heat">
              <Flame size={14} />
              {item.heat}
            </span>
          )}
          {item.status !== 'new' && <b>{item.status === 'used' ? '已用' : '已忽略'}</b>}
        </header>
        <h3>
          {item.url ? (
            <a href={item.url} target="_blank" rel="noopener noreferrer">
              {item.title} <ExternalLink size={15} />
            </a>
          ) : (
            item.title
          )}
        </h3>
        {text && <p className={expandable ? 'rd-excerpt' : undefined}>{text}</p>}
        {expandable && (
          <details>
            <summary>{item.content ? '查看收录正文' : '查看完整摘要'}</summary>
            <p>{item.content || text}</p>
          </details>
        )}
        {item.top_comments.length > 0 && (
          <details>
            <summary>
              <MessagesSquare size={15} /> 精选热评（{item.top_comments.length}）
            </summary>
            {item.top_comments.map((comment, idx) => (
              <blockquote key={idx}>{comment}</blockquote>
            ))}
          </details>
        )}
        <footer>
          <time dateTime={item.collected_at}>{dateText(item.collected_at)} 入库</time>
          {item.status !== 'ignored' && <button onClick={() => update('ignored')}>忽略</button>}
          {item.status !== 'new' && <button onClick={() => update('new')}>恢复待处理</button>}
          <button className="rd-remove" onClick={remove} aria-label={'删除素材 ' + item.title}>
            <Trash2 size={13} />
            删除
          </button>
        </footer>
      </div>
      <fieldset className="rd-transform" disabled={busy} aria-label="二创目标">
        {[...main, ...(more ? others : [])].map((key) => (
          <button className="btn small" key={key} onClick={() => generate(key)}>
            转{targets[key].label}
          </button>
        ))}
        <button className="rd-link" aria-expanded={more} onClick={() => setMore(!more)}>
          {more ? '收起' : '更多平台'} <ChevronDown size={14} />
        </button>
      </fieldset>
    </article>
  )
}

export default function Radar({
  active,
  onCount,
  onChange,
}: {
  active: boolean
  onCount: (count: number) => void
  onChange: () => void
}) {
  const [result, setResult] = useState<List>()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [revision, refresh] = useReducer((n: number) => n + 1, 0)
  const [platform, setPlatform] = useState('all')
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('new')
  const [sort, setSort] = useState('auto')
  const [page, setPage] = useState(1)
  const [pasting, setPasting] = useState(false)
  const [deleting, setDeleting] = useState<Item>()
  const [mock, setMock] = useState(false)
  const [posting, setPosting] = useState(false)
  const [job, setJob] = useState<Job>()
  const [pollError, setPollError] = useState('')
  const list = useRef<HTMLElement>(null)
  const busy = posting || job?.status === 'running'
  const totalPages = Math.ceil((result?.total || 0) / pageSize)
  const target =
    job && job.target_platform !== 'auto' ? targets[job.target_platform] : targets.xhs_cards

  useEffect(() => {
    // 从浏览器扩展切回编辑室时读取新收录的素材。
    const sync = () => refresh()
    window.addEventListener('focus', sync)
    api<Job | null>('/api/jobs/latest')
      .then((last) => {
        if (last?.radar_id && last.status === 'running') setJob(last)
      })
      .catch((e) => setPollError(e.message))
    return () => window.removeEventListener('focus', sync)
  }, [])
  useEffect(() => {
    let cancelled = false
    const query = active
      ? new URLSearchParams({
          platform,
          q: search.trim(),
          status,
          sort,
          page: String(page),
          page_size: String(pageSize),
        })
      : 'page_size=1'
    setLoading(true)
    const timer = window.setTimeout(
      () => {
        api<List>('/api/radar?' + query)
          .then((data) => {
            if (cancelled) return
            onCount(data.counts.all)
            if (active) {
              const last = Math.max(1, Math.ceil(data.total / pageSize))
              if (page > last) return setPage(last)
              setResult(data)
              setError('')
              setLoading(false)
            }
          })
          .catch((e) => {
            if (cancelled) return
            setError(e.message)
            setLoading(false)
          })
      },
      active && search ? 220 : 0,
    )
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [active, platform, search, status, sort, page, revision, onCount])
  useEffect(() => {
    if (job?.status !== 'running') return
    const id = job.id
    let cancelled = false
    let timer: number
    async function poll() {
      try {
        const value = await api<Job | null>('/api/jobs/latest')
        if (cancelled) return
        setPollError('')
        if (!value || value.id !== id) {
          setJob(undefined)
          toast('任务已结束或服务已重启，请查看审核与发布。', 'error')
        } else setJob(value)
        if (value?.status !== 'running' || value.id !== id) {
          refresh()
          onChange()
          return
        }
      } catch (e) {
        if (cancelled) return
        setPollError((e as Error).message + ' 正在重试…')
      }
      timer = window.setTimeout(poll, 750)
    }
    void poll()
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [job?.id, job?.status, onChange])

  async function generate(id: number, target_platform: Target) {
    setPosting(true)
    setJob(undefined)
    setPollError('')
    window.scrollTo(0, 0)
    try {
      const run = await api<Job>('/api/run', {
        method: 'POST',
        body: JSON.stringify({ radar_id: id, target_platform, dry_run: true, mock_llm: mock }),
      })
      setJob(run)
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setPosting(false)
    }
  }
  async function update(item: Item, status?: Item['status']) {
    try {
      await api(
        '/api/radar/' + item.id,
        status ? { method: 'PATCH', body: JSON.stringify({ status }) } : { method: 'DELETE' },
      )
      toast(status === 'ignored' ? '已移入忽略列表' : status ? '已恢复待处理' : '已删除这条素材')
      setDeleting(undefined)
      refresh()
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }
  function collected() {
    setPlatform('all')
    setSearch('')
    setStatus('new')
    setSort('collected_at')
    setPage(1)
    refresh()
  }
  function goTo(n: number) {
    setPage(n)
    list.current?.scrollIntoView({ block: 'start' })
  }

  return (
    <div className="rd-page">
      {(posting || job) && (
        <section className="rd-progress panel" role="status">
          {busy ? (
            <LoaderCircle className="animate-spin" />
          ) : job?.status === 'success' ? (
            <Check />
          ) : (
            <X />
          )}
          <div>
            <b>
              {job
                ? target.label + ' · ' + (job.status === 'failed' ? '生成失败' : stages[job.stage])
                : '正在提交…'}
            </b>
            <p>{pollError || job?.logs.at(-1)}</p>
            {job?.status === 'running' && (
              <progress
                aria-label="生成进度"
                max={Object.keys(stages).length}
                value={Object.keys(stages).indexOf(job.stage) + 1}
              />
            )}
          </div>
          {job?.output_id && job.status === 'success' && (
            <a className="btn primary small" href={'#archive/' + job.output_id + '/' + target.tab}>
              审核与发布 <ArrowRight size={15} />
            </a>
          )}
          {!busy && (
            <button
              className="icon-btn"
              aria-label="关闭生成提示"
              onClick={() => setJob(undefined)}
            >
              <X size={16} />
            </button>
          )}
        </section>
      )}
      <CollectPanel
        sources={result?.sources || []}
        dailyNames={result?.daily_source_names ?? null}
        preferred={result?.preferred_keywords ?? []}
        avoid={result?.avoid_keywords ?? []}
        onSaved={(names) =>
          setResult((list) => list && { ...list, daily_source_names: names })
        }
        collected={collected}
        paste={() => setPasting(true)}
      />
      <section ref={list} className="rd-list panel" aria-label="热点列表">
        <div className="rd-tabs" aria-label="按来源筛选">
          {Object.entries(tabs).map(([key, name]) => (
            <button
              key={key}
              aria-pressed={platform === key}
              onClick={() => {
                setPlatform(key)
                setPage(1)
              }}
            >
              {name}
              <small title="待处理">{result?.counts[key] ?? 0}</small>
            </button>
          ))}
        </div>
        <div className="rd-filters">
          <label>
            <Search size={17} />
            <input
              type="search"
              aria-label="搜索热点"
              placeholder="搜索标题、正文或热评"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
            />
          </label>
          <select
            aria-label="处理状态"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value)
              setPage(1)
            }}
          >
            <option value="new">仅待处理</option>
            <option value="used">已用</option>
            <option value="ignored">已忽略</option>
            <option value="all">全部状态</option>
          </select>
          <select
            aria-label="热点排序"
            value={sort === 'auto' ? (result?.has_skills ? 'match_score' : 'collected_at') : sort}
            onChange={(e) => {
              setSort(e.target.value)
              setPage(1)
            }}
          >
            {result?.has_skills && <option value="match_score">按爆款契合度排序</option>}
            <option value="collected_at">最新入库</option>
            <option value="published_at">最新发布</option>
          </select>
          <button className="btn" aria-label="刷新热点" onClick={refresh}>
            <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
        <div className="rd-method">
          <span>筛选出 {result?.total ?? 0} 条 · 页签数字为待处理数</span>
          <label>
            <input
              type="checkbox"
              checked={mock}
              disabled={busy}
              onChange={(e) => setMock(e.target.checked)}
            />
            模拟生成
          </label>
          <span className={mock ? '' : 'rd-danger'}>
            {mock ? '不调用模型' : '调用模型，可能产生费用'}，生成后标为已用，不发邮件
          </span>
        </div>
        {error ? (
          <div className="empty" role="alert">
            {error}{' '}
            <button className="btn small" onClick={refresh}>
              重试
            </button>
          </div>
        ) : !result ? (
          <div className="empty">正在读取热点…</div>
        ) : !result.items.length ? (
          <div className="empty rd-empty">
            <Inbox size={30} />
            <h3>这里还没有符合条件的热点</h3>
            <p>调整筛选条件、勾选上方来源采集，或将看到的文章和热评粘贴进来。</p>
            <button className="btn small" onClick={() => setPasting(true)}>
              <ClipboardPlus size={15} />
              收录一条素材
            </button>
          </div>
        ) : (
          result.items.map((item) => (
            <RadarItem
              key={item.id}
              item={item}
              busy={busy || loading}
              generate={(key) => generate(item.id, key)}
              update={(state) => update(item, state)}
              remove={() => setDeleting(item)}
            />
          ))
        )}
        {!error && totalPages > 1 && (
          <div className="rd-pager">
            <button
              className="btn small"
              disabled={page === 1 || loading}
              onClick={() => goTo(page - 1)}
            >
              <ChevronLeft size={14} />
              上一页
            </button>
            <span>
              {page} / {totalPages}
            </span>
            <button
              className="btn small"
              disabled={page >= totalPages || loading}
              onClick={() => goTo(page + 1)}
            >
              下一页
              <ChevronRight size={14} />
            </button>
          </div>
        )}
      </section>
      {active && pasting && <ClipForm close={() => setPasting(false)} saved={collected} />}
      {active && deleting && (
        <Modal title="删除热点素材？" onClose={() => setDeleting(undefined)} width={460}>
          <p className="rd-delete">将永久删除《{deleting.title}》及其热评，已生成的稿件会保留。</p>
          <div className="rd-actions">
            <button className="btn" onClick={() => setDeleting(undefined)}>
              取消
            </button>
            <button className="btn danger" onClick={() => update(deleting)}>
              确认删除
            </button>
          </div>
        </Modal>
      )}
    </div>
  )
}
