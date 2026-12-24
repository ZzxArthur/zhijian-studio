import { useCallback, useEffect, useRef, useState } from 'react'
import { Globe, ImagePlus, Search, Sparkles, Trash2, Upload } from 'lucide-react'
import { api, Modal, toast } from './shared'
import './photos.css'

type CategoryInfo = { id: string; label: string; count: number }
type PhotoItem = {
  id: string
  rel_path: string
  category: string
  category_label: string
  title: string
  tags: string[]
  source: string
  url: string
  created_at: string
}
type PhotoPayload = {
  total: number
  counts: Record<string, number>
  categories: CategoryInfo[]
  items: PhotoItem[]
}

const PRESETS: Array<{ label: string; query: string; category: string }> = [
  { label: '深夜街头', query: 'tokyo night street neon', category: 'city_night' },
  { label: '咖啡馆窗边', query: 'coffee shop window aesthetic', category: 'cafe_desk' },
  { label: '复古胶片街景', query: 'vintage film street sunset', category: 'nostalgia' },
  { label: '职场与桌面', query: 'minimalist desk laptop coffee', category: 'workplace' },
  { label: '海边与雨窗', query: 'rainy window sunset ocean', category: 'nature_calm' },
  { label: '生活烟火气', query: 'cozy food cat street market', category: 'life_daily' },
]

export default function Photos({ onChange }: { onChange?: () => void }) {
  const [data, setData] = useState<PhotoPayload>()
  const [category, setCategory] = useState<string>('')
  const [q, setQ] = useState('')
  const [uploadCat, setUploadCat] = useState('city_night')
  const [uploadTags, setUploadTags] = useState('')
  const [uploading, setUploading] = useState(false)
  const [dragOver, setDragOver] = useState(false)

  const [fetchQuery, setFetchQuery] = useState('night street rain')
  const [fetchCat, setFetchCat] = useState('city_night')
  const [fetchCount, setFetchCount] = useState(8)
  const [fetching, setFetching] = useState(false)
  const [seeding, setSeeding] = useState(false)
  const [preview, setPreview] = useState<PhotoItem>()
  const fileInput = useRef<HTMLInputElement>(null)

  const load = useCallback(async () => {
    const params = new URLSearchParams()
    if (category) params.set('category', category)
    if (q.trim()) params.set('q', q.trim())
    const query = params.toString()
    const res = await api<PhotoPayload>('/api/photos' + (query ? '?' + query : ''))
    setData(res)
  }, [category, q])

  useEffect(() => {
    void load().catch((e) => toast((e as Error).message, 'error'))
  }, [load])

  async function handleFiles(files: FileList | null) {
    if (!files || !files.length) return
    setUploading(true)
    try {
      const fd = new FormData()
      fd.append('category', uploadCat)
      fd.append('tags', uploadTags)
      Array.from(files).forEach((f) => fd.append('files', f))
      const res = await api<{ added: number; skipped: number }>('/api/photos/upload', {
        method: 'POST',
        body: fd,
      })
      toast(`已上传 ${res.added} 张实拍照片${res.skipped ? `（跳过 ${res.skipped} 张重复）` : ''}`)
      await load()
      onChange?.()
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setUploading(false)
      if (fileInput.current) fileInput.current.value = ''
    }
  }

  async function handleFetch() {
    if (!fetchQuery.trim()) return
    setFetching(true)
    try {
      const res = await api<{ added: number; skipped: number }>('/api/photos/fetch', {
        method: 'POST',
        body: JSON.stringify({ query: fetchQuery.trim(), category: fetchCat, count: fetchCount }),
      })
      toast(
        res.added > 0
          ? `已从免版权实拍库拉取 ${res.added} 张新照片`
          : `本次未新增照片（跳过 ${res.skipped} 张重复或换个英文关键词试试）`,
        res.added > 0 ? 'success' : 'error',
      )
      await load()
      onChange?.()
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setFetching(false)
    }
  }

  async function handleSeed() {
    setSeeding(true)
    try {
      const res = await api<{ added: number; skipped: number }>('/api/photos/seed', {
        method: 'POST',
      })
      toast(`种子图库检查完成：新增 ${res.added} 张，已有 ${res.skipped} 张`)
      await load()
      onChange?.()
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setSeeding(false)
    }
  }

  async function handleDelete(item: PhotoItem) {
    try {
      await api('/api/photos/' + encodeURIComponent(item.id), { method: 'DELETE' })
      toast('已删除照片')
      await load()
      onChange?.()
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }

  const cats = data?.categories || []

  return (
    <div className="ph-page">
      <div className="ph-top">
        <section className="ph-card">
          <h2>
            <ImagePlus size={18} />
            上传自己的实拍照片
          </h2>
          <p className="ph-sub">
            使用「电影字幕 / 拍立得 / 摄影杂志 / 毛玻璃 / 街头纪实 / 大片封面」6 套写实模板时，系统会自动按文章情绪匹配这里的实拍照片，且多页不重复。
          </p>
          <div className="ph-row">
            <select value={uploadCat} onChange={(e) => setUploadCat(e.target.value)}>
              {cats.map((c) => (
                <option key={c.id} value={c.id}>
                  归类到：{c.label}
                </option>
              ))}
            </select>
            <input
              type="text"
              className="ph-grow"
              placeholder="可选标签（逗号分隔，如：胶片, 地铁）"
              value={uploadTags}
              onChange={(e) => setUploadTags(e.target.value)}
            />
          </div>
          <div
            className={'ph-drop ' + (dragOver ? 'over' : '')}
            onClick={() => fileInput.current?.click()}
            onDragOver={(e) => {
              e.preventDefault()
              setDragOver(true)
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragOver(false)
              void handleFiles(e.dataTransfer.files)
            }}
          >
            <Upload size={20} />
            <span>{uploading ? '正在保存照片…' : '点击选择或把手机/本地实拍照片拖到这里（支持多选）'}</span>
            <input
              ref={fileInput}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              multiple
              hidden
              onChange={(e) => void handleFiles(e.target.files)}
            />
          </div>
        </section>

        <section className="ph-card">
          <h2>
            <Globe size={18} />
            一键联网扩充实拍照片库（Openverse 免版权）
          </h2>
          <p className="ph-sub">
            输入场景关键词（英文命中率最高），一次拉取多张真实摄影作品存到本地 <code>data/photos/</code>，离线也能极速排版。
          </p>
          <div className="ph-chips">
            {PRESETS.map((p) => (
              <button
                key={p.label}
                type="button"
                className="ph-chip"
                onClick={() => {
                  setFetchQuery(p.query)
                  setFetchCat(p.category)
                }}
              >
                {p.label}
              </button>
            ))}
          </div>
          <div className="ph-row">
            <input
              type="text"
              className="ph-grow"
              placeholder="关键词，如 night street / coffee shop"
              value={fetchQuery}
              onChange={(e) => setFetchQuery(e.target.value)}
            />
            <select value={fetchCat} onChange={(e) => setFetchCat(e.target.value)}>
              {cats.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
            <select value={fetchCount} onChange={(e) => setFetchCount(Number(e.target.value))}>
              {[4, 8, 12, 16].map((n) => (
                <option key={n} value={n}>
                  {n} 张
                </option>
              ))}
            </select>
            <button type="button" className="btn primary" disabled={fetching} onClick={() => void handleFetch()}>
              {fetching ? '正在拉取…' : '拉取实拍图'}
            </button>
          </div>
          <div className="ph-row">
            <button type="button" className="btn small" disabled={seeding} onClick={() => void handleSeed()}>
              <Sparkles size={14} />
              {seeding ? '正在同步种子库…' : '补齐 36 张精选写实种子图'}
            </button>
            <span className="ph-sub">当前共 {data?.total ?? 0} 张本地实拍照片</span>
          </div>
        </section>
      </div>

      <section className="ph-card">
        <div className="ph-bar">
          <div className="ph-tabs">
            <button
              type="button"
              className={'ph-tab ' + (!category ? 'active' : '')}
              onClick={() => setCategory('')}
            >
              全部 <span>{data?.total ?? 0}</span>
            </button>
            {cats.map((c) => (
              <button
                key={c.id}
                type="button"
                className={'ph-tab ' + (category === c.id ? 'active' : '')}
                onClick={() => setCategory(c.id)}
              >
                {c.label} <span>{c.count}</span>
              </button>
            ))}
          </div>
          <div className="ph-row">
            <Search size={15} />
            <input
              type="text"
              placeholder="搜照片标题或标签"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
        </div>

        {!data?.items.length ? (
          <div className="empty">当前分类暂无照片，可以直接拖图上传，或点击上方「拉取实拍图」扩充。</div>
        ) : (
          <div className="ph-grid">
            {data.items.map((item) => (
              <article key={item.id} className="ph-item">
                <div className="ph-thumb" onClick={() => setPreview(item)}>
                  <img src={item.url} alt={item.title} loading="lazy" />
                  <button
                    type="button"
                    className="ph-del"
                    title="删除照片"
                    onClick={(e) => {
                      e.stopPropagation()
                      void handleDelete(item)
                    }}
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
                <div className="ph-meta">
                  <strong title={item.title}>{item.title}</strong>
                  <span className="ph-badge">{item.category_label}</span>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      {preview && (
        <Modal title={`${preview.title} · ${preview.category_label}`} onClose={() => setPreview(undefined)} width={680}>
          <img className="ph-lightbox" src={preview.url} alt={preview.title} />
        </Modal>
      )}
    </div>
  )
}
