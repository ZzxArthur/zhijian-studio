import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import {
  BookMarked,
  Camera,
  ChartNoAxesCombined,
  CalendarDays,
  CircleHelp,
  FolderOpen,
  GraduationCap,
  LayoutDashboard,
  LibraryBig,
  Menu,
  Radar as RadarIcon,
  RefreshCw,
  RotateCw,
  SlidersHorizontal,
  X,
} from 'lucide-react'
import { api, Modal, Toasts, type Issue, type Style, type Reference } from './shared'
import Dashboard from './Dashboard'
import Radar from './Radar'
import Ideas, { type Idea } from './Ideas'
import Vault from './Vault'
import './studio.css'

const Archive = lazy(() => import('./Archive'))
const Settings = lazy(() => import('./Settings'))
const Metrics = lazy(() => import('./Metrics'))
const Photos = lazy(() => import('./Photos'))
const Skills = lazy(() => import('./Skills'))

const pages = [
  { id: 'today', title: '今日工作台', icon: LayoutDashboard },
  { id: 'radar', title: '热点雷达', icon: RadarIcon },
  { id: 'skills', title: '爆款学习', icon: GraduationCap },
  { id: 'ideas', title: '选题库', icon: LibraryBig },
  { id: 'archive', title: '审核与发布', icon: FolderOpen },
  { id: 'photos', title: '照片风格库', icon: Camera },
  { id: 'metrics', title: '数据复盘', icon: ChartNoAxesCombined },
  { id: 'vault', title: '灵感语料库', icon: BookMarked },
  { id: 'settings', title: '方向与配置', icon: SlidersHorizontal },
]
type Note = { id: number; title: string; content: string }
export type Studio = {
  day: string
  styles: Style[]
  spark_style: 'viral_quote'
  recipient: string
  photo_count?: number
  llm_provider?: string
  llm_model?: string
  has_llm_key?: boolean
  llm_reasoning_effort?: string
  llm_max_tokens?: number
}

export default function App() {
  const [hash, navigate] = useState(location.hash)
  const [open, setOpen] = useState(false)
  const [idea, setIdea] = useState<Idea>()
  const [reference, setReference] = useState<Reference>()
  const [guide, setGuide] = useState(false)
  const [studio, setStudio] = useState<Studio>()
  const [issues, setIssues] = useState<Issue[]>([])
  const [radarCount, setRadarCount] = useState<number>()
  const [notes, setNotes] = useState<{ items: Note[]; total: number }>({ items: [], total: 0 })
  const [index, setIndex] = useState(0)
  const [error, setError] = useState('')
  const [pageId, id, tab] = hash.slice(1).split('?')[0].split('/')
  const page = pages.find((item) => item.id === pageId) || pages[0]
  const day = new Date(
    (studio?.day || new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Shanghai' })) + 'T12:00:00',
  )
  const note = notes.items[index % notes.items.length]

  const refresh = useCallback(async () => {
    try {
      const [info, list, vault] = await Promise.all([
        api<Studio>('/api/studio'),
        api<Issue[]>('/api/outputs'),
        api<typeof notes>('/api/vault?page_size=20&order=asc'),
      ])
      setStudio(info)
      setIssues(list)
      setReference((prev) => (prev && list.some((item) => item.id === prev.id) ? prev : undefined))
      setNotes(vault)
      setError('')
    } catch (e) {
      setError((e as Error).message)
    }
  }, [])
  useEffect(() => {
    void refresh()
    function change() {
      navigate(location.hash)
      setOpen(false)
      window.scrollTo(0, 0)
    }
    function closeMenu(e: KeyboardEvent) {
      if (e.key === 'Escape') setOpen(false)
    }
    window.addEventListener('hashchange', change)
    window.addEventListener('keydown', closeMenu)
    return () => {
      window.removeEventListener('hashchange', change)
      window.removeEventListener('keydown', closeMenu)
    }
  }, [refresh])
  useEffect(() => {
    document.title = page.title + ' · 纸间编辑室'
  }, [page])
  return (
    <div className="workspace">
      <header className="compact-bar">
        <a href="#today" className="wordmark">
          <img src="/mark.svg" alt="" />
          纸间编辑室
        </a>
        <button className="icon-btn" aria-label="打开导航" onClick={() => setOpen(true)}>
          <Menu size={22} />
        </button>
      </header>
      {open && <button className="menu-scrim" aria-label="收起导航" onClick={() => setOpen(false)} />}
      <aside className={'side ' + (open ? 'shown' : '')}>
        <div className="brand-line">
          <a className="wordmark" href="#today" onClick={() => setOpen(false)}>
            <img src="/mark.svg" alt="" />
            纸间编辑室
          </a>
          <button className="icon-btn close-side" aria-label="关闭导航" onClick={() => setOpen(false)}>
            <X size={20} />
          </button>
        </div>
        <nav aria-label="工作台导航">
          {pages.map(({ id, title, icon: Icon }) => (
            <a
              key={id}
              href={'#' + id}
              aria-current={page.id === id ? 'page' : undefined}
              onClick={() => setOpen(false)}
            >
              <Icon size={19} />
              {title}
              {id === 'radar' && radarCount !== undefined && (
                <span className="nav-count" title="待处理热点">{radarCount}</span>
              )}
              {id === 'vault' && studio && <span className="nav-count">{notes.total}</span>}
              {id === 'photos' && studio?.photo_count !== undefined && (
                <span className="nav-count">{studio.photo_count}</span>
              )}
              {id === 'archive' && studio && <span className="nav-count">{issues.length}</span>}
            </a>
          ))}
        </nav>
        <div className="side-spacer" />
        {note && (
          <section className="inspiration">
            <div className="flex items-center justify-between">
              <span>灵感摘录</span>
              {notes.items.length > 1 && (
                <button
                  className="icon-btn"
                  title="换一条摘录"
                  aria-label="换一条摘录"
                  onClick={() => setIndex((i) => i + 1)}
                >
                  <RefreshCw size={14} />
                </button>
              )}
            </div>
            <div className="quote-mark" aria-hidden="true">
              “
            </div>
            <p>{note.content}</p>
            <a href="#vault">—— {note.title}</a>
          </section>
        )}
        <div className="side-bottom">
          {studio && (
            <a
              href="#settings/api"
              style={{ fontSize: 12, color: 'var(--muted)', display: 'block', marginBottom: 4 }}
              onClick={() => setOpen(false)}
            >
              模型：{studio.llm_model || '未配置'} →
            </a>
          )}
          <button
            onClick={() => {
              setOpen(false)
              setGuide(true)
            }}
          >
            <CircleHelp size={17} />
            使用指南
          </button>
          <div>
            <i className={error || !studio ? 'offline' : ''} />
            {error ? '连接异常' : !studio ? '连接中' : '本地服务在线'}
          </div>
        </div>
      </aside>
      <main className="desk">
        <div className={'masthead ' + (page.id === 'today' ? 'illustrated' : '')}>
          <div>
            <h1>{page.title}</h1>
            {page.id === 'today' && (
              <div className="date-line">
                <CalendarDays size={16} />
                {day.getFullYear()} 年 {day.getMonth() + 1} 月 {day.getDate()} 日
                <span />
                星期{'日一二三四五六'[day.getDay()]}
              </div>
            )}
          </div>
          {page.id === 'today' && (
            <img className="mast-art" src="/typewriter.png" alt="" fetchPriority="high" />
          )}
        </div>
        {error && (
          <div role="alert" className="alert-bar">
            {error}
            <button className="btn small" onClick={refresh}>
              <RotateCw size={15} />
              重试
            </button>
          </div>
        )}
        <div hidden={page.id !== 'today'}>
          <Dashboard
            studio={studio}
            issue={issues[0]}
            onChange={refresh}
            idea={idea}
            reference={reference}
            clearReference={() => setReference(undefined)}
            onClear={() => setIdea(undefined)}
          />
        </div>
        <div hidden={page.id !== 'radar'}>
          <Radar active={page.id === 'radar'} onCount={setRadarCount} onChange={refresh} />
        </div>
        {page.id === 'ideas' && <Ideas selected={idea} select={setIdea} />}
        <Suspense fallback={<div className="empty panel">正在加载…</div>}>
          {page.id === 'skills' && <Skills />}
          {page.id === 'photos' && <Photos onChange={refresh} />}
          {page.id === 'archive' && (
            <Archive
              key={hash}
              initialId={id}
              initialTab={
                tab === 'xhs' || tab === 'mail' || tab === 'article' || tab === 'metrics' ||
                tab === 'douyin' || tab === 'zhihu' || tab === 'toutiao' ? tab : undefined
              }
              reuse={(item) => {
                setIdea(undefined)
                setReference(item)
                location.hash = 'today'
              }}
              onChange={refresh}
            />
          )}
          {page.id === 'settings' && (
            <Settings key={id} onChange={refresh} showSources={id === 'sources'} initialTab={id} />
          )}
          {page.id === 'metrics' && <Metrics />}
        </Suspense>
        {page.id === 'vault' && <Vault onChange={refresh} />}
      </main>
      {guide && (
        <Modal title="使用指南" onClose={() => setGuide(false)}>
          <div className="guide-copy">
            <h3>先试写一期</h3>
            <p>
              保留「仅生成不发信」和「模拟生成」，无需密钥即可检查排版。选题留空时优先读取方向配置里的指定选题。
            </p>
            <h3>试试单图短帖</h3>
            <p>
              选「共鸣大字报」生成一张图和 20–80 字短帖。在审核页用 ==关键词== 标出一处高亮，切换底色后点「保存并重绘」。标题和正文也改过时，点底栏「保存修改」一起保存。
            </p>
            <h3>从热点开始写</h3>
            <p>
              在「热点雷达」勾选来源、设置关键词，或粘贴一条素材。点素材旁的目标平台开始改写。默认模拟生成，雷达任务只归档、不发信。切换页面后仍可回来查看进度。
            </p>
            <h3>整理素材与选题</h3>
            <p>
              选题库可挑选讨论话题、哲理短句、观点交锋或虚构故事，点击「用这个选题」后可在工作台改标题、预览模板。点击「取消选题」回到原来的生成模式。在灵感语料库录入笔记，在方向与配置中管理订阅、禁用话题和每周排期。运行面板内的调整只影响本次任务。
            </p>
            <h3>学习平台写法</h3>
            <p>
              在「爆款学习」选择平台，导入或粘贴至少 5 条样本后，点击学习按钮。平台写法用于后续 AI 写稿，主题词和降权词会影响热点雷达排序。
            </p>
            <h3>审核并导出</h3>
            <p>
              在「审核与发布」切换平台，分别保存稿件，下载图片并复制文案，最后去对应平台手动发布。重绘卡片和公众号封面无需调用模型。
            </p>
            <h3>正式生成与发信</h3>
            <p>
              在项目 .env
              中配置模型和发件服务后重启工作台。关闭模拟生成会使用配置的模型，可能产生费用。邮件只发送给已配置的收件人。
            </p>
          </div>
        </Modal>
      )}
      <Toasts />
    </div>
  )
}
