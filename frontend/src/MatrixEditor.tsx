import { useRef, useState } from 'react'
import {
  Check,
  Copy,
  Download,
  ExternalLink,
  Images,
  MessageSquareText,
  Music2,
  Newspaper,
  Save,
} from 'lucide-react'
import { api, copy, toast } from './shared'
import {
  Counter,
  Lightbox,
  type Detail,
  type EditorProps,
  type ExtraPlatforms,
} from './PublishTools'
import { WechatArticle, copyWechat } from './WechatArticle'
import RiskCheck from './RiskCheck'
import './matrix.css'

export type PlatformEdits = Partial<{
  douyin: NonNullable<ExtraPlatforms['douyin']>
  zhihu: NonNullable<ExtraPlatforms['zhihu']>
  toutiao: NonNullable<ExtraPlatforms['toutiao']>
}>
type Props = Pick<EditorProps, 'issue' | 'update' | 'busy' | 'setBusy'> & {
  tab: keyof PlatformEdits
  edits: PlatformEdits
  setEdits: (edits: PlatformEdits) => void
}

const platformNames: Record<string, string> = {
  xhs_spark: '小红书大字报',
  xhs_cards: '小红书多页卡片',
  wechat: '微信公众号',
  douyin: '抖音图文',
  zhihu: '知乎回答',
  toutiao: '微头条',
}

export default function MatrixEditor({
  issue,
  update,
  busy,
  setBusy,
  tab,
  edits,
  setEdits,
}: Props) {
  const preview = useRef<HTMLDivElement>(null)
  const [source, setSource] = useState(false)
  const [zoom, setZoom] = useState<number | null>(null)
  const extra = issue.draft.extra_platforms
  const activeData = edits[tab] ?? extra?.[tab]
  if (!extra || !activeData) {
    const generated = issue.target_platform && platformNames[issue.target_platform]
    return (
      <section className="panel empty">
        <p>
          {generated
            ? `本期已按单平台模式定向生成「${generated}」，未同时生成当前平台文案。`
            : '本期未生成当前平台文案，可切换到已生成的平台查看，或在工作台/热点雷达单独选择此平台生成。'}
        </p>
        <div className="flex flex-wrap justify-center gap-2 mt-3">
          <a className="btn" href="#today">
            去今日工作台选平台
          </a>
          <a className="btn" href="#radar">
            去热点雷达选素材
          </a>
        </div>
      </section>
    )
  }
  const dy = edits.douyin ?? extra.douyin ?? { caption: '', hashtags: [], bgm: '', pinned_comments: [''] }
  const zh = edits.zhihu ?? extra.zhihu ?? { question: '', answer: '' }
  const tt = edits.toutiao ?? extra.toutiao ?? { body: '', image_indices: [1] }
  const tags = dy.hashtags.join(' ')
  const selected = tt.image_indices
  const isToutiao = tab === 'toutiao'
  const base = '/api/outputs/' + issue.id
  const zip =
    base +
    '/cards.zip?v=' +
    issue.version +
    (isToutiao ? selected.map((i) => '&page=' + i).join('') : '')
  const dirty = !!edits[tab]
  const editDy = (patch: Partial<typeof dy>) => setEdits({ ...edits, douyin: { ...dy, ...patch } })
  const editZh = (patch: Partial<typeof zh>) => setEdits({ ...edits, zhihu: { ...zh, ...patch } })
  const editTt = (patch: Partial<typeof tt>) => setEdits({ ...edits, toutiao: { ...tt, ...patch } })

  async function save() {
    setBusy('正在保存…')
    try {
      const revised = { ...extra, [tab]: edits[tab] }
      if (tab === 'douyin') revised.douyin = { ...dy, hashtags: tags.trim().split(/\s+/) }
      const next = await api<Detail>(base, {
        method: 'PUT',
        body: JSON.stringify({ extra_platforms: revised }),
      })
      const remaining = { ...edits }
      delete remaining[tab]
      setEdits(remaining)
      update(next)
      toast('已保存当前平台文案并更新发布包')
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setBusy('')
    }
  }

  function toggle(page: number) {
    if (selected.includes(page)) {
      if (selected.length === 1) return toast('微头条至少保留一张配图', 'error')
      editTt({ image_indices: selected.filter((i) => i !== page) })
    } else if (selected.length < 3) {
      editTt({ image_indices: [...selected, page] })
    } else toast('最多选三张配图，请先取消一张', 'error')
  }

  return (
    <>
      {issue.radar && (
        <div className="mx-origin">
          <span>
            {issue.mock && '模拟稿 · '}
            {issue.radar.source_name}
          </span>
          {issue.radar.url ? (
            <a href={issue.radar.url} target="_blank" rel="noreferrer">
              {issue.radar.title} ↗
            </a>
          ) : (
            <span>{issue.radar.title}</span>
          )}
        </div>
      )}
      <fieldset className="ar-blocks mx-fields" disabled={!!busy}>
        {tab === 'douyin' && (
          <>
            <section className="ar-block">
              <div className="ar-row">
                <h3>
                  <Music2 size={18} />
                  抖音图文文案
                </h3>
                <Counter text={dy.caption} max={60} min={1} />
              </div>
              <textarea
                aria-label="抖音短文案"
                className="mx-lead"
                rows={2}
                value={dy.caption}
                onChange={(e) => editDy({ caption: e.target.value })}
              />
              <label className="mx-label">
                话题标签 <small>3–5 个，带 #，用空格分隔</small>
                <input
                  value={tags}
                  aria-label="抖音话题标签"
                  onChange={(e) => editDy({ hashtags: e.target.value.split(' ') })}
                />
              </label>
              <RiskCheck
                compact
                fields={{
                  文案: dy.caption,
                  话题: tags,
                  配乐: dy.bgm,
                  ...Object.fromEntries(
                    dy.pinned_comments.map((c, i) => ['置顶评论' + (i + 1), c]),
                  ),
                }}
                onReplace={(p) =>
                  editDy({
                    caption: p.文案 ?? dy.caption,
                    hashtags: p.话题?.split(' ') ?? dy.hashtags,
                    bgm: p.配乐 ?? dy.bgm,
                    pinned_comments: dy.pinned_comments.map((c, i) => p['置顶评论' + (i + 1)] ?? c),
                  })
                }
              />
            </section>
            <section className="ar-block">
              <div className="ar-row">
                <h3>
                  <Music2 size={17} />
                  配乐建议 · BGM
                </h3>
                <button className="ar-copy" onClick={() => copy(dy.bgm, '配乐建议')}>
                  <Copy size={14} />
                  复制建议
                </button>
              </div>
              <textarea
                rows={2}
                aria-label="配乐建议"
                value={dy.bgm}
                onChange={(e) => editDy({ bgm: e.target.value })}
              />
              <h3>
                <MessageSquareText size={17} />
                置顶评论
              </h3>
              {dy.pinned_comments.map((line, i) => (
                <div className="mx-pin" key={i}>
                  <textarea
                    rows={2}
                    value={line}
                    aria-label={'置顶评论' + (i + 1)}
                    onChange={(e) =>
                      editDy({
                        pinned_comments: dy.pinned_comments.map((v, n) =>
                          i === n ? e.target.value : v,
                        ),
                      })
                    }
                  />
                  <button className="ar-copy" onClick={() => copy(line, '置顶评论')}>
                    <Copy size={14} />
                    复制
                  </button>
                </div>
              ))}
            </section>
          </>
        )}
        {tab === 'zhihu' && (
          <section className="ar-block">
            <div className="ar-row">
              <h3>
                <MessageSquareText size={18} />
                知乎问题
              </h3>
              <button className="ar-copy" onClick={() => copy(zh.question, '问题')}>
                <Copy size={14} />
                复制问题
              </button>
              <Counter text={zh.question} max={50} min={1} />
            </div>
            <input
              aria-label="知乎问题"
              className="mx-lead"
              value={zh.question}
              onChange={(e) => editZh({ question: e.target.value })}
            />
            <div className="ar-checks">
              <div className="segmented">
                <button className={source ? '' : 'active'} onClick={() => setSource(false)}>
                  回答预览
                </button>
                <button className={source ? 'active' : ''} onClick={() => setSource(true)}>
                  编辑 Markdown
                </button>
              </div>
              <RiskCheck
                compact
                fields={{ 问题: zh.question, 回答: zh.answer }}
                onReplace={(p) =>
                  editZh({ question: p.问题 ?? zh.question, answer: p.回答 ?? zh.answer })
                }
              />
            </div>
            {source && (
              <textarea
                className="ar-source"
                aria-label="知乎回答"
                value={zh.answer}
                rows={18}
                onChange={(e) => editZh({ answer: e.target.value })}
              />
            )}
            <div ref={preview} className={source ? 'sr-only' : 'ar-prose'} aria-hidden={source}>
              <WechatArticle body={zh.answer} theme="minimal" />
            </div>
          </section>
        )}
        {isToutiao && (
          <section className="ar-block">
            <div className="ar-row">
              <h3>
                <Newspaper size={18} />
                微头条正文 <small>150–400 字</small>
              </h3>
              <Counter text={tt.body} min={150} max={400} />
            </div>
            <textarea
              aria-label="微头条正文"
              rows={10}
              value={tt.body}
              onChange={(e) => editTt({ body: e.target.value })}
            />
            <RiskCheck
              compact
              fields={{ 正文: tt.body }}
              onReplace={(p) => editTt({ body: p.正文 })}
            />
          </section>
        )}
        {tab !== 'zhihu' && (
          <section className="ar-block mx-gallery">
            <div className="ar-row">
              <h3>
                <Images size={18} />
                {isToutiao ? '微头条配图' : '本期图集'}
                <small>
                  {isToutiao
                    ? '已选 ' + selected.length + ' / 3'
                    : issue.cards.length + ' 张 · 3:4'}
                </small>
              </h3>
              <span className="muted">
                {isToutiao ? '点击选图，按选择顺序打包' : '与小红书共用，点击放大'}
              </span>
            </div>
            <div className="mx-grid">
              {issue.cards.map((url, i) => {
                const order = selected.indexOf(i + 1)
                return (
                  <figure key={url}>
                    <button
                      className="mx-thumb"
                      aria-label={(isToutiao ? '选择配图 ' : '查看卡片 ') + (i + 1)}
                      aria-pressed={isToutiao ? order >= 0 : undefined}
                      onClick={() => (isToutiao ? toggle(i + 1) : setZoom(i))}
                    >
                      <img src={url} alt={issue.draft.cards[i]?.title} />
                      {isToutiao && <span>{order >= 0 ? order + 1 : ''}</span>}
                    </button>
                    <figcaption>
                      <button onClick={() => setZoom(i)}>查看第 {i + 1} 张</button>
                      <a download href={url} aria-label={'下载第 ' + (i + 1) + ' 张'}>
                        <Download size={15} />
                      </a>
                    </figcaption>
                  </figure>
                )
              })}
            </div>
          </section>
        )}
      </fieldset>
      <footer className="ar-footer mx-footer">
        <button
          className={'btn ar-save' + (dirty ? ' pending' : '')}
          onClick={save}
          disabled={!dirty || !!busy}
        >
          {dirty ? <Save size={16} /> : <Check size={16} />}
          {busy || '保存修改'}
          {dirty && <i />}
        </button>
        {tab === 'zhihu' ? (
          <>
            <a
              className="btn"
              href="https://www.zhihu.com/creator"
              target="_blank"
              rel="noreferrer"
            >
              <ExternalLink size={15} />
              知乎创作中心
            </a>
            <button className="btn" onClick={() => copy(zh.answer, '知乎回答 Markdown')}>
              <Copy size={15} />
              复制 Markdown
            </button>
            <button className="btn primary" onClick={() => copyWechat(preview.current!, '知乎')}>
              <Copy size={15} />
              复制富文本
            </button>
          </>
        ) : (
          <>
            {isToutiao && (
              <a className="btn" href="https://mp.toutiao.com/" target="_blank" rel="noreferrer">
                <ExternalLink size={15} />
                头条号后台
              </a>
            )}
            <a className="btn" href={zip} download>
              <Download size={15} />
              {isToutiao ? '下载选中配图' : '下载卡片 ZIP'}
            </a>
            <button
              className="btn primary"
              onClick={() =>
                isToutiao ? copy(tt.body, '微头条') : copy(dy.caption + '\n\n' + tags, '文案和话题')
              }
            >
              <Copy size={15} />
              {isToutiao ? '复制微头条' : '复制文案和话题'}
            </button>
          </>
        )}
      </footer>
      {zoom !== null && <Lightbox cards={issue.cards} index={zoom} onChange={setZoom} />}
    </>
  )
}
