import { useEffect, useState } from 'react'
import {
  Archive as ArchiveIcon,
  BookHeart,
  Mail,
  MessagesSquare,
  Music2,
  Newspaper,
  MessageCircleQuestion,
  PanelLeftClose,
  PanelLeftOpen,
  Repeat2,
  Send,
  Trash2,
} from 'lucide-react'
import { api, Modal, modes, toast, type Issue, type Reference } from './shared'
import { PublishedBadge } from './Metrics'
import { type Detail } from './PublishTools'
import XhsEditor from './XhsEditor'
import WechatEditor from './WechatEditor'
import './archive.css'
import MatrixEditor, {type PlatformEdits} from './MatrixEditor'

const tabs = [
  { id: 'xhs', label: '小红书', icon: BookHeart },
  { id: 'douyin', label: '抖音图文', icon: Music2 },
  { id: 'zhihu', label: '知乎', icon: MessageCircleQuestion },
  { id: 'article', label: '微信公众号', icon: MessagesSquare },
  { id: 'toutiao', label: '今日头条', icon: Newspaper },
  { id: 'mail', label: '邮件预览', icon: Mail },
] as const
type Tab = (typeof tabs)[number]['id']
type Props = {
  reuse: (item: Reference) => void
  initialId?: string
  initialTab?: Tab | 'metrics'
  onChange: () => void
}

function issueTime(item: Issue) {
  const rev = item.id.split('~')[1]
  const day = item.day.replaceAll('-', '.')
  return rev ? day + ' ' + [rev.slice(0, 2), rev.slice(2, 4), rev.slice(4, 6)].join(':') : day
}

function defaultTabFor(target?: Issue['target_platform']): Tab {
  if (target === 'wechat') return 'article'
  if (target === 'douyin' || target === 'zhihu' || target === 'toutiao') return target
  return 'xhs'
}

export default function Archive({ reuse, initialId, initialTab, onChange }: Props) {
  const [issues, setIssues] = useState<Issue[]>([])
  const [selected, setSelected] = useState(initialId || '')
  const [issue, setIssue] = useState<Detail>()
  const [loading, setLoading] = useState(true)
  const [failure, setFailure] = useState('')
  const [retry, setRetry] = useState(0)
  const fromReport = initialTab === 'metrics'
  const reportPlatform =
    new URLSearchParams(location.hash.split('?')[1]).get('platform') === 'wechat' ? 'article' : 'xhs'
  const [tab, setTab] = useState<Tab>(
    initialTab === 'metrics' ? reportPlatform : initialTab || 'xhs',
  )
  const [collapsed, collapse] = useState(() => window.innerWidth < 1190)
  const [busy, setBusy] = useState('')
  const [xDirty, setXDirty] = useState(false)
  const [wDirty, setWDirty] = useState(false)
  const [edits, setEdits] = useState<PlatformEdits>({})
  const [xData, setXData] = useState(false)
  const [wData, setWData] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [removing, setRemoving] = useState<Issue>()
  const dirty = xDirty || wDirty || Object.keys(edits).length > 0
  const unsaved = dirty || xData || wData
  useEffect(() => {
    if (!unsaved) return
    function leave(e: BeforeUnloadEvent) {
      e.preventDefault()
    }
    function navigate(e: MouseEvent) {
      const link = (e.target as Element).closest<HTMLAnchorElement>('a[href^="#"]')
      if (link && !window.confirm('离开会丢弃未保存的修改，继续吗？')) e.preventDefault()
    }
    window.addEventListener('beforeunload', leave)
    document.addEventListener('click', navigate, true)
    return () => {
      window.removeEventListener('beforeunload', leave)
      document.removeEventListener('click', navigate, true)
    }
  }, [unsaved])

  useEffect(() => {
    let current = true
    async function readArchive() {
      setLoading(true)
      setFailure('')
      try {
        const items = await api<Issue[]>('/api/outputs')
        if (!current) return
        setIssues(items)
        const id = selected || items[0]?.id
        if (id) {
          const detail = await api<Detail>('/api/outputs/' + id)
          if (current) {
            setIssue(detail)
            if (!initialTab && detail.target_platform && detail.target_platform !== 'auto') {
              setTab(defaultTabFor(detail.target_platform))
            }
          }
        }
      } catch (error) {
        if (current) setFailure((error as Error).message)
      } finally {
        if (current) setLoading(false)
      }
    }
    void readArchive()
    return () => {
      current = false
    }
  }, [selected, retry])

  function choose(id: string, afterDelete = false) {
    if (id === issue?.id && !failure) return
    if (!afterDelete && unsaved && !window.confirm('切换期次会丢弃未保存的修改，继续吗？')) return
    setXDirty(false)
    setWDirty(false)
    setEdits({})
    setXData(false)
    setWData(false)
    setSelected(id)
    const picked = issues.find((row) => row.id === id)
    if (picked?.target_platform && picked.target_platform !== 'auto') {
      setTab(defaultTabFor(picked.target_platform))
    }
    if (window.innerWidth < 1190) collapse(true)
    window.scrollTo(0, 0)
  }

  async function deleteIssue(item: Issue) {
    setBusy('正在删除…')
    try {
      await api('/api/outputs/' + item.id, {
        method: 'DELETE',
        body: JSON.stringify({ confirm: true, version: item.version }),
      })
      const remaining = issues.filter((row) => row.id !== item.id)
      setIssues(remaining)
      const active = item.id === issue?.id
      const next = active ? remaining[issues.indexOf(item)] ?? remaining.at(-1) : issue
      if (active) {
        setIssue(undefined)
        choose(next?.id ?? '', true)
      }
      if (active || item.id === initialId) {
        history.replaceState(null, '', next ? '#archive/' + next.id + '/' + tab : '#archive')
      }
      onChange()
      toast('已将这期稿件移至本地回收目录')
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setRemoving(undefined)
      setBusy('')
    }
  }

  function update(next: Detail) {
    setIssue(next)
    setIssues((items) => items.map((item) => (item.id === next.id ? next : item)))
    onChange()
  }

  async function resend() {
    setConfirm(false)
    setBusy('正在投递…')
    try {
      const data = await api<{ message: string }>('/api/outputs/' + issue!.id + '/resend', {
        method: 'POST',
        body: JSON.stringify({ confirm: true }),
      })
      toast(data.message)
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setBusy('')
    }
  }

  if (!issues.length && !failure) {
    return (
      <div className="panel empty">
        <ArchiveIcon size={26} />
        {loading ? '正在读取归档…' : '暂无稿件。请先在今日工作台运行一次。'}
      </div>
    )
  }

  return (
    <div className={'ar-layout' + (collapsed ? ' folded' : '')}>
      {!collapsed && (
        <button aria-label="关闭期次列表" className="ar-backdrop" onClick={() => collapse(true)} />
      )}
      {!collapsed && (
        <aside className="ar-index panel" aria-label="历史期次">
          <div className="ar-row">
            <h2>历史期次</h2>
            <span className="muted">{issues.length} 期</span>
            <button className="icon-btn" title="收起历史期次" onClick={() => collapse(true)}>
              <PanelLeftClose size={17} />
            </button>
          </div>
          <div className="ar-catalog">
            {issues.map((item) => (
              <div className="ar-entry" key={item.id}>
                <button
                  className="ar-select"
                  aria-current={item.id === (selected || issues[0].id)}
                  disabled={!!busy}
                  onClick={() => choose(item.id)}
                >
                  <time>{issueTime(item)}</time>
                  <strong>{item.topic}</strong>
                  <span>
                    <b>{modes[item.mode]}</b>
                    {item.mock && '模拟稿'}
                  </span>
                  <PublishedBadge metrics={item.metrics} />
                </button>
                <button
                  className="icon-btn ar-remove"
                  title="删除这期稿件"
                  aria-label={'删除 ' + issueTime(item) + '《' + item.topic + '》'}
                  disabled={loading || !!busy}
                  onClick={() => setRemoving(item)}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            ))}
          </div>
        </aside>
      )}
      {removing && (
        <Modal title="删除这期稿件？" width={440} onClose={() => !busy && setRemoving(undefined)}>
          <div className="ar-confirm">
            <p className="muted">{issueTime(removing)} · {modes[removing.mode]}{removing.mock && ' · 模拟稿'}</p>
            <strong>《{removing.topic}》</strong>
            <p className="mt-3">
              本期文稿、图片、发布包和复盘记录将移至本地回收目录 <code>data/trash/</code>。
              其他期次和已发到平台的内容不会受影响。
            </p>
            {removing.id === issue?.id && unsaved && (
              <p className="ar-error mt-2">本期尚未保存的修改会丢失。</p>
            )}
          </div>
          <div className="ar-buttons">
            <button className="btn" disabled={!!busy} onClick={() => setRemoving(undefined)}>
              取消
            </button>
            <button className="btn primary" disabled={!!busy} onClick={() => deleteIssue(removing)}>
              <Trash2 size={15} />{busy || '确认删除'}
            </button>
          </div>
        </Modal>
      )}
      {failure ? (
        <div role="alert" className="panel empty">
          <p>{failure}</p>
          <button className="btn" onClick={() => setRetry((n) => n + 1)}>
            重新加载
          </button>
        </div>
      ) : loading || !issue ? (
        <div className="panel empty">正在读取稿件…</div>
      ) : (
        <section key={issue.id} className={'ar-editor is-' + tab}>
          <header className="ar-bar">
            {collapsed && (
              <button
                className="icon-btn ar-expand"
                title="展开历史期次"
                onClick={() => collapse(false)}
              >
                <PanelLeftOpen size={18} />
              </button>
            )}
            <div className="ar-tabs">
              {tabs.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  className={'ar-tab-' + id}
                  aria-pressed={tab === id}
                  disabled={!!busy}
                  onClick={() => {
                    setTab(id)
                    window.scrollTo(0, 0)
                  }}
                >
                  <Icon size={17} />
                  {label}
                  {((id === 'xhs' && (xDirty || xData)) || (id === 'article' && (wDirty || wData)) || id in edits) && (
                    <i />
                  )}
                </button>
              ))}
            </div>
            <button
              className="btn small ar-reuse"
              disabled={unsaved || !!busy}
              title="复用此期结构"
              onClick={() =>
                reuse({
                  id: issue.id,
                  topic: issue.topic,
                  mode: issue.mode,
                  style: issue.style,
                  structure: issue.structure,
                })
              }
            >
              <Repeat2 size={15} />
              <span>复用此期结构</span>
            </button>
          </header>
          {collapsed && (
            <div className="ar-current">
              <button onClick={() => collapse(false)}>
                {issue.day}　{issue.topic}
              </button>
            </div>
          )}
          <div hidden={tab !== 'xhs'}>
            <XhsEditor
              active={tab === 'xhs'}
              issue={issue}
              update={update}
              busy={busy}
              setBusy={setBusy}
              setDirty={setXDirty}
              metricsDirty={xData}
              onMetricsDirty={setXData}
              openMetrics={fromReport && reportPlatform === 'xhs'}
            />
          </div>
          <div hidden={tab !== 'article'}>
            <WechatEditor
              active={tab === 'article'}
              issue={issue}
              update={update}
              busy={busy}
              setBusy={setBusy}
              setDirty={setWDirty}
              metricsDirty={wData}
              onMetricsDirty={setWData}
              openMetrics={fromReport && reportPlatform === 'article'}
            />
          </div>
          {(tab === 'douyin' || tab === 'zhihu' || tab === 'toutiao') && (
            <MatrixEditor key={tab} tab={tab} issue={issue} update={update} busy={busy}
              setBusy={setBusy} edits={edits} setEdits={setEdits} />
          )}
          {tab === 'mail' && (
            <section className="ar-mail panel">
              <div className="ar-row">
                <span className="muted">
                  {dirty ? '预览为上次保存的版本，请先保存修改。' : '收件人　' + issue.recipient}
                </span>
                <button
                  className="btn primary"
                  disabled={dirty || !!busy}
                  onClick={() => setConfirm(true)}
                >
                  <Send size={15} />
                  {busy || '重新发送到我的邮箱'}
                </button>
              </div>
              <iframe sandbox="" referrerPolicy="no-referrer" src={issue.email} title="本期邮件预览" />
            </section>
          )}
          {confirm && (
            <Modal title="确认重新发送邮件？" onClose={() => setConfirm(false)} width={440}>
              <p className="ar-confirm">
                将把{issue.mock && '模拟稿'}《{issue.topic}》与整套 ZIP 附件实际发送至{' '}
                <b>{issue.recipient}</b>。本次补发不会增加语料使用次数。
              </p>
              <div className="ar-buttons">
                <button className="btn" onClick={() => setConfirm(false)}>
                  取消
                </button>
                <button className="btn primary" onClick={resend}>
                  确认发送
                </button>
              </div>
            </Modal>
          )}
        </section>
      )}
    </div>
  )
}
