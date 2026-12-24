import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  Blend,
  Bookmark,
  CassetteTape,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  FileText,
  Flame,
  GalleryVerticalEnd,
  Images,
  LoaderCircle,
  LibraryBig,
  Mail,
  PenLine,
  Play,
  Quote,
  Radio,
  Sparkles,
  X,
} from 'lucide-react'
import { StyleOptions, TemplateGallery } from './TemplateGallery'
import { kinds, type Idea } from './Ideas'
import type { Studio } from './App'
import { api, Modal, modes, sparkColors, styles, toast, type Issue, type Reference, type Style } from './shared'

const choices = [
  { id: 'auto', title: '自动轮换', hint: '按排期和权重', icon: Sparkles },
  { id: 'hot', title: modes.hot, hint: '追踪新鲜资讯', icon: Flame },
  { id: 'nostalgia', title: modes.nostalgia, hint: '从语料库找灵感', icon: CassetteTape },
  { id: 'hybrid', title: modes.hybrid, hint: '新资讯与老金句', icon: Blend },
  { id: 'spark', title: modes.spark, hint: '单图引发接龙', icon: Quote },
] as const
const stages = {
  collect: '采集选题',
  generate: '生成稿件',
  render: '渲染卡片',
  package: '打包归档',
  mail: '邮件投递',
  done: '完成',
}
type Job = {
  id: string
  status: 'running' | 'success' | 'failed'
  stage: keyof typeof stages
  logs: string[]
  output_id: string | null
}
type Form = {
  mode: Issue['mode'] | 'auto'
  style: Style | 'auto'
  topic: string
  dry_run: boolean
  mock_llm: boolean
}
const initial: Form = {
  mode: 'auto',
  style: 'auto',
  topic: '',
  dry_run: true,
  mock_llm: false,
}

function Switch({
  value,
  change,
  label,
  help,
}: {
  value: boolean
  change: (value: boolean) => void
  label: string
  help: string
}) {
  return (
    <div className="switch-item">
      <button type="button" role="switch" aria-checked={value} onClick={() => change(!value)}>
        <span className="switch-track" />
        {label}
      </button>
      <span className="tip" tabIndex={0} aria-label={help}>
        <CircleHelp size={15} />
        <span role="tooltip">{help}</span>
      </span>
    </div>
  )
}

const targetChoices = [
  { id: 'xhs_cards', label: '小红书多页卡片', tab: 'xhs' },
  { id: 'xhs_spark', label: '小红书大字报', tab: 'xhs' },
  { id: 'wechat', label: '微信公众号', tab: 'article' },
  { id: 'douyin', label: '抖音图文', tab: 'douyin' },
  { id: 'zhihu', label: '知乎回答', tab: 'zhihu' },
  { id: 'toutiao', label: '微头条', tab: 'toutiao' },
] as const
type TargetChoice = (typeof targetChoices)[number]['id']

export default function Dashboard({
  studio,
  issue,
  onChange,
  idea,
  reference,
  clearReference,
  onClear,
}: {
  idea?: Idea
  reference?: Reference
  clearReference: () => void
  onClear: () => void
  studio?: Studio
  issue?: Issue
  onChange: () => void
}) {
  const [normal, setNormal] = useState<Form>(initial)
  const [targetPlatform, setTargetPlatform] = useState<TargetChoice>('xhs_cards')
  const referenceStyle = reference?.style === 'viral_quote' ? undefined : reference?.style
  useEffect(() => {
    if (reference) {
      setNormal({ ...initial, mode: reference.mode, style: referenceStyle ?? 'auto' })
      if (reference.mode === 'spark') setTargetPlatform('xhs_spark')
    } else setNormal((prev) => (prev.mode === 'idea' ? { ...prev, mode: 'auto' } : prev))
  }, [reference])
  const [selection, setSelection] = useState<Pick<Form, 'style' | 'topic'>>({ style: 'auto', topic: '' })
  const [ideaSpark, setIdeaSpark] = useState(false)
  useEffect(() => {
    if (!idea) return
    setSelection({ topic: idea.title, style: referenceStyle ?? idea.style })
    setIdeaSpark(normal.mode === 'spark')
  }, [idea?.id, idea?.title, idea?.style])
  const spark = idea ? ideaSpark : normal.mode === 'spark'
  const form = idea
    ? { ...normal, ...selection, mode: spark ? 'spark' : 'auto', idea_id: idea.id }
    : normal
  const [job, setJob] = useState<Job | null>(null)
  const [posting, setPosting] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [showLog, setShowLog] = useState(false)
  const [pollError, setPollError] = useState('')
  const running = job?.status === 'running' || posting
  const status = job?.status
  const jobId = job?.id
  const logEnd = useRef<HTMLDivElement>(null)
  function patch(values: Partial<Form>) {
    if (idea && ('topic' in values || 'style' in values))
      setSelection((prev) => ({ ...prev, ...values }))
    else setNormal((prev) => ({ ...prev, ...values }))
  }
  function selectMode(mode: Form['mode']) {
    if (reference && (mode === 'spark') !== (reference.mode === 'spark')) clearReference()
    if (idea) setIdeaSpark(mode === 'spark')
    else patch({ mode })
    if (mode === 'spark') setTargetPlatform('xhs_spark')
    else if (targetPlatform === 'xhs_spark') setTargetPlatform('xhs_cards')
  }
  function selectPlatform(next: TargetChoice) {
    setTargetPlatform(next)
    if (next === 'xhs_spark') {
      if (idea) setIdeaSpark(true)
      else patch({ mode: 'spark' })
    } else if (spark) {
      if (idea) setIdeaSpark(false)
      else patch({ mode: 'auto' })
    }
  }

  useEffect(() => {
    api<Job | null>('/api/jobs/latest')
      .then((j) => {
        if (j) {
          setJob((previous) => previous || j)
          if (j.status === 'running') setShowLog(true)
        }
      })
      .catch((e) => setPollError(e.message))
  }, [])
  useEffect(() => {
    if (status !== 'running') return
    let active = true
    let timer: number
    async function poll() {
      try {
        const next = await api<Job | null>('/api/jobs/latest')
        if (!active) return
        setJob(next)
        setPollError('')
        if (!next) {
          toast('服务已重启，请检查归档。', 'error')
          return
        }
        if (next.status !== 'running') {
          onChange()
          if (next.status === 'success' && reference) clearReference()
          if (next.status === 'success') toast('新一期已生成')
          else toast('运行失败，请查看日志。', 'error')
          return
        }
      } catch (e) {
        if (!active) return
        setPollError((e as Error).message)
      }
      timer = window.setTimeout(poll, 600)
    }
    timer = window.setTimeout(poll, 350)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [status, jobId, onChange])
  useEffect(() => {
    const log = logEnd.current
    if (log) log.scrollTop = log.scrollHeight
  }, [job?.logs, showLog])

  async function start() {
    setConfirm(false)
    setPosting(true)
    try {
      const next = await api<Job>('/api/run', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          style: spark ? studio?.spark_style : form.style,
          target_platform: targetPlatform,
          reuse_id: reference?.id,
        }),
      })
      setJob(next)
      setShowLog(true)
      setPollError('')
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setPosting(false)
    }
  }
  return (
    <>
      <form
        className="creator panel"
        onSubmit={(e) => {
          e.preventDefault()
          if (!running) form.dry_run ? void start() : setConfirm(true)
        }}
      >
        <fieldset disabled={running} className="min-w-0">
          {reference && (
            <section className="chosen-idea mb-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <strong>复用《{reference.topic}》的结构</strong>
                <button type="button" className="rules-link" onClick={clearReference}>
                  <X size={15} />
                  取消复用
                </button>
              </div>
              <p>
                {modes[reference.mode]} · {styles[reference.style]}。
                {idea ? '本次围绕新选题创作。' : '填写新选题，或留空自动选择其他素材。'}
              </p>
              <details className="mt-2 text-sm">
                <summary className="cursor-pointer">查看标题公式与篇幅节奏</summary>
                <p>{reference.structure}</p>
              </details>
            </section>
          )}
          {idea ? (
            <section className="chosen-idea">
              <div className="flex items-center justify-between gap-3">
                <strong>
                  <LibraryBig size={17} />
                  选题库 #{idea.id} · {idea.kind === 'story' ? '虚构故事' : kinds[idea.kind]}
                </strong>
                <button type="button" className="rules-link" onClick={onClear}>
                  <X size={15} />
                  取消选题
                </button>
              </div>
              <p>{idea.summary}</p>
              <b>{idea.question}</b>
              <div className="muted mt-3 text-sm">本次只围绕这条选题创作，跳过新闻采集和语料抽选。</div>
              <div className="segmented mt-3" role="group" aria-label="生成模式">
                <button
                  type="button"
                  aria-pressed={!spark}
                  className={spark ? '' : 'active'}
                  onClick={() => selectMode('auto')}
                >
                  <Images size={15} />
                  多页卡片
                </button>
                <button
                  type="button"
                  aria-pressed={spark}
                  className={spark ? 'active' : ''}
                  onClick={() => selectMode('spark')}
                >
                  <Quote size={15} />
                  {modes.spark}
                </button>
              </div>
            </section>
          ) : (
            <>
              <div className="flex justify-between items-center mb-4">
                <h2 className="modelabel">生成模式</h2>
                <a className="rules-link" href="#settings">
                  轮换设置
                  <ChevronRight size={15} />
                </a>
              </div>
              <div className="mode-grid" role="group" aria-label="生成模式">
                {(reference?.mode === 'idea'
                  ? [
                      {
                        id: 'idea' as const,
                        title: modes.idea,
                        hint: '从题库匹配新素材',
                        icon: LibraryBig,
                      },
                      ...choices.slice(1),
                    ]
                  : choices
                ).map(({ id, title, hint, icon: Icon }) => (
                  <button
                    key={id}
                    type="button"
                    className={'mode-pick ' + id}
                    aria-pressed={form.mode === id}
                    onClick={() => selectMode(id)}
                  >
                    <span className="mode-ink">
                      <Icon size={25} strokeWidth={1.8} />
                    </span>
                    <span>
                      <strong>{title}</strong>
                      <small>{hint}</small>
                    </span>
                    {form.mode === id && (
                      <i>
                        <Check size={11} strokeWidth={3} />
                      </i>
                    )}
                  </button>
                ))}
              </div>
            </>
          )}
          <div className="topic-fields">
            <div className="field">
              <span className="flex items-center justify-between">
                <label htmlFor="today-topic">
                  今日选题<small>{idea ? '可改写' : '选填'}</small>
                </label>
                <a className="pick-link" href="#ideas">
                  <LibraryBig size={15} />
                  {idea ? '更换选题' : '从选题库挑选'}
                </a>
              </span>
              <div className="input-icon">
                <PenLine size={17} />
                <input
                  id="today-topic"
                  placeholder={
                    idea?.title ||
                    (reference ? '填写新选题，留空更换素材' : '输入临时选题，留空按配置自动选题')
                  }
                  maxLength={100}
                  value={form.topic}
                  onChange={(e) => patch({ topic: e.target.value })}
                />
              </div>
            </div>
            {spark ? (
              <div className="field">
                <span>单图模板 <small>随机配色</small></span>
                <div className="spark-style">
                  {styles.viral_quote}
                  <span aria-label="五种马卡龙底色">
                    {Object.values(sparkColors).map((color) => (
                      <i key={color} style={{ backgroundColor: color }} />
                    ))}
                  </span>
                </div>
              </div>
            ) : (
              <div className="field">
                <span className="flex items-center justify-between">
                  <label htmlFor="card-style">卡片模板</label>
                  {studio && (
                    <TemplateGallery
                      available={studio.styles}
                      selected={form.style}
                      ideaId={idea?.id}
                      reset={() => patch({ style: 'auto' })}
                      choose={(style) => patch({ style })}
                    />
                  )}
                </span>
                <div className="input-icon">
                  <GalleryVerticalEnd size={17} />
                  <select
                    id="card-style"
                    value={form.style}
                    onChange={(e) => patch({ style: e.target.value as Form['style'] })}
                  >
                    <option value="auto">{idea ? '按推荐模板' : '自动匹配'}</option>
                    <StyleOptions available={studio?.styles ?? []} recommended={idea?.style} />
                  </select>
                </div>
              </div>
            )}
          </div>
          {spark && (
            <p className="spark-guide">
              一张大字报配 20–80 字口语短文，用两条备选首评邀请大家接龙。生成后可在「审核与发布」改字换色。
            </p>
          )}
          <div className="field" style={{ marginTop: 18 }}>
            <span>
              目标发布平台 <small>单选 · 每次只精写所选这一个平台，出稿更快且不浪费额度</small>
            </span>
            <div
              className="segmented"
              role="group"
              aria-label="目标发布平台"
              style={{ flexWrap: 'wrap', marginTop: 6, width: 'fit-content' }}
            >
              {targetChoices.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={targetPlatform === item.id}
                  className={targetPlatform === item.id ? 'active' : ''}
                  onClick={() => selectPlatform(item.id)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>
          <div className="runbar">
            <div className="toggles">
              <Switch
                value={form.dry_run}
                change={(dry_run) => patch({ dry_run })}
                label="仅生成不发信"
                help="Dry-run · 只保存本地审稿包，不发送邮件。使用真实模型时仍可能计费。"
              />
              <Switch
                value={form.mock_llm}
                change={(mock_llm) => patch({ mock_llm })}
                label="模拟生成"
                help="Mock LLM · 使用离线示例生成排版样稿，不调用模型，也不消耗语料。"
              />
            </div>
            <button disabled={running || !studio} className="btn primary run-button" type="submit">
              {running ? (
                <LoaderCircle className="animate-spin" size={17} />
              ) : (
                <Play fill="currentColor" size={16} />
              )}
              {running ? '运行中…' : '立即运行'}
            </button>
          </div>
          {!form.mock_llm && (
            <div className="cost-note">
              {studio?.llm_model
                ? `当前模型：${studio.llm_model}${studio.llm_reasoning_effort ? `（推理 ${studio.llm_reasoning_effort}）` : ''} · 上限 ${studio.llm_max_tokens || 16384} tokens，可能产生费用。`
                : '将调用已配置的模型服务，可能产生费用。'}{' '}
              <a href="#settings/api" className="underline">
                配置模型与 API →
              </a>
            </div>
          )}
        </fieldset>
      </form>
      {confirm && (
        <Modal title="确认生成并发送邮件" onClose={() => setConfirm(false)}>
          <p>
            本次将{form.mock_llm ? '生成模拟稿' : '调用模型写稿'}，完成后向 <b>{studio?.recipient}</b>{' '}
            发送审稿包。
          </p>
          <div className="flex justify-end gap-3 mt-6">
            <button className="btn" onClick={() => setConfirm(false)}>
              取消
            </button>
            <button className="btn primary" onClick={start}>
              确认运行并发送
            </button>
          </div>
        </Modal>
      )}
      {pollError && <div className="alert-bar">{pollError}</div>}
      {job && (
        <section className={'task-log panel ' + job.status} aria-live="polite">
          <button className="task-heading" aria-expanded={showLog} onClick={() => setShowLog((v) => !v)}>
            {running ? (
              <Radio size={17} />
            ) : job.status === 'success' ? (
              <Check size={17} />
            ) : (
              <X size={17} />
            )}
            <strong>
              {job.status === 'failed'
                ? '运行失败 · ' + stages[job.stage]
                : running
                  ? stages[job.stage]
                  : '运行完成'}
            </strong>
            <span>运行日志</span>
            <ChevronDown size={16} />
          </button>
          {showLog && (
            <>
              <div className="stage-meter">
                <span
                  style={{
                    width:
                      job.status === 'success'
                        ? '100%'
                        : (Object.keys(stages).indexOf(job.stage) + 1) * 16 + '%',
                  }}
                />
              </div>
              <div ref={logEnd} className="log-lines">
                {job.logs.map((line, i) => (
                  <div key={i}>{line}</div>
                ))}
                {!job.logs.length && '正在准备任务…'}
              </div>
            </>
          )}
        </section>
      )}
      <div className="latest-title">
        <h2>最新一期</h2>
        <a href="#archive">
          查看全部
          <ArrowRight size={16} />
        </a>
      </div>
      {!studio ? (
        <div className="panel empty">正在读取工作台…</div>
      ) : !issue ? (
        <div className="panel empty">
          <Images size={28} />
          还没有稿件。运行一次后，可在这里预览最新一期。
        </div>
      ) : (
        <Latest key={issue.cards[0]} issue={issue} />
      )}
    </>
  )
}

function Latest({ issue }: { issue: Issue }) {
  const [page, setPage] = useState(0)
  const [zoom, setZoom] = useState<number>()
  const reel = useRef<HTMLDivElement>(null)
  const url = '#archive/' + issue.id
  function slide(step: number) {
    const strip = reel.current
    if (!strip) return
    strip.scrollBy({ left: (strip.firstElementChild!.clientWidth + 12) * step, behavior: 'smooth' })
  }
  return (
    <section className={'latest panel' + (issue.mode === 'spark' ? ' single' : '')}>
      <div className="issue-intro">
        <div className="issue-kicker">
          <span>{modes[issue.mode]}</span>
          <time>{issue.day.replaceAll('-', '.')}</time>
          {issue.mock && <small>模拟稿</small>}
        </div>
        <h3>{issue.topic}</h3>
        <p>{issue.angle}</p>
        {issue.materials.length > 0 && (
          <div className="material-line">
            <Bookmark size={14} />
            <span title={issue.materials.join('、')}>{issue.materials.join('、')}</span>
          </div>
        )}
        <div className="shortcuts">
          <a href={url + '/xhs'}>
            <Images size={16} />
            小红书
          </a>
          <a href={url + '/article'}>
            <FileText size={16} />
            微信公众号
          </a>
          <a href={url + '/mail'}>
            <Mail size={16} />
            邮件
          </a>
        </div>
      </div>
      <div className="gallery">
        <div className="gallery-meta">
          <span>
            {styles[issue.style]} · {issue.cards.length} 张卡片
          </span>
          {issue.cards.length > 1 && (
            <div className="flex items-center gap-2">
              <button
                className="icon-btn"
                disabled={page <= 0}
                onClick={() => slide(-1)}
                aria-label="上一张卡片"
              >
                <ChevronLeft size={16} />
              </button>
              <button
                className="icon-btn"
                disabled={page >= 1 || !issue.cards.length}
                onClick={() => slide(1)}
                aria-label="下一张卡片"
              >
                <ChevronRight size={16} />
              </button>
            </div>
          )}
        </div>
        <div
          className="reel"
          ref={reel}
          onScroll={({ currentTarget: el }) =>
            setPage(el.scrollLeft / Math.max(1, el.scrollWidth - el.clientWidth - 1))
          }
        >
          {issue.cards.map((card, i) => (
            <button key={card} onClick={() => setZoom(i)}>
              <img src={card} alt={'预览卡片 ' + (i + 1)} />
            </button>
          ))}
        </div>
      </div>
      {zoom !== undefined && (
        <Modal
          title={'卡片预览　' + (zoom + 1) + ' / ' + issue.cards.length}
          onClose={() => setZoom(undefined)}
          width={560}
        >
          <img src={issue.cards[zoom]} alt="卡片大图" className="max-h-[65dvh] mx-auto" />
          <div className="mt-5 flex items-center justify-between">
            <button className="btn" disabled={zoom === 0} onClick={() => setZoom(zoom - 1)}>
              上一张
            </button>
            <a className="btn" href={issue.cards[zoom]} download>
              下载原图
            </a>
            <button
              className="btn"
              disabled={zoom === issue.cards.length - 1}
              onClick={() => setZoom(zoom + 1)}
            >
              下一张
            </button>
          </div>
        </Modal>
      )}
    </section>
  )
}
