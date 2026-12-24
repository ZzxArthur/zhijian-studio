import { useEffect, useState, type FormEvent } from 'react'
import {
  ArrowDownWideNarrow,
  ArrowUpNarrowWide,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Copy,
  FileUp,
  PencilLine,
  Plus,
  RotateCcw,
  Search,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { api, copy, Modal, toast } from './shared'
import './vault.css'

const categories = { nostalgia: '怀旧', funny: '搞笑', philosophy: '哲理', quote: '金句' }
type Category = keyof typeof categories
const categoryKeys = Object.keys(categories) as Category[]
type Note = {
  id: number
  category: Category
  title: string
  content: string
  tags: string[]
  mood: string
  source: string
  era_or_year: string
  created_at: string
  used_count: number
  last_used_at: string | null
}
type List = {
  items: Note[]
  total: number
  counts: Record<Category, number>
  unused: number
  tags: string[]
}
type Preview = {
  total: number
  new: number
  duplicates: number
  items: Pick<Note, 'title' | 'category'>[]
}
type Action =
  { kind: 'edit'; item?: Note } | { kind: 'delete' | 'reset'; item: Note } | { kind: 'import' }
const initial = { page: 1, q: '', category: '', tag: '', sort: 'created_at', order: 'desc' }
const pageSize = 6
const endpoint = '/api/vault'

export default function Vault({ onChange }: { onChange: () => void }) {
  const [filter, setFilter] = useState(initial)
  const [data, setData] = useState<List>()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [action, setAction] = useState<Action>()
  const [revision, setRevision] = useState(0)
  const { page, q, tag, sort, order, category } = filter
  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const count = data ? Object.values(data.counts).reduce((a, b) => a + b, 0) : 0
  const filterBy = (fields: Partial<typeof initial>) => setFilter({ ...filter, page: 1, ...fields })

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    const params = new URLSearchParams({ sort, order, page: String(page), page_size: String(pageSize) })
    if (category) params.set('category', category)
    if (tag) params.set('tag', tag)
    if (q.trim()) params.set('q', q.trim())
    const timer = window.setTimeout(
      async () => {
        try {
          const result = await api<List>(endpoint + '?' + params)
          if (!active) return
          const last = Math.max(1, Math.ceil(result.total / pageSize))
          if (page > last) setFilter((current) => ({ ...current, page: last }))
          else setData(result)
        } catch (e) {
          if (active) setError((e as Error).message)
        } finally {
          if (active) setLoading(false)
        }
      },
      q ? 180 : 0,
    )
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [page, category, q, tag, sort, order, revision])

  const finish = (message: string) => {
    if (action?.kind === 'import' || (action?.kind === 'edit' && !action.item)) setFilter(initial)
    setRevision((i) => i + 1)
    setAction(undefined)
    onChange()
    toast(message)
  }

  return (
    <>
      <section className="vault-page">
        <div className="vault-head">
          <span className="muted">
            {data ? (
              <>
                共 <b>{count}</b> 条语料，<b>{data.unused}</b> 条尚未使用
              </>
            ) : (
              '个人素材与摘录'
            )}
          </span>
          <div className="flex gap-2">
            <button className="btn" onClick={() => setAction({ kind: 'import' })}>
              <Upload size={16} />
              批量导入
            </button>
            <button className="btn primary" onClick={() => setAction({ kind: 'edit' })}>
              <Plus size={17} />
              新增语料
            </button>
          </div>
        </div>

        <div className="panel vault-list">
          <div className="vault-tabs" aria-label="按分类筛选">
            <button aria-pressed={!category} onClick={() => filterBy({ category: '' })}>
              全部 <span>{count}</span>
            </button>
            {categoryKeys.map((key) => (
              <button
                key={key}
                aria-pressed={category === key}
                onClick={() => filterBy({ category: key })}
              >
                {categories[key]} <span>{data?.counts[key] ?? 0}</span>
              </button>
            ))}
          </div>
          <div className="vault-filters">
            <div className="vault-search">
              <Search size={16} />
              <input
                aria-label="搜索语料"
                placeholder="搜索标题、正文、来源或标签"
                value={q}
                onChange={(e) => filterBy({ q: e.target.value })}
              />
              {q && (
                <button aria-label="清空搜索" className="icon-btn" onClick={() => filterBy({ q: '' })}>
                  <X size={15} />
                </button>
              )}
            </div>
            <select
              aria-label="标签筛选"
              value={tag}
              onChange={(e) => filterBy({ tag: e.target.value })}
            >
              <option value="">全部标签</option>
              {tag && !data?.tags.includes(tag) && <option>{tag}</option>}
              {data?.tags.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
            <div className="vault-sort">
              <select
                aria-label="排序依据"
                value={sort}
                onChange={(e) => filterBy({ sort: e.target.value })}
              >
                <option value="created_at">创建时间</option>
                <option value="used_count">使用次数</option>
                <option value="last_used_at">最近使用</option>
              </select>
              <button
                className="btn"
                aria-label={order === 'desc' ? '切换为升序' : '切换为降序'}
                title={order === 'desc' ? '当前降序，点击升序' : '当前升序，点击降序'}
                onClick={() => filterBy({ order: order === 'desc' ? 'asc' : 'desc' })}
              >
                {order === 'desc' ? <ArrowDownWideNarrow size={17} /> : <ArrowUpNarrowWide size={17} />}
              </button>
            </div>
          </div>
          {error ? (
            <div className="empty" role="alert">
              {error}
              <button className="btn" onClick={() => setRevision((i) => i + 1)}>
                重试
              </button>
            </div>
          ) : !data || (loading && !total) ? (
            <div className="empty" role="status">
              正在读取语料…
            </div>
          ) : !total ? (
            <div className="empty">
              {count ? (
                <>
                  没有匹配的语料
                  <button className="btn" onClick={() => setFilter(initial)}>
                    清除筛选
                  </button>
                </>
              ) : (
                <>
                  还没有收录素材
                  <button className="btn" onClick={() => setAction({ kind: 'edit' })}>
                    添加第一条语料
                  </button>
                </>
              )}
            </div>
          ) : (
            <div aria-busy={loading}>
              {data.items.map((n) => (
                <article className="vault-note" key={n.id}>
                  <div className={'vault-kind ' + n.category}>{categories[n.category]}</div>
                  <div className="vault-body">
                    <h3>
                      <button
                        title="查看与编辑全文"
                        onClick={() => setAction({ kind: 'edit', item: n })}
                      >
                        {n.title}
                      </button>
                    </h3>
                    <p>{n.content}</p>
                    <div className="vault-meta">
                      {n.tags.map((t, i) => (
                        <button
                          key={i}
                          aria-pressed={tag === t}
                          onClick={() => filterBy({ tag: tag === t ? '' : t })}
                        >
                          #{t}
                        </button>
                      ))}
                      <span>{[n.source, n.era_or_year, n.mood].filter(Boolean).join(' · ')}</span>
                    </div>
                  </div>
                  <div className="vault-usage">
                    <b>使用 {n.used_count} 次</b>
                    <span>
                      {n.last_used_at
                        ? '上次 ' + n.last_used_at.slice(0, 16).replace('T', ' ')
                        : '尚未使用'}
                    </span>
                  </div>
                  <div className="vault-tools">
                    <button
                      className="icon-btn"
                      aria-label="复制正文"
                      title="复制正文"
                      onClick={() => copy(n.content, '语料正文')}
                    >
                      <Copy size={15} />
                    </button>
                    <button
                      className="icon-btn"
                      aria-label="编辑语料"
                      title="编辑语料"
                      onClick={() => setAction({ kind: 'edit', item: n })}
                    >
                      <PencilLine size={16} />
                    </button>
                    <button
                      className="icon-btn"
                      aria-label="重置使用次数"
                      title="重置使用次数"
                      disabled={!n.used_count && !n.last_used_at}
                      onClick={() => setAction({ kind: 'reset', item: n })}
                    >
                      <RotateCcw size={15} />
                    </button>
                    <button
                      className="icon-btn vault-trash"
                      aria-label="删除语料"
                      title="删除语料"
                      onClick={() => setAction({ kind: 'delete', item: n })}
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                </article>
              ))}
              <footer className="vault-footer">
                <span>共 {total} 条</span>
                <div className="flex items-center gap-3">
                  <button
                    className="icon-btn"
                    aria-label="上一页"
                    disabled={page <= 1}
                    onClick={() => filterBy({ page: page - 1 })}
                  >
                    <ChevronLeft size={16} />
                  </button>
                  <span>
                    {page} / {pages}
                  </span>
                  <button
                    className="icon-btn"
                    aria-label="下一页"
                    disabled={page >= pages}
                    onClick={() => filterBy({ page: page + 1 })}
                  >
                    <ChevronRight size={16} />
                  </button>
                </div>
              </footer>
            </div>
          )}
        </div>
      </section>
      {action && <VaultDialog action={action} close={() => setAction(undefined)} finish={finish} />}
    </>
  )
}

function VaultDialog({
  action,
  close,
  finish,
}: {
  action: Action
  close: () => void
  finish: (message: string) => void
}) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [file, setFile] = useState<File>()
  const [preview, setPreview] = useState<Preview>()
  const [drag, setDrag] = useState(false)
  const { kind } = action
  const item = kind === 'import' ? undefined : action.item
  const title = {
    edit: item ? '编辑语料' : '新增语料',
    import: '批量导入',
    delete: '删除语料',
    reset: '重置使用次数',
  }[kind]
  const selectFile = async (candidate: File | undefined) => {
    if (!candidate || saving) return
    setFile(candidate)
    setPreview(undefined)
    setError('')
    setSaving(true)
    const body = new FormData()
    body.set('file', candidate)
    try {
      setPreview(await api<Preview>(endpoint + '/import', { method: 'POST', body }))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const path = item ? endpoint + '/' + item.id : endpoint
    setError('')
    setSaving(true)
    try {
      if (kind === 'import' && file) {
        const body = new FormData()
        body.set('file', file)
        const result = await api<Preview>(endpoint + '/import?preview=false', { method: 'POST', body })
        finish('已导入 ' + result.new + ' 条，跳过 ' + result.duplicates + ' 条重复语料')
      } else if (kind === 'edit') {
        const fields = Object.fromEntries(new FormData(e.currentTarget))
        await api(path, { method: item ? 'PUT' : 'POST', body: JSON.stringify(fields) })
        finish(item ? '修改已保存' : '已添加语料')
      } else if (kind === 'delete') {
        await api(path, { method: 'DELETE' })
        finish('语料已删除')
      } else if (kind === 'reset') {
        await api(path + '/reset', { method: 'POST' })
        finish('使用次数已重置')
      }
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      title={title}
      onClose={() => {
        if (!saving) close()
      }}
      width={kind === 'edit' ? 610 : 500}
    >
      <form className="vault-dialog" onSubmit={submit}>
        {kind === 'edit' ? (
          <>
            <div className="vault-editor-row">
              <label className="field">
                分类
                <select name="category" defaultValue={item?.category ?? 'nostalgia'}>
                  {categoryKeys.map((k) => (
                    <option value={k} key={k}>
                      {categories[k]}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                标题
                <input
                  name="title"
                  required
                  defaultValue={item?.title}
                  placeholder="给这条素材起个名字"
                />
              </label>
            </div>
            <label className="field">
              正文
              <textarea
                name="content"
                required
                rows={5}
                defaultValue={item?.content}
                placeholder="记下一个故事、一句感悟或一个老梗…"
              />
            </label>
            <label className="field">
              标签
              <input
                name="tags"
                defaultValue={item?.tags.join('，')}
                placeholder="如 童年，磁带，音乐（用逗号分隔）"
              />
            </label>
            <label className="field">
              来源
              <input name="source" defaultValue={item?.source} placeholder="书名、原链接或个人手记" />
            </label>
            <div className="vault-editor-row">
              <label className="field">
                年代
                <input name="era_or_year" defaultValue={item?.era_or_year} placeholder="1990 年代" />
              </label>
              <label className="field">
                情绪
                <input name="mood" defaultValue={item?.mood} placeholder="如 温暖、幽默" />
              </label>
            </div>
            {item && (
              <small className="muted">
                #{item.id}　创建于 {item.created_at.slice(0, 16).replace('T', ' ')}
              </small>
            )}
          </>
        ) : kind === 'import' ? (
          <>
            <label
              className={'vault-drop' + (drag ? ' hovering' : '')}
              onDragOver={(e) => {
                e.preventDefault()
                setDrag(true)
              }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault()
                setDrag(false)
                selectFile(e.dataTransfer.files[0])
              }}
            >
              <input
                aria-label="选择语料文件"
                type="file"
                disabled={saving}
                accept=".json,.csv,.md,.markdown"
                onChange={(e) => {
                  selectFile(e.target.files?.[0])
                  e.target.value = ''
                }}
              />
              <FileUp size={27} />
              <b>{file ? file.name : '拖放到这里，或点击选择文件'}</b>
              <span>JSON、CSV 或 Markdown，使用 UTF-8 编码</span>
            </label>
            {saving && !preview && <p role="status">正在校验语料…</p>}
            {preview && (
              <div className="vault-preview" role="status">
                <b>
                  <CheckCircle2 size={16} />
                  校验通过，共 {preview.total} 条
                </b>
                <p>
                  将新增 {preview.new} 条，跳过重复内容 {preview.duplicates} 条
                </p>
                <ul>
                  {preview.items.map((row, i) => (
                    <li key={i}>
                      <span>{categories[row.category]}</span>
                      {row.title}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        ) : (
          <p>
            {kind === 'delete'
              ? '确定删除《' + item?.title + '》吗？删除后无法恢复。'
              : '将清除《' + item?.title + '》的使用次数与最近使用时间，该语料可立即再次入选。'}
          </p>
        )}
        {error && (
          <p className="vault-error" role="alert">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <button type="button" disabled={saving} className="btn" onClick={close}>
            取消
          </button>
          <button
            className="btn primary"
            type="submit"
            disabled={saving || (kind === 'import' && !preview?.new)}
          >
            {saving
              ? '处理中…'
              : { edit: '保存语料', import: '确认导入', delete: '确认删除', reset: '确认重置' }[kind]}
          </button>
        </div>
      </form>
    </Modal>
  )
}
