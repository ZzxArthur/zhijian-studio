import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  ArrowDown, BookOpenText, CalendarClock, ChevronLeft, ChevronRight, ClipboardPaste, ExternalLink,
  FileUp, GraduationCap, Heart, MessageCircle, PencilLine, Plus, Radar, RefreshCw,
  Save, Search, Sparkles, Trash2, X,
} from 'lucide-react'
import { api, Modal, toast } from './shared'
import './skills.css'

const platforms = { xiaohongshu: '小红书', douyin: '抖音', wechat: '微信公众号', zhihu: '知乎' }
const ruleLabels = { opening: '开头', rhythm: '节奏', spacing: '留白', length: '字数', taboos: '禁忌' }
type Platform = keyof typeof platforms
type Sample = {
  id: number
  platform: Platform
  title: string
  body: string
  likes: number
  comments_count: number
  source_url: string
  tags: string[]
  created_at: string
}
type SampleList = { items: Sample[]; counts: Record<Platform, number>; total: number }
type Skill = {
  platform: Platform
  sample_count: number
  updated_at: string
  learned_at: string | null
  title_patterns: { formula: string; example: string }[]
  content_rules: Record<keyof typeof ruleLabels, string>
  preferred_keywords: string[]
  avoid_keywords: string[]
  summary_prompt: string
}
type Books = Record<Platform, Skill | null>
type Action = { kind: 'edit' | 'delete'; sample: Sample } | { kind: 'file' | 'paste' }
type ImportReport = { added: number; duplicates: number; updated: number }
const dailyModes = {
  changed: '入选样本有变化时学习', batch: '累计新增 5 条再学习', collect: '只收录，不自动学习', paused: '暂停每日任务',
}
type DailyMode = keyof typeof dailyModes
type DailyState = ImportReport & { mode: DailyMode; run_at: string | null; failed: number; message: string }
type Daily = { timer_enabled: boolean; platforms: Record<Platform, DailyState> }

const samples = '/api/skills/samples'
const playbooks = '/api/skills/playbooks'
const dailyPath = '/api/skills/daily'
const pageSize = 6
const firstPage = { page: 1, q: '', sort: 'likes' }
const dateText = (date: string) => date.slice(0, 16).replace('T', ' ')
const words = (value: string) => value.split(/[,，、;；\n]/).map((s) => s.trim()).filter(Boolean)

export default function Skills() {
  const [platform, select] = useState<Platform>('xiaohongshu')
  const [filter, setFilter] = useState(firstPage)
  const [data, setData] = useState<SampleList>()
  const [books, setBooks] = useState<Books>()
  const [daily, setDaily] = useState<Daily>()
  const [savingMode, setSavingMode] = useState(false)
  const [loading, setLoading] = useState(true)
  const [learning, setLearning] = useState(false)
  const [error, setError] = useState('')
  const [action, setAction] = useState<Action>()
  const [editing, setEditing] = useState(false)
  const [revision, setRevision] = useState(0)
  const skillPanel = useRef<HTMLElement>(null)
  const { page, q, sort } = filter
  const refresh = () => setRevision((i) => i + 1)
  const count = data?.counts[platform] ?? 0
  const book = books?.[platform]
  const schedule = daily?.platforms[platform]
  const autoLearn = schedule?.mode === 'changed' || schedule?.mode === 'batch'
  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / pageSize))

  useEffect(() => {
    // 从扩展收录样本后返回编辑室，刷新列表和平台计数。
    window.addEventListener('focus', refresh)
    return () => window.removeEventListener('focus', refresh)
  }, [])

  useEffect(() => {
    let active = true
    setError('')
    setLoading(true)
    const params = new URLSearchParams({
      platform, q: q.trim(), sort, order: 'desc', page: String(page), page_size: String(pageSize),
    })
    const timer = window.setTimeout(async () => {
      try {
        const [list, result, plan] = await Promise.all([
          api<SampleList>(samples + '?' + params),
          api<{ playbooks: Books }>(playbooks),
          api<Daily>(dailyPath),
        ])
        if (!active) return
        const last = Math.max(1, Math.ceil(list.total / pageSize))
        if (page > last) setFilter((f) => ({ ...f, page: last }))
        else setData(list)
        setBooks(result.playbooks)
        setDaily(plan)
      } catch (e) {
        if (active) setError((e as Error).message)
      } finally {
        if (active) setLoading(false)
      }
    }, q ? 180 : 0)
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [platform, page, q, sort, revision])

  async function changeMode(mode: DailyMode) {
    if (!autoLearn && (mode === 'changed' || mode === 'batch') && !window.confirm(
      '开启后会自动将入选样本节选发送给当前模型，可能产生费用。学习成功后会更新' + platforms[platform] + '的现有 Skill。确认开启吗？'
    )) return
    setSavingMode(true)
    try {
      const next = await api<DailyState>(dailyPath + '/' + platform, {
        method: 'PUT', body: JSON.stringify({ mode }),
      })
      setDaily(prev => prev && { ...prev, platforms: { ...prev.platforms, [platform]: next } })
      toast(platforms[platform] + '已设置为「' + dailyModes[mode] + '」')
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setSavingMode(false)
    }
  }

  async function learn() {
    if (book && !window.confirm('学习成功后会覆盖当前平台的 Skill，包括手动修改。继续学习吗？')) return
    setLearning(true)
    try {
      const result = await api<Skill>('/api/skills/learn', {
        method: 'POST', body: JSON.stringify({ platform, limit: 50 }),
      })
      setBooks((prev) => prev && { ...prev, [platform]: result })
      toast(platforms[platform] + '已从 ' + result.sample_count + ' 条样本中学习，写稿和雷达已同步')
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setLearning(false)
    }
  }

  return (
    <div className="sl-page">
      <div className="sl-tabs" role="group" aria-label="按平台查看样本">
        {(Object.keys(platforms) as Platform[]).map((key) => {
          const learned = books?.[key]?.learned_at
          return (
            <button
              key={key}
              aria-pressed={platform === key}
              disabled={(learning || savingMode) && key !== platform}
              onClick={() => {
                select(key)
                setFilter(firstPage)
              }}
            >
              {platforms[key]} <span>{data?.counts[key] ?? '—'} 条</span>
              <small title={learned ? dateText(learned) : undefined}>
                {learned ? '上次学习 ' + dateText(learned).slice(5) : books ? '尚未学习' : '读取中…'}
              </small>
            </button>
          )
        })}
      </div>
      {daily && schedule && (
        <section className="panel sl-daily" aria-label="每日样本任务">
          <div>
            <h2>
              <CalendarClock size={18} />
              {platforms[platform]}每日任务
              <span>{!daily.timer_enabled ? '定时器未启用' : schedule.mode === 'paused' ? '已暂停' : '北京时间 07:30'}</span>
            </h2>
            {schedule.run_at && (
              <p className={schedule.failed ? 'sl-failure' : ''} role="status">
                上次运行 {dateText(schedule.run_at).slice(5)} · 新增 {schedule.added} · 更新 {schedule.updated} · 重复 {schedule.duplicates} · {schedule.message}
              </p>
            )}
            {!daily.timer_enabled && <p>在项目目录运行 <code>bash services/install-skills-timer.sh</code> 启用本机定时器。</p>}
            {platform === 'zhihu' ? (
              <p><a href="https://daily.zhihu.com/" target="_blank" rel="noreferrer">知乎日报精选 <ExternalLink size={12} /></a> · 取昨日文章，点赞和评论来自日报。</p>
            ) : (
              <p><a href={'https://www.moyudata.com/hot/' + platform} target="_blank" rel="noreferrer">墨鱼数据公开榜 <ExternalLink size={12} /></a> · 取近 30 天精选中至少 100 赞的标题和可用摘要，榜单可能连续多日相同。</p>
            )}
          </div>
          <label>
            <select aria-label={platforms[platform] + '每日收录与学习'} value={schedule.mode}
              disabled={savingMode || learning} onChange={e => changeMode(e.target.value as DailyMode)}>
              {Object.entries(dailyModes).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
            </select>
            {autoLearn && <small>至少 5 条起，每天最多自动学习一次</small>}
          </label>
        </section>
      )}
      {error && (
        <div role="alert" className="alert-bar">
          {error}
          <button className="btn small" onClick={refresh}>重试</button>
        </div>
      )}
      <div className="sl-columns">
        <section className="panel sl-library">
          <div className="sl-heading">
            <h2><BookOpenText />爆款样本库</h2>
            <button className="sl-jump" onClick={() => skillPanel.current?.scrollIntoView()}>
              平台 Skill <ArrowDown size={14} />
            </button>
            <button className="icon-btn" aria-label="刷新样本" title="刷新样本" onClick={refresh}>
              <RefreshCw size={16} />
            </button>
          </div>
          <div className="sl-options">
            <button className="btn" disabled={learning} onClick={() => setAction({ kind: 'file' })}>
              <FileUp size={16} />导入 CSV / JSON
            </button>
            <button className="btn" disabled={learning} onClick={() => setAction({ kind: 'paste' })}>
              <ClipboardPaste size={16} />手动批量粘贴样本
            </button>
          </div>
          <div className="sl-search">
            <label className="relative">
              <Search size={16} />
              <input
                type="search"
                aria-label="搜索样本"
                placeholder="搜索样本"
                value={q}
                onChange={(e) => setFilter({ ...filter, page: 1, q: e.target.value })}
              />
            </label>
            <select
              aria-label="样本排序"
              value={sort}
              onChange={(e) => setFilter({ ...filter, page: 1, sort: e.target.value })}
            >
              <option value="likes">点赞最多</option>
              <option value="created_at">最新收录</option>
            </select>
          </div>
          {loading ? (
            <div className="empty" role="status">正在读取样本…</div>
          ) : !error && !data?.items.length ? (
            <div className="empty sl-empty">
              {q ? (
                <>
                  没有找到匹配的样本
                  <button className="btn small" onClick={() => setFilter(firstPage)}>清除搜索</button>
                </>
              ) : (
                <>
                  <strong>还没有{platforms[platform]}样本</strong>
                  <p>从上方导入文件或粘贴标题，也可以在{platforms[platform]}页面点击扩展的「批量收进爆款学习库」。</p>
                </>
              )}
            </div>
          ) : !error && data?.items.map((item) => (
            <article key={item.id} className="sl-sample">
              <h3>
                {item.source_url ? (
                  <a href={item.source_url} target="_blank" rel="noreferrer">
                    {item.title} <ExternalLink size={14} />
                  </a>
                ) : item.title}
              </h3>
              {item.body && <p>{item.body}</p>}
              {!!item.tags.length && <div className="sl-tags">{item.tags.join(' · ')}</div>}
              <div className="sl-meta">
                <span title="点赞 / 在看"><Heart size={14} />{item.likes.toLocaleString()}</span>
                <span title="评论"><MessageCircle size={14} />{item.comments_count.toLocaleString()}</span>
                <time title={dateText(item.created_at)}>{item.created_at.slice(0, 10)}</time>
                <button
                  aria-label={'编辑样本 ' + item.title} title="查看与编辑"
                  disabled={learning} className="icon-btn" onClick={() => setAction({ kind: 'edit', sample: item })}
                ><PencilLine size={16} /></button>
                <button
                  aria-label={'删除样本 ' + item.title} title="删除"
                  disabled={learning} className="icon-btn danger" onClick={() => setAction({ kind: 'delete', sample: item })}
                ><Trash2 size={16} /></button>
              </div>
            </article>
          ))}
          {!loading && !error && !!data?.total && (
            <div className="sl-paging">
              <span className="mr-auto">共 {data.total} 条</span>
              <button className="icon-btn" disabled={page <= 1} aria-label="上一页" onClick={() => setFilter({ ...filter, page: page - 1 })}><ChevronLeft size={18} /></button>
              {page} / {pages}
              <button className="icon-btn" disabled={page >= pages} aria-label="下一页" onClick={() => setFilter({ ...filter, page: page + 1 })}><ChevronRight size={18} /></button>
            </div>
          )}
        </section>
        <section ref={skillPanel} className="panel sl-book">
          <div className="sl-heading">
            <h2><GraduationCap />平台爆款 Skill</h2>
            <button className="btn small" disabled={!books || learning || !!error} onClick={() => setEditing(true)}>
              <PencilLine size={14} />{book ? '编辑 Skill' : '手动编写'}
            </button>
          </div>
          <div className="sl-learn">
            {count < 5 && data && (
              <p className="sl-threshold">
                <progress value={count} max="5" aria-label="已收集样本数" />
                还需 {5 - count} 条样本
              </p>
            )}
            <button className="btn primary" disabled={count < 5 || loading || learning || !!error} onClick={learn}>
              <Sparkles size={17} />
              {learning ? 'AI 正在提炼写法…' : '让 AI 从当前样本学习爆款模式'}
            </button>
            {learning && <progress aria-label="正在学习" />}
            <p className="muted" role="status">
              {learning
                ? '正在分析 ' + Math.min(count, 50) + ' 条样本，请稍候。'
                : '按点赞数取前 50 条样本，发送节选给当前模型，可能产生费用。'}
            </p>
          </div>
          {book ? (
            <SkillDetails book={book} />
          ) : books && (
            <div className="sl-intro">
              <h3>学习结果用在哪里？</h3>
              <p>写稿时，AI 会参考本平台的标题公式、写法和相似样本。学习前沿用原有对标范例。</p>
              <a href="#radar"><Radar size={16} />热点雷达</a>
              <p>已学平台的高频主题词和降权词会一起影响热点排序。</p>
            </div>
          )}
        </section>
      </div>
      {action && (
        <SampleDialog
          action={action} platform={platform} close={() => setAction(undefined)}
          done={(message) => {
            if (action.kind === 'file' || action.kind === 'paste') setFilter(firstPage)
            setAction(undefined)
            refresh()
            toast(message)
          }}
        />
      )}
      {editing && (
        <SkillEditor
          platform={platform} book={book} close={() => setEditing(false)}
          saved={(next) => {
            setEditing(false)
            setBooks((prev) => prev && { ...prev, [platform]: next })
            refresh()
            toast(autoLearn ? '已保存手动修改。该平台已切换为只收录，避免自动覆盖。' : 'Skill 已保存，写稿与热点排序将使用新规则')
          }}
        />
      )}
    </div>
  )
}

function SkillDetails({ book }: { book: Skill }) {
  return (
    <div className="sl-details">
      <p className="muted">
        {book.sample_count ? '学习样本 ' + book.sample_count + ' 条' : '手动编写'} · 更新于 {dateText(book.updated_at)}
      </p>
      <section>
        <h3>
          主题偏好
          <a href="#radar"><Radar size={15} />已同步到热点雷达</a>
        </h3>
        <div className="sl-words">
          <b>高频主题词</b>
          {book.preferred_keywords.map((w) => <span key={w}>{w}</span>)}
          {!book.preferred_keywords.length && '暂无'}
        </div>
        <div className="sl-words negative">
          <b>降权词</b>
          {book.avoid_keywords.map((w) => <span key={w}>{w}</span>)}
          {!book.avoid_keywords.length && '暂无'}
        </div>
      </section>
      <section>
        <h3>标题公式</h3>
        <ol>
          {book.title_patterns.map(({ formula, example }, i) => (
            <li key={i}>
              <strong>{formula}</strong>
              <p>{example}</p>
            </li>
          ))}
        </ol>
      </section>
      <section>
        <h3>写法规则</h3>
        <dl>
          {(Object.keys(ruleLabels) as (keyof typeof ruleLabels)[]).map((key) => (
            <div key={key}><dt>{ruleLabels[key]}</dt><dd>{book.content_rules[key]}</dd></div>
          ))}
        </dl>
      </section>
      <section>
        <h3>写稿提示词</h3>
        <p className="sl-prompt">{book.summary_prompt}</p>
      </section>
    </div>
  )
}

function SampleDialog({
  action, platform, close, done,
}: {
  action: Action
  platform: Platform
  close: () => void
  done: (message: string) => void
}) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const { kind } = action
  const sample = 'sample' in action ? action.sample : undefined
  const title = { file: '导入 CSV / JSON', paste: '手动批量粘贴样本', edit: '编辑样本', delete: '删除样本' }[kind]

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setSaving(true)
    setError('')
    try {
      if (sample) {
        const url = samples + '/' + sample.id
        if (kind === 'delete') {
          await api(url, { method: 'DELETE' })
          done('已删除样本')
        } else {
          const record = {
            ...Object.fromEntries(fields), platform, tags: words(String(fields.get('tags'))),
            likes: Number(fields.get('likes')), comments_count: Number(fields.get('comments_count')),
          }
          await api(url, { method: 'PUT', body: JSON.stringify(record) })
          done('样本已保存')
        }
        return
      }
      let body: FormData | string = fields
      if (kind === 'paste') {
        const raw = String(fields.get('text')).trim()
        if (!raw) throw new Error('请至少粘贴一条样本。')
        if (raw.startsWith('[') || raw.startsWith('{')) {
          const parsed = JSON.parse(raw)
          body = JSON.stringify(Array.isArray(parsed) || Array.isArray(parsed?.data) ? parsed : [parsed])
        } else {
          const items = raw.split(/\r?\n/).filter((line) => line.trim()).map((line) => {
            const [title, likes, body, source_url] = line.split('\t')
            return { title, likes: likes || 0, body, source_url }
          })
          body = JSON.stringify(items)
        }
      }
      const result = await api<ImportReport>(samples + '/import?platform=' + platform, {
        method: 'POST', body,
      })
      done('新增 ' + result.added + ' 条，更新 ' + result.updated + ' 条，重复 ' + result.duplicates + ' 条')
    } catch (e) {
      setError(e instanceof SyntaxError ? 'JSON 格式不正确，请检查引号和逗号。' : (e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal title={title + ' · ' + platforms[platform]} width={kind === 'delete' ? 440 : 600} onClose={() => !saving && close()}>
      <form className="sl-form" onSubmit={submit}>
        {sample ? (
          kind === 'delete' ? (
            <p>确认删除《{sample.title}》？已经保存的 Skill 将保留。</p>
          ) : (
            <>
              <label className="field">标题<input name="title" required defaultValue={sample.title} /></label>
              <label className="field">正文或金句<textarea name="body" rows={6} defaultValue={sample.body} /></label>
              <div className="grid grid-cols-2 gap-4">
                <label className="field">点赞 / 在看<input type="number" name="likes" min="0" required defaultValue={sample.likes} /></label>
                <label className="field">评论数<input type="number" name="comments_count" min="0" required defaultValue={sample.comments_count} /></label>
              </div>
              <label className="field">标签<input name="tags" placeholder="多个标签用逗号分开" defaultValue={sample.tags.join('，')} /></label>
              <label className="field">来源链接<input type="url" name="source_url" defaultValue={sample.source_url} /></label>
            </>
          )
        ) : (
          <>
            {kind === 'file' ? (
              <>
                <label className="field">
                  选择 CSV 或 JSON 文件
                  <input type="file" name="file" accept=".csv,.json" required />
                </label>
                <p>可导入 MediaCrawler 等工具的记录。支持标题、正文、点赞、评论数、标签和链接等字段。</p>
              </>
            ) : (
              <label className="field">
                每行一个标题，或粘贴一组 JSON 样本
                <textarea
                  autoFocus required rows={8} name="text"
                  placeholder={'从表格粘贴时按以下顺序用 Tab 分列\n标题　点赞数　正文　来源链接\n\nJSON 格式\n[{"title":"标题","likes":120,"body":"正文"}]'}
                />
                <small>从表格粘贴时按标题、点赞数、正文、链接分列，不含表头。只填标题也可以。</small>
              </label>
            )}
            <p className="muted">未注明平台的样本默认导入{platforms[platform]}。链接相同或同平台标题相同的记录会自动去重。</p>
          </>
        )}
        {error && <p role="alert" className="alert-bar">{error}</p>}
        <footer>
          <button className="btn" type="button" onClick={close} disabled={saving}>取消</button>
          <button className={kind === 'delete' ? 'btn danger' : 'btn primary'} disabled={saving}>
            {saving ? '处理中…' : kind === 'delete' ? '确认删除' : kind === 'edit' ? '保存样本' : '确认导入'}
          </button>
        </footer>
      </form>
    </Modal>
  )
}

function SkillEditor({
  platform, book, close, saved,
}: {
  platform: Platform
  book?: Skill | null
  close: () => void
  saved: (value: Skill) => void
}) {
  const [patterns, setPatterns] = useState(
    () => book?.title_patterns ?? Array.from({ length: 5 }, () => ({ formula: '', example: '' })),
  )
  const [prompt, setPrompt] = useState(book?.summary_prompt ?? '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const length = [...prompt].length
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setSaving(true)
    setError('')
    try {
      const next = await api<Skill>(playbooks + '/' + platform, {
        method: 'PUT',
        body: JSON.stringify({
          title_patterns: patterns,
          content_rules: Object.fromEntries(Object.keys(ruleLabels).map((key) => [key, form.get(key)])),
          preferred_keywords: words(String(form.get('preferred'))),
          avoid_keywords: words(String(form.get('avoid'))),
          summary_prompt: prompt,
        }),
      })
      saved(next)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }
  return (
    <Modal title={'编辑 Skill · ' + platforms[platform]} width={720} onClose={() => !saving && close()}>
      <form className="sl-form" onSubmit={save}>
        <label className="field">
          <span className="flex items-center justify-between">写稿提示词
            <small className={length > 400 ? 'text-red-700' : 'muted'}>{length} / 400 字</small>
          </span>
          <textarea required rows={5} value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="写入生成时直接使用的指令，最多 400 字" />
        </label>
        <div className="sl-keyfields">
          <label className="field">
            高频主题词
            <input name="preferred" defaultValue={book?.preferred_keywords.join('，')} placeholder="用逗号分隔" />
          </label>
          <label className="field">
            降权词
            <input name="avoid" defaultValue={book?.avoid_keywords.join('，')} placeholder="用逗号分隔" />
          </label>
        </div>
        <p className="muted">保存后，主题词和降权词会同步到热点雷达。</p>
        <div className="sl-heading">
          <h3>标题公式与示例 · {patterns.length} / 8</h3>
          <button
            type="button" className="btn small" disabled={patterns.length >= 8}
            onClick={() => setPatterns([...patterns, { formula: '', example: '' }])}
          ><Plus size={14} />新增公式</button>
        </div>
        {patterns.map((pattern, i) => (
          <div key={i} className="sl-pattern">
            <b>{i + 1}</b>
            {(['formula', 'example'] as const).map((key) => (
              <input
                key={key} required value={pattern[key]}
                placeholder={key === 'formula' ? '标题公式' : '示例标题'}
                aria-label={(key === 'formula' ? '标题公式 ' : '示例标题 ') + (i + 1)}
                onChange={(e) => setPatterns(patterns.map((p, j) => j === i ? { ...p, [key]: e.target.value } : p))}
              />
            ))}
            <button
              className="icon-btn" type="button" disabled={patterns.length <= 5}
              onClick={() => setPatterns(patterns.filter((_, j) => j !== i))}
              aria-label={'删除公式 ' + (i + 1)} title="至少保留五条公式"
            ><X size={16} /></button>
          </div>
        ))}
        <h3>写法规则</h3>
        {(Object.keys(ruleLabels) as (keyof typeof ruleLabels)[]).map((key) => (
          <label className="sl-rule" key={key}>
            {ruleLabels[key]}
            <textarea required name={key} rows={2} defaultValue={book?.content_rules[key]} />
          </label>
        ))}
        {length > 400 && <p className="alert-bar">写稿提示词过长，请删减 {length - 400} 字后保存。</p>}
        {error && <p role="alert" className="alert-bar">{error}</p>}
        <footer>
          <button type="button" className="btn" onClick={close} disabled={saving}>取消</button>
          <button className="btn primary" disabled={saving || length > 400}>
            <Save size={16} />{saving ? '正在保存…' : '保存 Skill'}
          </button>
        </footer>
      </form>
    </Modal>
  )
}
