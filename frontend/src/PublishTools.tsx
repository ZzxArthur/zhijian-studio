import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  ChevronDown,
  Copy,
  Check,
  Save,
  Smartphone,
  ArrowLeft,
  ArrowRight,
  Download,
  X,
  ChartColumn,
} from 'lucide-react'
import { Modal, copy, type Issue, type Style } from './shared'
import { PublishPanel } from './Metrics'
import type { Theme } from './WechatArticle'
import RiskCheck from './RiskCheck'

export type Card = { kind: 'cover' | 'body' | 'ending'; title: string; body: string; color?: string }
export type Xhs = {
  titles: string[]
  title_formulas: string[]
  body: string
  hashtags: string[]
  first_comments: string[]
  short_post: string
}

export function CardEditor({
  number,
  card,
  url,
  onClose,
  save,
}: {
  number: number
  card: Card
  url: string
  onClose: () => void
  save: (value: Card) => Promise<void>
}) {
  const [title, setTitle] = useState(card.title)
  const [body, setBody] = useState(card.body)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const label = card.kind === 'ending' ? '结尾金句' : '卡片正文'
  const valid =
    title.trim() &&
    body.trim() &&
    [...title].length <= 20 &&
    [...body].length <= 60 &&
    !/[\r\n]/.test(body)
  return (
    <Modal title={'编辑第 ' + number + ' 张卡片'} width={670} onClose={() => !saving && onClose()}>
      <fieldset disabled={saving} className="ar-card-dialog">
        <figure>
          <img src={url} alt="已保存的卡片" />
          <figcaption>当前版本</figcaption>
        </figure>
        <div>
          <label className="field">
            卡片标题 · {[...title].length}/20
            <input value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <label className="field">
            {label} · {[...body].length}/60
            <textarea rows={4} value={body} onChange={(e) => setBody(e.target.value)} />
          </label>
          {!valid && (
            <p role="alert" className="ar-error">
              请填写单段文字，标题限 20 字，正文限 60 字。
            </p>
          )}
          <RiskCheck
            fields={{ 卡片标题: title, [label]: body }}
            onReplace={(patch) => {
              setTitle(patch.卡片标题 ?? title)
              setBody(patch[label] ?? body)
            }}
          />
          <p className="muted">只重绘本页，同步更新邮件预览和 ZIP。</p>
          {error && (
            <p role="alert" className="ar-error">
              {error}
            </p>
          )}
          <div className="ar-buttons mt-4">
            <button className="btn" onClick={onClose}>
              取消
            </button>
            <button
              className="btn primary"
              disabled={!valid}
              onClick={async () => {
                setSaving(true)
                try {
                  await save({ ...card, title, body })
                  onClose()
                } catch (e) {
                  setError((e as Error).message)
                  setSaving(false)
                }
              }}
            >
              <Save size={15} />
              {saving ? '正在重绘…' : '保存并重绘'}
            </button>
          </div>
        </div>
      </fieldset>
    </Modal>
  )
}

export function Lightbox({
  cards,
  index,
  onChange,
}: {
  cards: string[]
  index: number
  onChange: (n: number | null) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = dialog.current!
    element.showModal()
    return () => element.close()
  }, [])
  const step = (delta: number) => onChange((index + delta + cards.length) % cards.length)
  return (
    <dialog
      className="ar-lightbox"
      ref={dialog}
      aria-label="卡片原图预览"
      onCancel={() => onChange(null)}
      onClick={(e) => {
        if (e.target === dialog.current) onChange(null)
      }}
      onKeyDown={(e) => {
        if (e.key === 'ArrowLeft') step(-1)
        if (e.key === 'ArrowRight') step(1)
      }}
    >
      <img src={cards[index]} alt={'卡片原图 ' + (index + 1)} />
      <div>
        {cards.length > 1 && (
          <>
            <button className="icon-btn" title="上一张" onClick={() => step(-1)}>
              <ArrowLeft size={18} />
            </button>
            <span>
              {index + 1} / {cards.length}
            </span>
            <button className="icon-btn" title="下一张" onClick={() => step(1)}>
              <ArrowRight size={18} />
            </button>
          </>
        )}
        <a className="icon-btn" title="下载原图" href={cards[index]} download>
          <Download size={17} />
        </a>
        <button className="icon-btn" title="关闭预览" onClick={() => onChange(null)}>
          <X size={18} />
        </button>
      </div>
    </dialog>
  )
}

export type Metadata = { summary: string; author: string; original: boolean; theme: Theme }
export type Covers = { title: string; style: Style; lead: string; square: string; zip: string }
export type ExtraPlatforms = {
  douyin?: { caption: string; hashtags: string[]; bgm: string; pinned_comments: string[] } | null
  zhihu?: { question: string; answer: string } | null
  toutiao?: { body: string; image_indices: number[] } | null
  wechat_summary?: string
}
export type Detail = Issue & {
  radar?: { source_name: string; title: string; url: string } | null
  draft: { xhs: Xhs; cards: Card[]; article: { titles: string[] }; extra_platforms?: ExtraPlatforms | null }
  article_md: string
  wechat: Metadata
  covers: Covers | null
  recipient: string
  structure: string
  brand: string
}
export type EditorProps = {
  issue: Detail
  update: (next: Detail) => void
  busy: string
  setBusy: (v: string) => void
  setDirty: (v: boolean) => void
  metricsDirty: boolean
  onMetricsDirty: (v: boolean) => void
  openMetrics: boolean
  active: boolean
}

export function Counter({ text, max, min = 0 }: { text: string; max: number; min?: number }) {
  const length = [...text].length
  return (
    <span className={'ar-count' + (length > max || length < min ? ' over' : '')} aria-live="polite">
      {length} / {max}
    </span>
  )
}

export function TitleField({
  value,
  change,
  choices,
  formulas,
  max,
}: {
  value: string
  change: (v: string) => void
  choices: string[]
  formulas?: string[]
  max: number
}) {
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const label = max === 20 ? '笔记标题' : '文章标题'
  useEffect(() => {
    if (!open) return
    function close(e: PointerEvent) {
      if (!root.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', close)
    return () => document.removeEventListener('pointerdown', close)
  }, [open])
  return (
    <div
      className="ar-title-field"
      ref={root}
      onKeyDown={(e) => {
        if (e.key === 'Escape') setOpen(false)
      }}
    >
      <div className="ar-title-line">
        <input
          aria-label={label}
          placeholder={'请输入' + label}
          value={value}
          aria-invalid={[...value].length > max}
          onChange={(e) => change(e.target.value)}
        />
        <Counter text={value} max={max} />
        <button type="button" className="ar-choices" aria-expanded={open} onClick={() => setOpen(!open)}>
          备选标题
          <ChevronDown size={14} />
        </button>
      </div>
      {open && (
        <div className="ar-menu" aria-label="备选标题列表">
          {choices.map((text, i) => (
            <div key={i}>
              <button
                onClick={() => {
                  change(text)
                  setOpen(false)
                }}
                aria-pressed={text === value}
              >
                <small>{formulas?.[i] || '标题 ' + 'ABCDE'[i]}</small>
                <span>{text}</span>
                {text === value && <Check size={14} />}
              </button>
              <button
                className="icon-btn"
                title={'复制标题 ' + 'ABCDE'[i]}
                onClick={() => copy(text, '标题')}
              >
                <Copy size={14} />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export function Review({ platform, edit }: { platform: 'xiaohongshu' | 'wechat'; edit: EditorProps }) {
  const { issue, metricsDirty, onMetricsDirty, update, openMetrics } = edit
  const ref = useRef<HTMLDetailsElement>(null)
  useEffect(() => {
    if (openMetrics) ref.current?.scrollIntoView({ block: 'center' })
  }, [openMetrics])
  const published = issue.metrics[platform]?.status === 'published'
  return (
    <details className="ar-block ar-fold" open={openMetrics} ref={ref}>
      <summary>
        <ChartColumn size={17} />
        发布状态与数据复盘
        <span className="ar-fold-note">{metricsDirty ? '未保存' : published ? '已发布' : '草稿'}</span>
        <ChevronDown size={16} />
      </summary>
      <PublishPanel
        issueId={issue.id}
        platform={platform}
        metrics={issue.metrics}
        onDirty={onMetricsDirty}
        onChange={(metrics) => update({ ...issue, metrics })}
      />
    </details>
  )
}

export function Desk({
  children,
  phone,
  footer,
  dirty,
  save,
  busy,
  invalid,
}: {
  children: ReactNode
  phone: ReactNode
  footer: ReactNode
  dirty: boolean
  save: () => void
  busy: string
  invalid?: boolean
}) {
  const [mobile, setMobile] = useState(false)
  return (
    <>
      <div className="ar-columns">
        <fieldset disabled={!!busy} className="ar-blocks">
          {children}
        </fieldset>
        <aside aria-label="实时预览" className={'ar-live' + (mobile ? ' mobile-open' : '')}>
          {mobile && (
            <button
              className="icon-btn close-live"
              aria-label="关闭手机预览"
              onClick={() => setMobile(false)}
            >
              <X size={21} />
            </button>
          )}
          {phone}
        </aside>
      </div>
      <footer className="ar-footer">
        <button
          className={'btn ar-save' + (dirty ? ' pending' : '')}
          disabled={!!busy || !dirty || invalid}
          onClick={save}
        >
          {dirty ? <Save size={16} /> : <Check size={16} />}
          {busy || '保存修改'}
          {dirty && !busy && <i aria-hidden="true" />}
        </button>
        <button className="btn mobile-preview" onClick={() => setMobile(true)}>
          <Smartphone size={16} />
          手机预览
        </button>
        {footer}
      </footer>
    </>
  )
}
