import { useLayoutEffect, useRef, useState } from 'react'
import { Check, Images, Layers } from 'lucide-react'
import { Modal, newStyles, styles, type Style } from './shared'
import type { Card } from './PublishTools'

const pages = { cover: '封面', body: '正文', ending: '结尾' }

const groups: Record<string, Style[]> = {
  写实摄影: ['photo_film', 'photo_polaroid', 'photo_magazine', 'photo_mood', 'photo_split', 'photo_headline'],
  观点解读: ['chess', 'blueprint', 'swiss', 'editorial', 'debate', 'gazette'],
  怀旧故事: ['vinyl', 'pixel', 'cinema', 'retro_paper'],
  东方意境: ['porcelain', 'moonrise', 'ink'],
  自然风景: ['whale', 'botanical', 'postcard', 'coast'],
  轻松日常: ['latte', 'pop_comic', 'playful', 'notebook'],
}

export function StyleOptions({ available, recommended }: { available?: Style[]; recommended?: Style }) {
  return Object.entries(groups).map(([group, ids]) => {
    const choices = ids.filter((s) => !available || available.includes(s))
    return (
      choices.length > 0 && (
        <optgroup label={group} key={group}>
          {choices.map((style) => (
            <option key={style} value={style}>
              {styles[style]}
              {recommended === style ? ' · 推荐' : ''}
            </option>
          ))}
        </optgroup>
      )
    )
  })
}

export function CardSample({
  style,
  ideaId,
  issueId,
  fallbackTitle,
  spark,
  kind = 'cover',
}: {
  style: Style
  ideaId?: number
  issueId?: string
  fallbackTitle?: string
  spark?: Card
  kind?: keyof typeof pages
}) {
  const frame = useRef<HTMLIFrameElement>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'fallback'>('loading')
  const url =
    '/api/templates/' +
    style +
    '?kind=' +
    kind +
    (ideaId ? '&idea_id=' + ideaId : '') +
    (issueId ? '&issue_id=' + encodeURIComponent(issueId) : '')
  useLayoutEffect(() => {
    const el = frame.current!
    const box = el.parentElement!
    function fit() {
      const width = box.getBoundingClientRect().width
      if (width) el.style.transform = 'scale(' + width / 1080 + ')'
    }
    const observer = new ResizeObserver(fit)
    observer.observe(box)
    fit()
    setStatus('loading')
    // iframe 在 HTTP 错误页上同样触发 load。等模板完成字体测量再显示。
    let timer = window.setTimeout(() => {
      el.src = url
      timer = window.setTimeout(() => setStatus('fallback'), 5500)
    }, 4500)
    function ready(event: MessageEvent) {
      if (event.source !== el.contentWindow || !['card-ready', 'card-overflow'].includes(event.data))
        return
      clearTimeout(timer)
      fit()
      setStatus(event.data === 'card-ready' ? 'ready' : 'fallback')
    }
    window.addEventListener('message', ready)
    return () => {
      clearTimeout(timer)
      observer.disconnect()
      window.removeEventListener('message', ready)
    }
  }, [url])
  function previewQuote() {
    if (!spark) return
    frame.current?.contentWindow?.postMessage(
      { type: 'spark-preview', body: spark.body.trim(), color: spark.color },
      '*',
    )
  }
  useLayoutEffect(previewQuote, [spark?.body, spark?.color])
  return (
    <span className="card-sample" data-state={status}>
      {status !== 'ready' && (
        <span className="sample-placeholder">
          <small>{styles[style]}</small>
          <strong>{fallbackTitle || pages[kind]}</strong>
          <small>{status === 'fallback' ? '简版预览' : '排版中…'}</small>
        </span>
      )}
      <iframe
        key={url}
        aria-hidden="true"
        title={styles[style] + pages[kind]}
        ref={frame}
        onLoad={previewQuote}
        tabIndex={-1}
        sandbox="allow-scripts"
        scrolling="no"
        loading="eager"
        src={url}
      />
    </span>
  )
}

export function TemplateGallery({
  available,
  selected,
  choose,
  reset,
  ideaId,
  issueId,
}: {
  available: Style[]
  selected: Style | 'auto'
  choose: (style: Style) => void
  reset: () => void
  ideaId?: number
  issueId?: string
}) {
  const [open, setOpen] = useState(false)
  const [kind, setKind] = useState<keyof typeof pages>('cover')
  const [category, setCategory] = useState('全部')
  const filters: Record<string, Style[]> = {
    全部: available,
    本次新增: available.filter((s) => s in newStyles),
    ...groups,
  }
  const shown = filters[category].filter((style) => available.includes(style))

  return (
    <>
      <button className="pick-link" type="button" onClick={() => setOpen(true)}>
        <Images size={15} />
        预览模板
      </button>
      {open && (
        <Modal title="挑选卡片模板" width={1010} onClose={() => setOpen(false)}>
          <div className="template-controls">
            <div className="segmented">
              {(Object.keys(pages) as (keyof typeof pages)[]).map((k) => (
                <button
                  key={k}
                  type="button"
                  className={kind === k ? 'active' : ''}
                  onClick={() => setKind(k)}
                >
                  {pages[k]}
                </button>
              ))}
            </div>
            <span className="muted">
              {issueId ? '本期卡片' : ideaId ? '选题样稿' : '示例文案'} · 点击样式即可选用
            </span>
            <button
              className="btn small"
              type="button"
              onClick={() => {
                reset()
                setOpen(false)
              }}
            >
              <Layers size={15} />
              {issueId ? '恢复原模板' : ideaId ? '按推荐模板' : '自动匹配'}
            </button>
          </div>
          <div className="template-filters" role="group" aria-label="模板分类">
            {Object.entries(filters).map(([label, ids]) => (
              <button
                type="button"
                key={label}
                aria-pressed={category === label}
                onClick={() => setCategory(label)}
              >
                {label}
                {(label === '全部' || label === '本次新增') && <small>{ids.length}</small>}
              </button>
            ))}
          </div>
          <div className="template-grid" key={category}>
            {shown.map((style) => (
              <button
                type="button"
                key={style}
                aria-pressed={selected === style}
                onClick={() => {
                  choose(style)
                  setOpen(false)
                }}
              >
                <CardSample style={style} ideaId={ideaId} issueId={issueId} kind={kind} />
                <span>
                  {styles[style]} {selected === style && <Check size={15} />}
                </span>
              </button>
            ))}
          </div>
        </Modal>
      )}
    </>
  )
}
