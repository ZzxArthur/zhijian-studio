import { useEffect, useRef, useState } from 'react'
import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  MouseSensor,
  TouchSensor,
  useSensor,
  useSensors,
} from '@dnd-kit/core'
import {
  arrayMove,
  horizontalListSortingStrategy,
  sortableKeyboardCoordinates,
  SortableContext,
  useSortable,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import {
  Check,
  ChevronDown,
  Copy,
  Download,
  Hash,
  Highlighter,
  Images,
  MessageCircle,
  Paintbrush,
  Pencil,
  Plus,
  Quote,
  Scan,
  X,
} from 'lucide-react'
import { api, copy, Modal, sparkColors, styles, toast, type Style } from './shared'
import {
  CardEditor,
  Counter,
  Desk,
  Lightbox,
  Review,
  TitleField,
  type Card,
  type Detail,
  type EditorProps,
} from './PublishTools'
import { StyleOptions, TemplateGallery } from './TemplateGallery'
import RiskCheck, { type Hit } from './RiskCheck'
import { XhsPhone } from './PhonePreview'
import { markXhsPublished } from './Metrics'
import { OpenFolder, SyncAction } from './StudioSync'

const publishUrl = 'https://creator.xiaohongshu.com/publish/publish'

function Thumbnail({
  id,
  pos,
  url,
  current,
  edit,
  cover,
  zoom,
}: {
  id: number
  pos: number
  url: string
  current: boolean
  edit: () => void
  cover: () => void
  zoom: () => void
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id })
  return (
    <div
      ref={setNodeRef}
      className={'ar-tile' + (isDragging ? ' moving' : '')}
      style={{ transform: CSS.Transform.toString(transform), transition }}
    >
      <button
        className="ar-image"
        data-current={current}
        {...attributes}
        {...listeners}
        aria-label={'编辑第 ' + (pos + 1) + ' 张卡片'}
        title="点击编辑卡面文字，拖动调整位置"
        onClick={edit}
      >
        <img src={url} draggable={false} alt={'第 ' + (pos + 1) + ' 张卡片'} />
        {pos === 0 && <b>封面</b>}
        <i>
          <Pencil size={14} />
          改字
        </i>
      </button>
      <button className="ar-enlarge" title={'放大第 ' + (pos + 1) + ' 张卡片'} onClick={zoom}>
        <Scan size={13} />
      </button>
      <div>
        {pos === 0 ? (
          <small>01</small>
        ) : (
          <button className="ar-pin" title={'第 ' + (pos + 1) + ' 张设为封面'} onClick={cover}>
            设为封面
          </button>
        )}
        <a download href={url} title={'下载第 ' + (pos + 1) + ' 张原图'}>
          <Download size={13} />
        </a>
      </div>
    </div>
  )
}

export default function XhsEditor(edit: EditorProps) {
  const { issue, update, busy, setBusy, setDirty, active } = edit
  const base = '/api/outputs/' + issue.id
  const saved = issue.draft.xhs
  const [post, setPost] = useState(saved)
  const [title, setTitle] = useState(saved.titles[0])
  const [customTag, setCustomTag] = useState('')
  const [adding, addInput] = useState(false)
  const [cards, setCards] = useState(issue.draft.cards)
  const spark = issue.style === 'viral_quote' ? cards[0] : undefined
  const quoteInput = useRef<HTMLTextAreaElement>(null)
  const quote = spark?.body.trim() ?? ''
  const plain = quote.replaceAll('==', '')
  const keyword = quote.match(/^[^=\r\n]*==([^=\r\n]+)==[^=\r\n]*$/)?.[1]
  const invalidQuote = !!spark && (
    !keyword || keyword.trim() !== keyword || [...plain].length < 8 || [...plain].length > 22
  )
  const [order, setOrder] = useState(() => cards.map((_, i) => i + 1))
  const [index, setIndex] = useState(0)
  const [editing, setEditing] = useState<number | null>(null)
  const [zoom, setZoom] = useState<number | null>(null)
  const [style, setStyle] = useState(issue.style)
  const [comment, setComment] = useState(0)
  const [leaving, setLeaving] = useState(false)
  const urls = order.map((id) => issue.cards[id - 1])
  const reordered = order.some((id, i) => id !== i + 1)
  const cardDirty = reordered || JSON.stringify(cards) !== JSON.stringify(issue.draft.cards)
  const dirty = cardDirty || title !== saved.titles[0] || JSON.stringify(saved) !== JSON.stringify(post)
  const zipPending = spark ? dirty || !!busy : cardDirty
  const bodyLength = [...post.body.trim()].length
  const invalid =
    !title.trim() ||
    [...title].length > 20 ||
    invalidQuote ||
    (spark ? bodyLength < 20 || bodyLength > 80 : !bodyLength || [...post.body].length > 1000)
  const text = [title, post.body, post.hashtags.join(' ')].filter(Boolean).join('\n\n')
  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 6 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 210, tolerance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )
  useEffect(() => setDirty(dirty), [dirty, setDirty])
  function move(from: number, to: number) {
    setOrder(arrayMove(order, from, to))
    setIndex(to)
  }
  function toggleTag(tag: string) {
    setPost({
      ...post,
      hashtags: post.hashtags.includes(tag)
        ? post.hashtags.filter((t) => t !== tag)
        : [...post.hashtags, tag],
    })
  }
  function insert() {
    const tag = customTag.trim().replace(/^[#＃]+/, '')
    if (!tag || /[#＃\s]/.test(tag) || [...tag].length > 24) {
      toast('请填写一个 1–24 字、不含空格的话题。', 'error')
      return
    }
    if (!post.hashtags.includes('#' + tag)) toggleTag('#' + tag)
    addInput(false)
    setCustomTag('')
  }
  const fields: Record<string, string> = {
    笔记标题: title,
    笔记正文: post.body,
    话题标签: post.hashtags.join(' '),
    短动态: post.short_post,
  }
  post.titles.forEach((t, i) => {
    if (t !== title) fields['备选标题 ' + (i + 1)] = t
  })
  post.first_comments.forEach((t, i) => (fields['首评 ' + (i + 1)] = t))
  if (spark) fields.大字报 = keyword ? plain : spark.body
  else {
    order.forEach((id, i) => {
      fields['卡片 ' + (i + 1) + ' · 标题'] = cards[id - 1].title
      fields['卡片 ' + (i + 1) + ' · 正文'] = cards[id - 1].body
    })
  }
  function replace(patch: Record<string, string>, applied: Hit[]) {
    setTitle(patch.笔记标题 ?? title)
    setPost({
      ...post,
      titles: post.titles.map((t, i) =>
        t === title ? (patch.笔记标题 ?? t) : (patch['备选标题 ' + (i + 1)] ?? t),
      ),
      body: patch.笔记正文 ?? post.body,
      hashtags: patch.话题标签?.split(/\s+/) ?? post.hashtags,
      first_comments: post.first_comments.map((t, i) => patch['首评 ' + (i + 1)] ?? t),
      short_post: patch.短动态 ?? post.short_post,
    })
    if (spark) {
      if (!patch.大字报) return
      const chars = [...patch.大字报]
      if (keyword) {
        // 扫描可见文字。替换跨过标记时，将新词完整纳入高亮。
        let left = [...quote.split('==')[0]].length
        let right = left + [...keyword].length
        for (const hit of applied.filter((h) => h.field === '大字报').reverse()) {
          if (hit.start >= right) continue
          const size = [...hit.replacement].length
          const delta = size - (hit.end - hit.start)
          left = hit.end <= left ? left + delta : Math.min(left, hit.start)
          right = hit.end <= right ? right + delta : hit.start + size
        }
        chars.splice(right, 0, '==')
        chars.splice(left, 0, '==')
      }
      setCards([{ ...spark, body: chars.join('') }])
      return
    }
    setCards(
      cards.map((card, n) => {
        const label = '卡片 ' + (order.indexOf(n + 1) + 1) + ' · '
        return {
          ...card,
          title: patch[label + '标题'] ?? card.title,
          body: patch[label + '正文'] ?? card.body,
        }
      }),
    )
  }
  async function save(render = false) {
    if (
      !render &&
      saved.short_post &&
      ([...post.short_post.trim()].length < 80 || [...post.short_post.trim()].length > 150)
    ) {
      toast('请把短动态控制在 80–150 字。', 'error')
      return
    }
    const choices = [title.trim(), ...post.titles.filter((t) => t !== title.trim())].slice(0, 5)
    const note = {
      ...post,
      titles: choices,
      title_formulas: post.title_formulas.length
        ? choices.map((t) => post.title_formulas[post.titles.indexOf(t)] || '自拟标题')
        : [],
    }
    setBusy(render || cardDirty ? '正在重绘…' : '保存中…')
    try {
      const next = await api<Detail>(base + (render ? '/render' : ''), {
        method: render ? 'POST' : 'PUT',
        body: JSON.stringify(
          render
            ? { style }
            : {
                xhs: note,
                cards: cardDirty ? cards : undefined,
                card_order: reordered ? order : undefined,
              },
        ),
      })
      if (!render) {
        setPost(next.draft.xhs)
        setTitle(next.draft.xhs.titles[0])
        setCards(next.draft.cards)
        setOrder(cards.map((_, i) => i + 1))
      }
      update(next)
      toast(render || cardDirty ? '卡片、邮件和 ZIP 已更新' : '笔记已保存，邮件和 ZIP 已更新')
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setBusy('')
    }
  }
  async function saveCard(card: Card, id = order[editing!]) {
    const next = await api<Detail>(base + '/cards/' + id, { method: 'PUT', body: JSON.stringify(card) })
    setCards(cards.map((c, i) => (i === id - 1 ? next.draft.cards[i] : c)))
    update(next)
    toast('卡片已重绘，邮件和 ZIP 已更新')
  }
  function highlight() {
    const input = quoteInput.current!
    const start = input.selectionStart
    const end = input.selectionEnd
    const before = input.value.slice(0, start).replaceAll('=', '')
    const word = input.value.slice(start, end).replaceAll('=', '')
    input.focus()
    if (!word.trim() || word.trim() !== word) {
      toast('请先选中要高亮的文字，首尾不留空格。', 'error')
      return
    }
    const after = input.value.slice(end).replaceAll('=', '')
    setCards([{ ...cards[0], body: before + '==' + word + '==' + after }])
  }
  async function publish() {
    try {
      await navigator.clipboard.writeText(text)
    } catch {
      toast('复制失败，请允许剪贴板访问后重试。', 'error')
      return
    }
    window.open(publishUrl, '_blank', 'noopener,noreferrer')
    setLeaving(true)
    toast('已复制完整笔记，请在小红书创作平台粘贴')
  }
  const selected = post.hashtags
  return (
    <>
      <Desk
        busy={busy}
        invalid={invalid}
        dirty={dirty}
        save={() => save()}
        phone={
          <XhsPhone
            issueId={issue.id}
            cards={urls}
            spark={spark && (invalidQuote ? { ...spark, body: plain } : spark)}
            index={index}
            onIndex={setIndex}
            title={title}
            body={post.body}
            tags={selected}
            day={issue.day}
            brand={issue.brand}
            comment={post.first_comments[comment] || ''}
          />
        }
        footer={
          <>
            <a
              className="btn"
              href={zipPending ? undefined : issue.zip}
              aria-disabled={zipPending}
              title={zipPending ? '请先保存修改' : spark ? '下载发布包 ZIP' : '下载全套卡片 ZIP'}
              download="publish.zip"
            >
              <Download size={16} />
              {spark ? '下载发布包 ZIP' : '下载全套卡片 ZIP'}
            </a>
            <button className="btn" onClick={() => copy(text, '标题、正文和话题')}>
              <Copy size={16} />
              一键复制
            </button>
            <SyncAction
              platform="xiaohongshu"
              disabled={invalid || cardDirty || !!busy}
              manual={publish}
              payload={() => ({ title, body: post.body, hashtags: selected, images: urls })}
            />
          </>
        }
      >
        {spark ? (
          <section className="ar-block ar-spark">
            <div className="ar-row">
              <h3><Quote size={17} />极简大字报</h3>
              <div className="ar-buttons">
                <button className="ar-copy" onClick={highlight}>
                  <Highlighter size={14} />高亮选中文字
                </button>
                <Counter text={plain} min={8} max={22} />
              </div>
            </div>
            <textarea
              ref={quoteInput}
              rows={2}
              aria-label="大字报文字"
              aria-describedby="quote-hint"
              aria-invalid={invalidQuote}
              value={spark.body}
              placeholder="原来==装睡==也会这么累"
              onChange={(e) => setCards([{ ...spark, body: e.target.value }])}
            />
            <p id="quote-hint" className="ar-tip">
              写 8–22 字，用 <mark>==关键词==</mark> 标出一处高亮，无需手动换行。
            </p>
            <div className="ar-swatches" role="group" aria-label="大字报背景色">
              {Object.entries(sparkColors).map(([label, color]) => (
                <button
                  key={color}
                  style={{ backgroundColor: color }}
                  aria-pressed={spark.color === color}
                  onClick={() => setCards([{ ...spark, color }])}
                >
                  {spark.color === color && <Check size={14} />}
                  {label}
                </button>
              ))}
            </div>
            <div className="ar-row">
              <div className="ar-buttons">
                <OpenFolder issueId={issue.id} target="cards" />
                {cardDirty ? (
                  <button className="ar-copy" onClick={() => setCards(issue.draft.cards)}>撤销改图</button>
                ) : (
                  <>
                    <button className="ar-copy" onClick={() => setZoom(0)}><Scan size={14} />看大图</button>
                    <a className="ar-copy" href={urls[0]} download><Download size={14} />下载 PNG</a>
                  </>
                )}
              </div>
              <button
                className="btn small primary"
                disabled={invalidQuote}
                onClick={async () => {
                  setBusy('正在重绘…')
                  try {
                    await saveCard(spark, 1)
                  } catch (e) {
                    toast((e as Error).message, 'error')
                  } finally {
                    setBusy('')
                  }
                }}
              >
                <Paintbrush size={14} />{busy === '正在重绘…' ? busy : '保存并重绘'}
              </button>
            </div>
          </section>
        ) : (
          <section className="ar-block">
            <div className="ar-row">
              <h3>
                <Images size={17} />
                图片管理 <small>{cards.length} 张</small>
              </h3>
              <div className="ar-template">
                <select
                  aria-label="卡片模板"
                  value={style}
                  onChange={(e) => setStyle(e.target.value as Style)}
                >
                  <StyleOptions />
                </select>
                <button className="btn small" disabled={cardDirty} onClick={() => save(true)}>
                  <Paintbrush size={14} />
                  重新渲染
                </button>
              </div>
            </div>
            <DndContext
              sensors={sensors}
              collisionDetection={closestCenter}
              onDragEnd={({ active, over }) => {
                if (over && active.id !== over.id)
                  move(order.indexOf(Number(active.id)), order.indexOf(Number(over.id)))
              }}
            >
              <SortableContext items={order} strategy={horizontalListSortingStrategy}>
                <div className="ar-strip">
                  {order.map((id, i) => (
                    <Thumbnail
                      key={id}
                      pos={i}
                      id={id}
                      url={urls[i]}
                      current={i === index}
                      edit={() => {
                        setIndex(i)
                        setEditing(i)
                      }}
                      zoom={() => setZoom(i)}
                      cover={() => move(i, 0)}
                    />
                  ))}
                </div>
              </SortableContext>
            </DndContext>
            <div className="ar-row ar-tip">
              <span>{cardDirty ? '保存修改后将按新位置重绘卡片' : '拖动排序，点击图片编辑文字'}</span>
              <OpenFolder issueId={issue.id} target="cards" />
              <TemplateGallery
                available={Object.keys(styles).filter((s) => s !== 'viral_quote') as Style[]}
                selected={style}
                issueId={issue.id}
                choose={setStyle}
                reset={() => setStyle(issue.style)}
              />
            </div>
          </section>
        )}
        <section className={'ar-block ar-compose' + (spark ? ' ar-short' : '')}>
          <TitleField
            max={20}
            value={title}
            change={setTitle}
            choices={post.titles}
            formulas={post.title_formulas}
          />
          <textarea
            id="ar-body"
            aria-label="笔记正文"
            placeholder={spark ? '像和朋友聊天一样，写上一两句…' : '分享你的想法…'}
            value={post.body}
            onChange={(e) => setPost({ ...post, body: e.target.value })}
          />
          <div className="ar-body-foot">
            <button className="ar-copy" onClick={() => copy(post.body, '笔记正文')}>
              <Copy size={13} />
              复制正文
            </button>
            {spark ? (
              <span className="ar-tip">
                1–3 句，20–80 字　<Counter text={post.body.trim()} min={20} max={80} />
              </span>
            ) : <Counter text={post.body} max={1000} />}
          </div>
          <div className="ar-chips">
            {Array.from(new Set([...selected, ...saved.hashtags])).map((tag) => (
              <button key={tag} aria-pressed={selected.includes(tag)} onClick={() => toggleTag(tag)}>
                {tag}
                {selected.includes(tag) ? <X size={12} /> : <Plus size={12} />}
              </button>
            ))}
            {selected.length > 0 && (
              <button
                className="icon-btn"
                title="复制话题"
                onClick={() => copy(selected.join(' '), '话题')}
              >
                <Copy size={14} />
              </button>
            )}
          </div>
          {adding && (
            <div className="ar-add-tag">
              <input
                autoFocus
                aria-label="新话题"
                placeholder="话题名称，回车添加"
                value={customTag}
                onChange={(e) => setCustomTag(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.nativeEvent.isComposing) insert()
                  if (e.key === 'Escape') addInput(false)
                }}
              />
              <button className="btn small" onClick={insert}>
                添加
              </button>
            </div>
          )}
          <div className="ar-checks">
            <button className="ar-add" onClick={() => addInput(!adding)}>
              <Hash size={16} />
              添加话题
            </button>
            {active && <RiskCheck compact fields={fields} onReplace={replace} />}
          </div>
        </section>
        <details className="ar-block ar-fold" open={!!post.first_comments.length}>
          <summary>
            <MessageCircle size={17} />
            发布辅助设置<span className="ar-fold-note">推荐首评{saved.short_post && ' · 顺手发一条'}</span>
            <ChevronDown size={16} />
          </summary>
          {!post.first_comments.length && !post.short_post && (
            <p className="muted">这份历史稿件没有首评和短动态。新生成的稿件会带上这些内容。</p>
          )}
          {!!post.first_comments.length && (
            <section className="ar-extra">
              <h4>
                推荐首评 <small>选中后可在手机评论区预览</small>
              </h4>
              {post.first_comments.map((value, i) => (
                <div key={i}>
                  <input
                    type="radio"
                    name="first-comment"
                    aria-label={'预览首评 ' + (i + 1)}
                    checked={comment === i}
                    onChange={() => setComment(i)}
                  />
                  <textarea
                    rows={2}
                    aria-label={'首评 ' + (i + 1)}
                    value={value}
                    onChange={(e) =>
                      setPost({
                        ...post,
                        first_comments: post.first_comments.map((v, n) =>
                          n === i ? e.target.value : v,
                        ),
                      })
                    }
                  />
                  <button
                    className="icon-btn"
                    title={'复制首评 ' + (i + 1)}
                    onClick={() => copy(value, '首评')}
                  >
                    <Copy size={15} />
                  </button>
                </div>
              ))}
            </section>
          )}
          {saved.short_post && (
            <section className="ar-extra">
              <h4>
                顺手发一条 <small>朋友圈 / 即刻 · {[...post.short_post].length} 字</small>
              </h4>
              <div>
                <textarea
                  rows={4}
                  aria-label="短动态"
                  value={post.short_post}
                  onChange={(e) => setPost({ ...post, short_post: e.target.value })}
                />
                <button
                  className="icon-btn"
                  title="复制短动态"
                  onClick={() => copy(post.short_post, '短动态')}
                >
                  <Copy size={15} />
                </button>
              </div>
            </section>
          )}
        </details>
        <Review platform="xiaohongshu" edit={edit} />
      </Desk>
      {editing !== null && (
        <CardEditor
          number={editing + 1}
          card={cards[order[editing] - 1]}
          url={urls[editing]}
          onClose={() => setEditing(null)}
          save={saveCard}
        />
      )}
      {zoom !== null && <Lightbox cards={urls} index={zoom} onChange={setZoom} />}
      {leaving && (
        <Modal title="笔记已复制" onClose={() => setLeaving(false)}>
          <p>
            请在
            <a className="pick-link" href={publishUrl} target="_blank" rel="noreferrer">
              小红书创作服务平台
            </a>
            上传卡片、粘贴文案并手动发布。完成后可在本地登记发布状态。
          </p>
          {edit.metricsDirty && <p className="muted">请先保存复盘中的修改。</p>}
          <div className="ar-buttons mt-5">
            <button className="btn" onClick={() => setLeaving(false)}>
              关闭
            </button>
            <button
              className="btn ar-action"
              disabled={edit.metricsDirty || issue.metrics.xiaohongshu?.status === 'published'}
              onClick={async () => {
                try {
                  const metrics = await markXhsPublished(issue.id, issue.metrics)
                  update({ ...issue, metrics })
                  setLeaving(false)
                  toast('已在本地标记为已发布')
                } catch (e) {
                  toast((e as Error).message, 'error')
                }
              }}
            >
              {issue.metrics.xiaohongshu?.status === 'published' ? '已发布' : '标记为已发布'}
              <Check size={14} />
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}
