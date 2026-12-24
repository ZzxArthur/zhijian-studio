import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  ArrowUpRight,
  CheckCircle2,
  CircleAlert,
  Copy,
  FolderOpen,
  Hourglass,
  LoaderCircle,
  PanelTopOpen,
  Puzzle,
} from 'lucide-react'
import { api, copy, Modal, toast } from './shared'

type Platform = 'xiaohongshu' | 'wechat'
type Payload = {
  title: string
  body: string
  images: string[]
  hashtags?: string[]
  author?: string
  summary?: string
  html?: string
}
type Receipt = {
  message: string
  success?: string[]
  failed?: string[]
  waiting?: boolean
}

export function OpenFolder({
  issueId,
  target,
}: {
  issueId: string
  target: 'cards' | 'wechat' | 'root'
}) {
  const [opening, setOpening] = useState(false)
  async function open() {
    setOpening(true)
    try {
      const { message } = await api<{ message: string }>('/api/outputs/' + issueId + '/open-folder', {
        method: 'POST',
        body: JSON.stringify({ target }),
      })
      toast(message)
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setOpening(false)
    }
  }
  return (
    <button className="ar-copy ar-directory" disabled={opening} onClick={open}>
      <FolderOpen size={14} />
      打开本地目录
    </button>
  )
}

function InstallGuide() {
  const [path, setPath] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    api<{ extension_path: string }>('/api/studio')
      .then((info) => {
        if (info.extension_path) setPath(info.extension_path)
        else setError('请重启本地服务后重新打开安装指南。')
      })
      .catch((e: Error) => setError(e.message))
  }, [])

  return (
    <>
      <p className="sync-note">插件会把图片和文案填入你已登录的编辑页。请核对内容后手动发布。</p>
      <ol className="sync-steps">
        <li>
          <strong>在浏览器中开启「开发人员模式」</strong>
          <p>把对应地址复制到新标签页的地址栏。</p>
          {['edge://extensions', 'chrome://extensions'].map((url) => (
            <button key={url} className="sync-copy" onClick={() => copy(url, '地址')}>
              <code>{url}</code>
              <Copy size={14} />
              复制
            </button>
          ))}
        </li>
        <li>
          <strong>点击「加载解压缩的扩展」或「加载未打包的扩展程序」</strong>
          <p>选中下方整个文件夹，里面应包含 manifest.json。</p>
          {path ? (
            <button className="sync-copy" aria-label="复制路径" onClick={() => copy(path, '扩展路径')}>
              <code>{path}</code>
              <Copy size={14} />
              复制路径
            </button>
          ) : (
            <p role="status">{error || '正在读取扩展路径…'}</p>
          )}
        </li>
        <li>
          <strong>保存修改，刷新工作台</strong>
          <p>
            在同一浏览器中打开{' '}
            <a
              className="pick-link"
              href="http://127.0.0.1:8000/#archive"
              target="_blank"
              rel="noreferrer"
            >
              本地审核页
            </a>
            。底部出现「一键填入」即可使用。
          </p>
        </li>
      </ol>
    </>
  )
}

type Props = {
  platform: Platform
  disabled: boolean
  payload: () => Payload | Promise<Payload | undefined>
  manual: () => void
}

export function SyncAction({ platform, disabled, payload, manual }: Props) {
  const wechat = platform === 'wechat'
  const name = wechat ? '微信公众号' : '小红书'
  const [ready, setReady] = useState(false)
  const [dialog, setDialog] = useState<'install' | 'result'>()
  const [receipt, setReceipt] = useState<Receipt>()
  const [pending, setPending] = useState(false)
  const request = useRef('')
  const timer = useRef<number>(0)

  function watch(seconds: number) {
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => {
      setPending(false)
      const message = '未收到同步结果，请检查平台编辑页。若插件未响应，请刷新工作台后重试。'
      setReceipt({ message, failed: ['等待插件回复超时'] })
      toast(message, 'error')
    }, seconds * 1000)
  }

  useEffect(() => {
    function receive({ source, origin, data }: MessageEvent) {
      if (source !== window || origin !== location.origin || !data) return
      if (data.type === 'STUDIO_SYNC_READY') {
        setReady(true)
        return
      }
      if (!request.current || data.platform !== platform || data.requestId !== request.current) return
      if (data.type !== 'STUDIO_SYNC_PROGRESS' && data.type !== 'STUDIO_SYNC_RESULT') return

      const done = data.type === 'STUDIO_SYNC_RESULT' || data.waiting
      setReceipt(data)
      setPending(!done)
      if (!done) {
        watch(60)
        return
      }
      window.clearTimeout(timer.current)
      const reason = data.failed?.[0]
      const summary =
        reason && !data.message.includes(reason) ? data.message + ' ' + reason : data.message
      toast(summary, reason ? 'error' : 'success')
    }
    window.addEventListener('message', receive)
    window.postMessage({ type: 'STUDIO_SYNC_PING' }, location.origin)
    return () => {
      window.removeEventListener('message', receive)
      window.clearTimeout(timer.current)
    }
  }, [platform])

  async function start() {
    request.current = crypto.randomUUID()
    setPending(true)
    setReceipt({ message: '正在准备图片和文案…' })
    const content = await payload()
    if (!content) {
      setPending(false)
      setReceipt(undefined)
      return
    }
    watch(10)
    window.postMessage(
      {
        type: 'STUDIO_SYNC_PUBLISH',
        platform,
        payload: content,
        requestId: request.current,
      },
      location.origin,
    )
  }

  const hasError = !!receipt?.failed?.length
  const Icon = pending
    ? LoaderCircle
    : hasError
      ? CircleAlert
      : receipt?.waiting
        ? Hourglass
        : CheckCircle2
  const manualLabel = wechat ? '一键复制公众号富文本' : '复制并去小红书发布'
  return (
    <>
      {!ready && (
        <button
          className="btn ar-sync-guide"
          aria-label="启用一键同步插件"
          title="启用一键同步插件"
          onClick={() => setDialog('install')}
        >
          <Puzzle size={15} />
          <span>启用一键同步插件</span>
        </button>
      )}
      <button
        className={ready ? 'btn ar-manual' : 'btn ar-action'}
        disabled={!wechat && disabled}
        onClick={manual}
        title={manualLabel}
        aria-label={manualLabel}
      >
        {wechat && <Copy size={16} />}
        <span>{ready ? (wechat ? '复制富文本' : '复制并去发布') : manualLabel}</span>
        {!wechat && <ArrowUpRight size={17} />}
      </button>
      {ready && (
        <>
          {receipt && (
            <button
              className={'btn ar-sync-status' + (hasError ? ' warning' : '')}
              onClick={() => setDialog('result')}
              aria-label="查看同步详情"
              title={receipt.message}
            >
              <Icon className={pending ? 'animate-spin' : ''} size={15} />
              <span role="status">
                {pending
                  ? receipt.message
                  : hasError
                    ? '请检查'
                    : receipt.waiting
                      ? '待填入'
                      : '填表结果'}
              </span>
            </button>
          )}
          <button
            className="btn ar-action ar-sync-fill"
            onClick={start}
            disabled={pending || disabled}
            title="仅填入编辑页，请核对后手动发布"
          >
            <PanelTopOpen size={16} />
            {pending ? '同步中…' : '一键填入' + name}
          </button>
        </>
      )}
      {dialog &&
        createPortal(
          <Modal
            title={dialog === 'install' ? '启用一键同步插件' : name + ' · 同步详情'}
            onClose={() => setDialog(undefined)}
          >
            {dialog === 'install' ? (
              <InstallGuide />
            ) : (
              receipt && (
                <div className="sync-details">
                  <strong role="status">{receipt.message}</strong>
                  {receipt.success?.map((item) => (
                    <p key={item}>
                      <CheckCircle2 size={16} />
                      {item}
                    </p>
                  ))}
                  {receipt.failed?.map((item) => (
                    <p key={item} className="warning">
                      <CircleAlert size={16} />
                      {item}
                    </p>
                  ))}
                  <div className="sync-note">
                    请在平台核对图片、格式与文案后手动发布。填表不会改变本地发布状态。
                  </div>
                </div>
              )
            )}
          </Modal>,
          document.body,
        )}
    </>
  )
}
