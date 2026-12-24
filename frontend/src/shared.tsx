import { useEffect, useRef, useState, type ReactNode } from 'react'
import { CheckCircle2, CircleAlert, X } from 'lucide-react'
import type { Metrics } from './Metrics'

export const modes = {
  hot: '热点解读',
  nostalgia: '怀旧随笔',
  hybrid: '热点混搭',
  idea: '选题库创作',
  spark: '共鸣大字报',
}
export const sparkColors = {
  鹅黄: '#FFFCE0',
  薄荷绿: '#DDFCE0',
  樱花粉: '#FFE8EE',
  浅天蓝: '#E3F3FF',
  暖米白: '#F7F3EA',
}
export const newStyles = {
  photo_film: '电影字幕',
  photo_polaroid: '拍立得实拍',
  photo_magazine: '摄影杂志',
  photo_mood: '毛玻璃氛围',
  photo_split: '街头纪实',
  photo_headline: '大片封面',
  whale: '深海鲸歌',
  vinyl: '黑胶唱片',
  botanical: '植物图鉴',
  chess: '黑金棋局',
  pop_comic: '波普漫画',
  porcelain: '青花瓷韵',
  latte: '咖啡时光',
  pixel: '像素童年',
  moonrise: '月下灯影',
  blueprint: '工程蓝图',
  postcard: '旅行邮笺',
  swiss: '瑞士海报',
}
export const styles = {
  ...newStyles,
  editorial: '极简杂志',
  retro_paper: '复古纸张',
  playful: '轻快卡片',
  cinema: '午夜放映',
  ink: '水墨山川',
  notebook: '手账便签',
  debate: '红蓝对谈',
  gazette: '黑白报刊',
  coast: '落日海岸',
  viral_quote: '极简大字报',
}
export type Mode = Exclude<keyof typeof modes, 'idea' | 'spark'>
export type Style = keyof typeof styles
export type Issue = {
  metrics: Metrics
  id: string
  version: string
  day: string
  topic: string
  mode: keyof typeof modes
  target_platform?: 'auto' | 'xhs_spark' | 'xhs_cards' | 'wechat' | 'douyin' | 'zhihu' | 'toutiao'
  style: Style
  mock: boolean
  angle: string
  cards: string[]
  zip: string
  email: string
  materials: string[]
}
export type Reference = Pick<Issue, 'id' | 'topic' | 'style' | 'mode'> & { structure: string }

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (typeof init.body === 'string')
    init.headers = { 'Content-Type': 'application/json', ...init.headers }
  const res = await fetch(path, init).catch(() => {
    throw new Error('无法连接本地服务，请确认 pipeline serve 正在运行。')
  })
  if (res.status === 204) return undefined as T
  const body = await res.json().catch(() => null)
  if (!res.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : '操作失败，请稍后重试。')
  return body as T
}

type Notice = { message: string; kind: 'success' | 'error' }
export function toast(message: string, kind: Notice['kind'] = 'success') {
  window.dispatchEvent(new CustomEvent('notice', { detail: { message, kind } }))
}

export async function copy(text: string, label = '内容') {
  try {
    await navigator.clipboard.writeText(text)
    toast(label + '已复制')
  } catch {
    toast('剪贴板不可用，请允许当前页面使用剪贴板，或手动复制。', 'error')
  }
}

export function Toasts() {
  const [notice, show] = useState<Notice>()
  useEffect(() => {
    let timer: number
    const display = (evt: Event) => {
      const value = (evt as CustomEvent<Notice>).detail
      show(value)
      window.clearTimeout(timer)
      timer = window.setTimeout(() => show(undefined), value.kind === 'error' ? 6500 : 2600)
    }
    window.addEventListener('notice', display)
    return () => {
      window.clearTimeout(timer)
      window.removeEventListener('notice', display)
    }
  }, [])
  if (!notice) return null
  return (
    <div role="status" className={'notice ' + notice.kind}>
      {notice.kind === 'success' ? <CheckCircle2 size={19} /> : <CircleAlert size={19} />}
      <span>{notice.message}</span>
      <button aria-label="关闭通知" onClick={() => show(undefined)}>
        <X size={16} />
      </button>
    </div>
  )
}

export function Modal({
  title,
  onClose,
  children,
  width = 520,
}: {
  title: string
  onClose: () => void
  children: ReactNode
  width?: number
}) {
  const box = useRef<HTMLDivElement>(null)
  const close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    box.current?.focus()
    function keys(e: KeyboardEvent) {
      if (e.key === 'Escape') close.current()
      if (e.key === 'Tab' && box.current) {
        const targets = box.current.querySelectorAll<HTMLElement>(
          'button:enabled, [href], input:enabled, select:enabled, textarea:enabled',
        )
        if (!targets.length) return
        const start = targets[0],
          end = targets[targets.length - 1]
        if (e.shiftKey && [start, box.current].includes(document.activeElement as HTMLElement)) {
          e.preventDefault()
          end.focus()
        } else if (!e.shiftKey && document.activeElement === end) {
          e.preventDefault()
          start.focus()
        }
      }
    }
    document.addEventListener('keydown', keys)
    return () => {
      document.removeEventListener('keydown', keys)
      document.body.style.overflow = overflow
      prev?.focus({ preventScroll: true })
    }
  }, [])
  return (
    <div
      className="dialog-shade"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div
        ref={box}
        tabIndex={-1}
        className="studio-dialog"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        style={{ width }}
      >
        <div className="dialog-head">
          <h2>{title}</h2>
          <button type="button" className="icon-btn" aria-label="关闭" onClick={onClose}>
            <X size={19} />
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}
