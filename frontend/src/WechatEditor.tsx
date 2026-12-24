import { useEffect, useRef, useState } from 'react'
import {
  ChevronDown,
  Copy,
  Download,
  ExternalLink,
  FilePenLine,
  Image,
  Images,
  LoaderCircle,
  RefreshCw,
  Scan,
} from 'lucide-react'
import { api, copy, toast, type Style } from './shared'
import {
  Counter,
  Desk,
  Lightbox,
  Review,
  TitleField,
  type Covers,
  type Detail,
  type EditorProps,
} from './PublishTools'
import { StyleOptions } from './TemplateGallery'
import { WechatArticle, copyWechat, wechatContent, themes, type Theme } from './WechatArticle'
import { OpenFolder, SyncAction } from './StudioSync'
import { WechatPhone } from './PhonePreview'
import RiskCheck from './RiskCheck'

async function copyImage(url: string) {
  try {
    const png = fetch(url).then((res) => {
      if (!res.ok) throw new Error()
      return res.blob()
    })
    await navigator.clipboard.write([new ClipboardItem({ 'image/png': png })])
    toast('已复制插图，可粘贴到文章中')
  } catch {
    toast('无法复制图片，请允许剪贴板访问，或下载原图。', 'error')
  }
}

export default function WechatEditor(edit: EditorProps) {
  const { issue, update, busy, setBusy, setDirty, active } = edit
  const base = '/api/outputs/' + issue.id
  const [titles, setTitles] = useState(issue.draft.article.titles)
  const [title, setTitle] = useState(titles[0])
  const [meta, setMeta] = useState(issue.wechat)
  const [body, setBody] = useState(() => issue.article_md.replace(/^# [^\n]*\n\n?/, '').trimEnd())
  const [source, setSource] = useState(false)
  const [zoom, setZoom] = useState<number | null>(null)
  const preview = useRef<HTMLDivElement>(null)
  const [covers, setCovers] = useState(issue.covers)
  const [customStyle, setStyle] = useState<Style>()
  const style = customStyle ?? covers?.style ?? (issue.style === 'viral_quote' ? 'editorial' : issue.style)
  const [custom, setCustom] = useState(covers && covers.title !== title ? covers.title : '')
  const [painting, setPainting] = useState(false)
  const [coverError, setCoverError] = useState('')
  const coverTitle = custom.trim() || title.trim()
  const coverChanged = !!covers && (coverTitle !== covers.title || style !== covers.style)
  const markdown = '# ' + title + '\n\n' + body.trimEnd() + '\n'
  const articleChanged =
    markdown !== issue.article_md ||
    JSON.stringify(titles) !== JSON.stringify(issue.draft.article.titles)
  const dirty = articleChanged || JSON.stringify(meta) !== JSON.stringify(issue.wechat) || coverChanged
  const invalid =
    !title.trim() ||
    [...title].length > 64 ||
    [...meta.summary].length > 120 ||
    !body.trim() ||
    [...coverTitle].length > 64
  const count = [...body.replace(/[\s#>*_`\[\]]/g, '')].length
  const fields: Record<string, string> = {
    长文标题: title,
    作者: meta.author,
    文章摘要: meta.summary,
    长文正文: body,
  }
  if (custom) fields.封面大字 = custom
  titles.forEach((t, i) => {
    if (t !== title) fields['备选标题 ' + (i + 1)] = t
  })
  function replace(patch: Record<string, string>) {
    setTitles(
      titles.map((t, i) => (t === title ? (patch.长文标题 ?? t) : (patch['备选标题 ' + (i + 1)] ?? t))),
    )
    setTitle(patch.长文标题 ?? title)
    setBody(patch.长文正文 ?? body)
    setCustom(patch.封面大字 ?? custom)
    setMeta({ ...meta, author: patch.作者 ?? meta.author, summary: patch.文章摘要 ?? meta.summary })
  }

  useEffect(() => setDirty(dirty), [dirty, setDirty])

  async function paint() {
    setPainting(true)
    setCoverError('')
    try {
      const result = await api<Covers>(base + '/wechat/covers', {
        method: 'POST',
        body: JSON.stringify({ title: coverTitle, style }),
      })
      setCovers(result)
      return result
    } catch (e) {
      setCoverError((e as Error).message)
      return false
    } finally {
      setPainting(false)
    }
  }
  const requested = useRef(false)
  useEffect(() => {
    if (active && !requested.current && !covers) {
      requested.current = true
      void paint()
    }
  }, [active, covers])
  async function save() {
    setBusy('正在保存…')
    try {
      const next = await api<Detail>(base, {
        method: 'PUT',
        body: JSON.stringify({
          wechat: meta,
          article_md: articleChanged ? markdown : undefined,
          article_titles: articleChanged ? titles : undefined,
        }),
      })
      setMeta(next.wechat)
      setTitle(next.draft.article.titles[0])
      setTitles(next.draft.article.titles)
      setBody(next.article_md.replace(/^# [^\n]*\n\n?/, '').trimEnd())
      update(next)
      if ((coverChanged || !covers) && !(await paint())) {
        toast('文章已保存，封面生成失败，请重新渲染。', 'error')
      } else toast('公众号稿件已保存')
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setBusy('')
    }
  }

  return (
    <>
      <Desk
        busy={busy}
        dirty={dirty}
        invalid={invalid || painting}
        save={save}
        phone={
          <WechatPhone
            title={title}
            author={meta.author}
            brand={issue.brand}
            summary={meta.summary}
            original={meta.original}
            day={issue.day}
            body={body}
            theme={meta.theme}
            lead={covers?.lead || ''}
            square={covers?.square || ''}
          />
        }
        footer={
          <>
            <a
              className="btn"
              download="wechat-covers.zip"
              href={!painting && !coverChanged ? covers?.zip : undefined}
              aria-disabled={!covers || painting || coverChanged}
              title="下载 2.35:1 头条与 1:1 方形封面"
            >
              <Download size={16} />
              下载公众号封面
            </a>
            <button
              className="btn ar-markdown"
              aria-label="复制 Markdown"
              onClick={() => copy(markdown, 'Markdown')}
            >
              <Copy size={16} />
              <span>复制</span>Markdown
            </button>
            <SyncAction
              platform="wechat"
              disabled={invalid || painting || !!busy}
              manual={() => copyWechat(preview.current!)}
              payload={async () => {
                const article = wechatContent(preview.current!)
                if (!article) return
                const current = !covers || coverChanged ? await paint() : covers
                if (!current) {
                  toast('封面生成失败，请重新渲染后再同步。', 'error')
                  return
                }
                return {
                  ...article,
                  title,
                  author: meta.author,
                  summary: meta.summary,
                  images: [current.lead, current.square],
                }
              }}
            />
            <a
              className="btn ar-external"
              href="https://mp.weixin.qq.com/"
              title="打开微信公众平台"
              target="_blank"
              rel="noreferrer"
            >
              <ExternalLink size={17} />
            </a>
          </>
        }
      >
        <section className="ar-block ar-meta">
          <TitleField max={64} value={title} change={setTitle} choices={titles} />
          <div className="ar-author">
            <label>
              作者
              <input
                value={meta.author}
                onChange={(e) => setMeta({ ...meta, author: e.target.value })}
                placeholder="署名"
              />
            </label>
            <button
              className="ar-declare"
              role="switch"
              aria-checked={meta.original}
              title="仅本地记录，请在微信公众平台自行声明"
              onClick={() => setMeta({ ...meta, original: !meta.original })}
            >
              原创声明
              <i />
            </button>
          </div>
          <div className="ar-row">
            <label htmlFor="wx-summary">文章摘要</label>
            <button className="ar-copy" onClick={() => copy(meta.summary, '摘要')}>
              <Copy size={13} />
              复制摘要
            </button>
          </div>
          <div className="ar-summary">
            <textarea
              id="wx-summary"
              rows={3}
              value={meta.summary}
              onChange={(e) => setMeta({ ...meta, summary: e.target.value })}
            />
            <Counter max={120} text={meta.summary} />
          </div>
        </section>
        <section className="ar-block">
          <div className="ar-row">
            <h3>
              <Image size={17} />
              公众号封面
            </h3>
            <div className="ar-template">
              <select
                value={style}
                aria-label="公众号封面样式"
                onChange={(e) => setStyle(e.target.value as Style)}
              >
                <StyleOptions />
              </select>
              <button
                className="btn small"
                disabled={painting || !coverTitle || [...coverTitle].length > 64}
                onClick={async () => {
                  if (await paint()) toast('已更新两种尺寸的封面')
                }}
              >
                {painting ? (
                  <LoaderCircle className="animate-spin" size={14} />
                ) : (
                  <RefreshCw size={14} />
                )}
                {painting ? '生成中…' : '重新渲染'}
              </button>
            </div>
          </div>
          <div className="ar-covers">
            {(['lead', 'square'] as const).map((key, i) => (
              <figure key={key}>
                <div>
                  {covers ? (
                    <img alt={i ? '次条封面' : '头条封面'} src={covers[key]} />
                  ) : (
                    <span>{painting ? '正在排版…' : '等待生成'}</span>
                  )}
                </div>
                <figcaption>
                  {i ? '次条 · 1:1' : '头条 · 2.35:1'}
                  {covers && (
                    <a
                      title={i ? '下载次条封面' : '下载头条封面'}
                      href={covers[key]}
                      download={'wechat-' + key + '.png'}
                    >
                      <Download size={14} />
                    </a>
                  )}
                </figcaption>
              </figure>
            ))}
          </div>
          <div className="ar-cover-line">
            <label htmlFor="wx-cover">封面大字</label>
            <input
              id="wx-cover"
              placeholder={title}
              value={custom}
              onChange={(e) => setCustom(e.target.value)}
            />
            <Counter text={coverTitle} max={64} />
          </div>
          <div className="ar-tip ar-row ar-cover-note">
            {coverError ? (
              <span role="alert" className="ar-error">
                {coverError}
              </span>
            ) : (
              <span>
                {coverChanged
                  ? '封面设置已修改，保存或重新渲染后更新图片。'
                  : '大字留空时跟随标题。横图 900 × 383，方图 500 × 500。'}
              </span>
            )}
            <OpenFolder issueId={issue.id} target="wechat" />
          </div>
        </section>
        <section className="ar-block">
          <div className="ar-row">
            <h3>
              <FilePenLine size={17} />
              正文排版
            </h3>
            <span className="ar-tip">
              约 {count} 字 · 阅读 {Math.max(1, Math.ceil(count / 400))} 分钟
            </span>
          </div>
          <div className="ar-row ar-wx-tools">
            <div className="segmented">
              <button className={source ? '' : 'active'} onClick={() => setSource(false)}>
                排版预览
              </button>
              <button className={source ? 'active' : ''} onClick={() => setSource(true)}>
                Markdown 源码
              </button>
            </div>
            <select
              value={meta.theme}
              aria-label="公众号排版主题"
              onChange={(e) => setMeta({ ...meta, theme: e.target.value as Theme })}
            >
              {Object.entries(themes).map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
          </div>
          <div className="ar-checks">
            <button className="ar-copy" onClick={() => copy(preview.current!.innerText, '纯文本')}>
              <Copy size={13} />
              复制纯文本
            </button>
            {active && <RiskCheck compact fields={fields} onReplace={replace} />}
          </div>
          {source && (
            <>
              <p className="ar-tip">
                标题在上方单独编辑。正文保留导语、2–8 个 ## 章节及独立成段的结尾提问。
              </p>
              <textarea
                className="ar-source"
                aria-label="长文 Markdown 源码"
                value={body}
                rows={20}
                onChange={(e) => setBody(e.target.value)}
              />
            </>
          )}
          <div ref={preview} className={source ? 'sr-only' : 'ar-prose'} aria-hidden={source}>
            <WechatArticle body={body} theme={meta.theme} />
          </div>
        </section>
        <details className="ar-block ar-fold">
          <summary>
            <Images size={17} />
            文中插图<span className="ar-fold-note">{issue.cards.length} 张可用</span>
            <ChevronDown size={16} />
          </summary>
          <div className="ar-illustrations">
            {issue.cards.map((url, i) => (
              <figure key={url}>
                <button title={'查看插图 ' + (i + 1)} onClick={() => setZoom(i)}>
                  <img src={url} alt={'文中插图 ' + (i + 1)} />
                  <Scan size={14} />
                </button>
                <figcaption>
                  <button
                    className="ar-copy"
                    title={'复制插图 ' + (i + 1)}
                    onClick={() => copyImage(url)}
                  >
                    <Copy size={13} />
                    复制
                  </button>
                  <a href={url} download title={'下载插图 ' + (i + 1)}>
                    <Download size={14} />
                  </a>
                </figcaption>
              </figure>
            ))}
          </div>
        </details>
        <Review platform="wechat" edit={edit} />
      </Desk>
      {zoom !== null && <Lightbox cards={issue.cards} index={zoom} onChange={setZoom} />}
    </>
  )
}
