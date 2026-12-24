import { useEffect, useState } from 'react'
import {
  ArrowRight,
  BookOpen,
  Bookmark,
  ChevronLeft,
  ChevronRight,
  Copy,
  Dices,
  LayoutGrid,
  Quote,
  Scale,
  CalendarDays,
  CircleHelp,
  List,
  MessagesSquare,
  Pencil,
  Plus,
  Search,
  Trash2,
} from 'lucide-react'
import { api, copy, Modal, styles, toast, type Style } from './shared'
import { CardSample, StyleOptions } from './TemplateGallery'
import './ideas.css'

export const kinds = {
  discussion: '讨论话题',
  philosophy: '哲理短句',
  rebuttal: '观点交锋',
  story: '故事情节',
}
const prompts = {
  discussion: '讨论背景',
  philosophy: '生活例子',
  rebuttal: '反方理由或反例',
  story: '故事梗概',
}
const icons = { discussion: MessagesSquare, philosophy: Quote, rebuttal: Scale, story: BookOpen }
type Shelf = {
  items: Idea[]
  counts: Record<string, number>
  total: number
  page: number
  day: string
  tags: string[]
  auto: boolean
  growth: { added: number; status: string } | null
}
export type Idea = {
  id: number
  kind: keyof typeof kinds
  title: string
  summary: string
  question: string
  tags: string[]
  style: Style
  favorite: boolean
}
const blank: Idea = {
  id: 0,
  kind: 'discussion',
  title: '',
  summary: '',
  question: '',
  tags: [],
  style: 'debate',
  favorite: false,
}
const pageSize = 8

function IdeaForm({
  idea,
  close,
  save,
  busy,
}: {
  idea: Idea
  close: () => void
  save: (item: Idea) => void
  busy: boolean
}) {
  const [draft, setDraft] = useState(idea)
  const [tags, setTags] = useState(idea.tags.join('，'))
  return (
    <Modal title={idea.id ? '编辑选题' : '新增选题'} onClose={close} width={590}>
      <form
        className="idea-editor"
        onSubmit={(event) => {
          event.preventDefault()
          const items = [...new Set(tags.split(/[，,\s#]+/).filter(Boolean))]
          if (items.length > 8) return toast('最多填写 8 个标签。', 'error')
          save({ ...draft, tags: items })
        }}
      >
        <div className="grid grid-cols-2 gap-4">
          <label className="field">
            <span>题材类型</span>
            <select
              value={draft.kind}
              onChange={(e) => setDraft({ ...draft, kind: e.target.value as Idea['kind'] })}
            >
              <option value="discussion">讨论话题</option>
              <option value="philosophy">哲理短句</option>
              <option value="rebuttal">观点交锋</option>
              <option value="story">故事情节（虚构）</option>
            </select>
          </label>
          <label className="field">
            <span>推荐模板</span>
            <select
              value={draft.style}
              onChange={(e) => setDraft({ ...draft, style: e.target.value as Style })}
            >
              <StyleOptions />
            </select>
          </label>
        </div>
        <label className="field">
          <span>
            {draft.kind === 'rebuttal'
              ? '待辩主张'
              : draft.kind === 'philosophy'
                ? '哲理短句'
                : '选题标题'}
          </span>
          <input
            required
            maxLength={40}
            value={draft.title}
            onChange={(e) => setDraft({ ...draft, title: e.target.value })}
            placeholder="一句话概括选题"
          />
        </label>
        <label className="field">
          <span>
            {prompts[draft.kind]} <small>{draft.summary.length} / 300</small>
          </span>
          <textarea
            required
            rows={5}
            maxLength={300}
            value={draft.summary}
            onChange={(e) => setDraft({ ...draft, summary: e.target.value })}
            placeholder="写下具体场景、人物和他们面临的选择"
          />
        </label>
        <label className="field">
          <span>讨论问题</span>
          <input
            required
            maxLength={60}
            value={draft.question}
            onChange={(e) => setDraft({ ...draft, question: e.target.value })}
            placeholder="你最想听到读者对哪个问题的回答？"
          />
        </label>
        <label className="field">
          <span>
            标签 <small>选填</small>
          </span>
          <input
            value={tags}
            onChange={(e) => setTags(e.target.value)}
            placeholder="用逗号隔开，如职场、沟通"
          />
        </label>
        <div className="flex justify-end gap-3 mt-2">
          <button className="btn" type="button" onClick={close}>
            取消
          </button>
          <button className="btn primary" disabled={busy}>
            保存选题
          </button>
        </div>
      </form>
    </Modal>
  )
}

export default function Ideas({ selected, select }: { selected?: Idea; select: (i?: Idea) => void }) {
  const [shelf, setShelf] = useState<Shelf>()
  const [revision, refresh] = useState(0)
  const [explain, showExplain] = useState(false)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [tag, setTag] = useState('')
  const [filter, setFilter] = useState('daily')
  const [list, setList] = useState(false)
  const [position, setPosition] = useState(0)
  const [busy, setBusy] = useState(false)
  const [detail, setDetail] = useState<Idea>()
  const [edit, setEdit] = useState<Idea>()
  const [remove, setRemove] = useState<Idea>()
  const path =
    '/api/ideas/browse?' +
    new URLSearchParams({ q: query, tag, scope: filter, page: String(position + 1) })
  function reload() {
    refresh((n) => n + 1)
  }
  useEffect(() => {
    let active = true
    const timer = window.setTimeout(
      () => {
        api<Shelf>(path)
          .then((data) => {
            if (!active) return
            setShelf(data)
            setError('')
          })
          .catch((e) => {
            if (active) setError(e.message)
          })
      },
      query ? 180 : 0,
    )
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [path, revision])
  useEffect(() => {
    if (!shelf) return
    const nextDay = Date.parse(shelf.day + 'T00:00:00+08:00') + 86400000
    const delay = shelf.growth?.status === 'running' ? 4000 : Math.max(1000, nextDay - Date.now() + 1000)
    const timer = window.setTimeout(reload, delay)
    return () => clearTimeout(timer)
  }, [shelf])
  async function random() {
    try {
      const result = await api<Shelf>(path + '&surprise=true')
      setDetail(result.items[0])
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }

  function clear() {
    setTag('')
    setQuery('')
    setFilter('all')
    setPosition(0)
  }
  function pick(item: Idea) {
    select(item)
    location.hash = 'today'
    toast('已带入选题和推荐模板，可在工作台调整')
  }
  async function save(item: Idea, favoriteOnly = false) {
    const { id, ...data } = item
    setBusy(true)
    try {
      const next = await api<Idea>(id ? '/api/ideas/' + id : '/api/ideas', {
        method: id ? 'PUT' : 'POST',
        body: JSON.stringify(data),
      })
      reload()
      if (selected?.id === id) select(next)
      if (detail?.id === id) setDetail(next)
      if (!favoriteOnly) {
        setEdit(undefined)
        if (!id) {
          clear()
          setDetail(next)
        } else if (tag && !next.tags.includes(tag)) setTag('')
        toast('选题已保存')
      } else toast(next.favorite ? '已收藏' : '已取消收藏')
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setBusy(false)
    }
  }
  async function deleteItem(item: Idea) {
    setBusy(true)
    try {
      await api('/api/ideas/' + item.id, { method: 'DELETE' })
      reload()
      if (selected?.id === item.id) select(undefined)
      if (tag && item.tags.includes(tag)) setTag('')
      setRemove(undefined)
      toast('已删除选题')
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setBusy(false)
    }
  }
  function bookmark(item: Idea) {
    const title = item.favorite ? '取消收藏' : '收藏选题'
    return (
      <button
        className="icon-btn idea-star"
        aria-pressed={item.favorite}
        disabled={busy}
        aria-label={title}
        title={title}
        onClick={() => save({ ...item, favorite: !item.favorite }, true)}
      >
        <Bookmark size={18} fill={item.favorite ? 'currentColor' : 'none'} />
      </button>
    )
  }

  if (error)
    return (
      <div role="alert" className="alert-bar">
        {error}
        <button className="btn small" onClick={reload}>
          重试
        </button>
      </div>
    )
  if (!shelf) return <div className="empty panel">正在整理选题…</div>
  const { items: slice, total, counts, tags } = shelf
  const pages = Math.ceil(total / pageSize)
  const page = shelf.page - 1
  const tabs = { daily: '今日推荐', all: '全部', ...kinds, favorite: '收藏' }
  const status = shelf.growth?.status
  return (
    <section className="idea-library">
      <div className="idea-actions">
        <button className="btn" disabled={!total} onClick={random}>
          <Dices size={17} />
          随机看看
        </button>
        <button className="btn primary" onClick={() => setEdit(blank)}>
          <Plus size={17} />
          新增选题
        </button>
      </div>
      <div className="idea-banner">
        <CalendarDays size={16} />
        <span>
          本地共 <b>{counts.all.toLocaleString('zh-CN')}</b> 条
        </span>
        <span>每天轮换 {counts.daily} 条</span>
        <button onClick={() => showExplain(true)}>
          {status === 'done'
            ? '今日新增 ' + shelf.growth?.added + ' 条'
            : status === 'failed'
              ? '今日扩库失败'
              : status === 'running'
                ? '正在扩库…'
                : shelf.auto
                  ? 'AI 自动扩库已开'
                  : 'AI 自动扩库未开启'}
          <CircleHelp size={14} />
        </button>
      </div>
      {explain && (
        <Modal title="选题库每天怎么更新？" onClose={() => showExplain(false)}>
          <div className="guide-copy">
            <h3>每天推荐</h3>
            <p>按北京时间，每类从本地库轮换两条。同一天题库不变时推荐不变。离线可用，不调用模型。</p>
            <h3>手动积累</h3>
            <p>点击「新增选题」随时保存。收藏、修改和新增都在本机，点击「全部」可按新到旧查看。</p>
            <h3>AI 自动扩库 · {shelf.auto ? '已开启' : '已关闭'}</h3>
            <p>
              要每天增加新题，请在项目 .env 配好模型并设置 <code>IDEAS_DAILY_AI=1</code>
              ，重启服务。服务启动时及每天零点检查，每天最多尝试一批 8
              条。会发送近期关注和禁用话题，可能产生模型费用。关闭期间不补跑。
            </p>
            <p>按标题或正文去重并过滤禁用话题，实际入库可能少于 8 条。扩库不发邮件，也不改动旧记录。</p>
          </div>
        </Modal>
      )}
      <div className="idea-tabs" role="group" aria-label="题材类型">
        {Object.entries(tabs).map(([id, label]) => (
          <button
            key={id}
            aria-pressed={filter === id}
            onClick={() => {
              setFilter(id)
              if (id === 'daily') {
                setQuery('')
                setTag('')
              }
              setPosition(0)
            }}
          >
            {label}
            <small>{counts[id]}</small>
          </button>
        ))}
      </div>
      <div className="idea-tools">
        <div className="input-icon">
          <Search size={17} />
          <input
            type="search"
            aria-label="搜索选题"
            placeholder="搜索标题、标签、内容或 #编号"
            maxLength={100}
            value={query}
            onChange={(e) => {
              if (filter === 'daily') setFilter('all')
              setQuery(e.target.value)
              setPosition(0)
            }}
          />
        </div>
        <select
          aria-label="按标签筛选"
          value={tag}
          onChange={(e) => {
            if (filter === 'daily') setFilter('all')
            setTag(e.target.value)
            setPosition(0)
          }}
        >
          <option value="">全部标签</option>
          {tags.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
        <span className="muted" aria-live="polite">
          共 {total} 条
        </span>
        <div className="segmented">
          <button aria-label="卡片视图" className={list ? '' : 'active'} onClick={() => setList(false)}>
            <LayoutGrid size={16} />
          </button>
          <button aria-label="列表视图" className={list ? 'active' : ''} onClick={() => setList(true)}>
            <List size={17} />
          </button>
        </div>
      </div>
      {total === 0 ? (
        <div className="empty panel">
          <BookOpen size={28} />
          {counts.all
            ? filter === 'favorite' && !counts.favorite
              ? '点选题右上角的书签，把感兴趣的选题收在这里。'
              : '没有匹配的选题，试试其他关键词或标签。'
            : '还没有选题，点击「新增选题」写下第一个构想。'}
          {!!counts.all && (
            <button className="btn small" onClick={clear}>
              查看全部
            </button>
          )}
        </div>
      ) : (
        <div className={'idea-grid' + (list ? ' compact' : '')}>
          {slice.map((item) => {
            const Icon = icons[item.kind]
            return (
              <article className={'idea-tile panel ' + item.kind} key={item.id}>
                {!list && (
                  <button
                    className="idea-cover"
                    aria-label={'预览' + item.title}
                    onClick={() => setDetail(item)}
                  >
                    <CardSample
                      key={item.kind + item.title + item.question}
                      style={item.style}
                      fallbackTitle={item.title}
                      ideaId={item.id}
                    />
                  </button>
                )}
                <div className="idea-content">
                  <div className="idea-top">
                    <span>
                      <Icon size={14} />
                      {kinds[item.kind]}
                    </span>
                    <small>#{String(item.id).padStart(2, '0')}</small>
                    {bookmark(item)}
                  </div>
                  <button className="idea-heading" onClick={() => setDetail(item)}>
                    <strong>{item.title}</strong>
                    <span>{item.summary}</span>
                  </button>
                  <div className="idea-bottom">
                    <div className="idea-tags">
                      {item.tags.map((t) => (
                        <button
                          key={t}
                          onClick={() => {
                            if (filter === 'daily') setFilter('all')
                            setTag(t)
                            setPosition(0)
                          }}
                        >
                          #{t}
                        </button>
                      ))}
                    </div>
                    <button className="pick-link" onClick={() => pick(item)}>
                      用这个选题
                      <ArrowRight size={15} />
                    </button>
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      )}
      {pages > 1 && (
        <div className="idea-paging">
          <button
            className="icon-btn"
            aria-label="上一页"
            disabled={!page}
            onClick={() => {
              setPosition(page - 1)
              window.scrollTo(0, 0)
            }}
          >
            <ChevronLeft size={17} />
          </button>
          <select
            aria-label="跳转页码"
            value={page}
            onChange={(e) => {
              setPosition(Number(e.target.value))
              window.scrollTo(0, 0)
            }}
          >
            {Array.from({ length: pages }, (_, i) => (
              <option value={i} key={i}>
                {i + 1} / {pages}
              </option>
            ))}
          </select>
          <button
            className="icon-btn"
            aria-label="下一页"
            disabled={page + 1 >= pages}
            onClick={() => {
              setPosition(page + 1)
              window.scrollTo(0, 0)
            }}
          >
            <ChevronRight size={17} />
          </button>
        </div>
      )}
      {detail && !edit && !remove && (
        <Modal
          width={730}
          title={(detail.kind === 'story' ? '虚构故事' : kinds[detail.kind]) + ' · #' + detail.id}
          onClose={() => setDetail(undefined)}
        >
          <div className="idea-detail">
            <div>
              <CardSample style={detail.style} ideaId={detail.id} fallbackTitle={detail.title} />
              <div className="muted mt-3 text-center text-sm">推荐模板 · {styles[detail.style]}</div>
            </div>
            <div>
              <h2>{detail.title}</h2>
              <div className="idea-tags">
                {detail.tags.map((t) => (
                  <span key={t}>#{t}</span>
                ))}
              </div>
              {(detail.kind === 'philosophy' || detail.kind === 'rebuttal') && (
                <div className="idea-context">{prompts[detail.kind]}</div>
              )}
              <p>{detail.summary}</p>
              <blockquote>{detail.question}</blockquote>
            </div>
          </div>
          <div className="idea-foot">
            {bookmark(detail)}
            <button
              className="icon-btn"
              title="复制选题"
              aria-label="复制选题"
              onClick={() => copy([detail.title, detail.summary, detail.question].join('\n\n'), '选题')}
            >
              <Copy size={16} />
            </button>
            <button
              className="icon-btn"
              title="编辑选题"
              aria-label="编辑选题"
              onClick={() => setEdit(detail)}
            >
              <Pencil size={16} />
            </button>
            <button
              className="icon-btn danger"
              title="删除选题"
              aria-label="删除选题"
              onClick={() => setRemove(detail)}
            >
              <Trash2 size={16} />
            </button>
            <button className="btn primary ml-auto" onClick={() => pick(detail)}>
              用这个选题
              <ArrowRight size={16} />
            </button>
          </div>
        </Modal>
      )}
      {edit && <IdeaForm idea={edit} save={save} busy={busy} close={() => setEdit(undefined)} />}
      {remove && (
        <Modal title="删除选题" onClose={() => setRemove(undefined)}>
          <p>确认从选题库删除《{remove.title}》？已生成的历史稿件会保留。</p>
          <div className="flex justify-end gap-3 mt-6">
            <button className="btn" onClick={() => setRemove(undefined)}>
              取消
            </button>
            <button
              className="btn danger"
              disabled={busy}
              onClick={() => {
                setDetail(undefined)
                deleteItem(remove)
              }}
            >
              确认删除
            </button>
          </div>
        </Modal>
      )}
    </section>
  )
}
