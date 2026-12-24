import { useEffect, useState } from 'react'
import {
  AlertCircle,
  Braces,
  CalendarDays,
  FilePenLine,
  LayoutList,
  Palette,
  Pencil,
  Plus,
  Rss,
  Save,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import { parseDocument } from 'yaml'
import { StyleOptions } from './TemplateGallery'
import { api, Modal, toast, modes, type Style, type Mode } from './shared'
import LlmSettingsPanel from './LlmSettings'
import { radarPlatforms } from './Radar'
import './settings.css'

type ConfigName = keyof typeof configNames
type SettingsTab = ConfigName | 'api'
type Direction = {
  manual_topic: string
  direction: string
  persona: string
  tone: string
  interests: string[]
  banned_topics: string[]
  weights: Partial<Record<Mode, number>>
  schedule: Partial<Record<number, Mode>>
  cooldown_days: number
  style: Style | 'auto'
  style_by_mode: Record<Mode, Style>
  brand: string
  font: string
  generate_images: boolean
}
type Source = {
  kind: 'rss' | 'dailyhot' | 'reddit'
  platform?: keyof typeof radarPlatforms
  name: string
  url: string
  enabled: boolean
}
type Sources = {
  sources: Source[]
  extract_text: boolean
  timeout_seconds: number
  limit_per_source: number
  max_age_days: number
}
type Rule = { category: string; word: string; replacement?: string }
type Config = { yaml: string; data: Direction | Sources | { words: Rule[] } }
type Update = (
  path: (string | number)[],
  value?: string | number | boolean | string[] | Source | Rule,
) => void

const configNames = { direction: '编辑方向', sources: '采集来源', sensitive_words: '敏感词词库' }
const categories = ['极限广告词', '平台引流限流词', '高风险违规词']
const weekdays = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
const modeList: Mode[] = ['hot', 'nostalgia', 'hybrid']
function parseYaml(source: string) {
  const parsed = parseDocument(source, { compat: 'yaml-1.1' })
  if (parsed.errors.length) throw new Error('请检查 YAML 格式，' + parsed.errors[0].message)
  return parsed
}

function DirectionForm({ data, edit }: { data: Direction; edit: Update }) {
  const total = modeList.reduce((sum, mode) => sum + Number(data.weights[mode] || 0), 0)
  return (
    <>
      <section className="panel cfg-section">
        <h2>
          <FilePenLine />
          选题与表达
        </h2>
        <div className="cfg-grid">
          <label className="field cfg-wide">
            <span>
              今日指定选题 <small>持续生效，使用后请清空</small>
            </span>
            <input
              maxLength={100}
              value={data.manual_topic}
              placeholder="留空时由流水线选题"
              onChange={(e) => edit(['manual_topic'], e.target.value)}
            />
          </label>
          <label className="field cfg-wide">
            长期选题方向
            <textarea
              rows={2}
              value={data.direction}
              onChange={(e) => edit(['direction'], e.target.value)}
            />
          </label>
          {(['interests', 'banned_topics'] as const).map((key) => (
            <label className="field" key={key}>
              <span>
                {key === 'interests' ? '近期关注' : '禁用话题'} <small>逗号分隔</small>
              </span>
              <input
                defaultValue={data[key].join('，')}
                onChange={(e) =>
                  edit(
                    [key],
                    e.target.value
                      .split(/[，,、]/)
                      .map((s) => s.trim())
                      .filter(Boolean),
                  )
                }
              />
            </label>
          ))}
          <label className="field">
            账号人设
            <textarea
              rows={3}
              value={data.persona}
              onChange={(e) => edit(['persona'], e.target.value)}
            />
          </label>
          <label className="field">
            写作口吻
            <textarea rows={3} value={data.tone} onChange={(e) => edit(['tone'], e.target.value)} />
          </label>
        </div>
      </section>
      <section className="panel cfg-section">
        <h2>
          <CalendarDays />
          模式轮换
        </h2>
        <p className="muted">自动模式优先采用星期排期，其余日期按权重抽选。</p>
        <div className="cfg-week">
          {weekdays.map((name, i) => (
            <label key={name} className="field">
              {name}
              <select
                value={data.schedule[i + 1] || ''}
                onChange={(e) => edit(['schedule', i + 1], e.target.value || undefined)}
              >
                <option value="">按权重</option>
                <option value="hot">热点</option>
                <option value="nostalgia">怀旧</option>
                <option value="hybrid">混搭</option>
              </select>
            </label>
          ))}
        </div>
        <div className="cfg-grid cfg-weights">
          {modeList.map((mode) => (
            <label key={mode} className="field">
              <span>
                {modes[mode]}权重{' '}
                <small>
                  {total > 0 ? Math.round((100 * (data.weights[mode] || 0)) / total) + '%' : '—'}
                </small>
              </span>
              <input
                type="number"
                min="0"
                step="any"
                value={data.weights[mode] ?? 0}
                onChange={(e) =>
                  edit(['weights', mode], e.target.value === '' ? '' : e.target.valueAsNumber)
                }
              />
            </label>
          ))}
          <label className="field">
            语料冷却天数
            <input
              type="number"
              min="0"
              value={data.cooldown_days}
              onChange={(e) =>
                edit(['cooldown_days'], e.target.value === '' ? '' : e.target.valueAsNumber)
              }
            />
          </label>
        </div>
      </section>
      <section className="panel cfg-section">
        <h2>
          <Palette />
          署名与卡片模板
        </h2>
        <div className="cfg-grid">
          <label className="field">
            卡片署名
            <input maxLength={12} value={data.brand} onChange={(e) => edit(['brand'], e.target.value)} />
          </label>
          <label className="field">
            中文字体
            <input
              placeholder="使用模板默认字体"
              value={data.font}
              onChange={(e) => edit(['font'], e.target.value)}
            />
          </label>
        </div>
        <div className="cfg-grid cfg-weights">
          <label className="field">
            默认模板
            <select value={data.style} onChange={(e) => edit(['style'], e.target.value)}>
              <option value="auto">随模式切换</option>
              <StyleOptions />
            </select>
          </label>
          {modeList.map((mode) => (
            <label key={mode} className="field">
              {modes[mode]}模板
              <select
                disabled={data.style !== 'auto'}
                value={data.style_by_mode[mode]}
                onChange={(e) => edit(['style_by_mode', mode], e.target.value)}
              >
                <StyleOptions />
              </select>
            </label>
          ))}
        </div>
        <label className="cfg-toggle">
          <input
            type="checkbox"
            checked={data.generate_images}
            onChange={(e) => edit(['generate_images'], e.target.checked)}
          />
          <span>
            生成额外插图 <small>需配置 IMAGE_MODEL，调用生图服务可能产生费用</small>
          </span>
        </label>
      </section>
    </>
  )
}

function SourcesForm({ data, edit }: { data: Sources; edit: Update }) {
  return (
    <>
      <section className="panel cfg-section">
        <h2>
          <Rss />
          订阅与热榜 <small>已启用 {data.sources.filter((s) => s.enabled !== false).length} 个</small>
        </h2>
        <p className="muted">
          启用后参与日常写稿，也用作<a href="#radar" className="underline">热点雷达</a>的默认勾选。雷达每日采集以雷达页保存的勾选为准。来源改名后请重新勾选。
        </p>
        {data.sources.length === 0 && (
          <p className="empty">还没有采集来源，可添加 RSS、Atom 订阅或热榜接口。</p>
        )}
        {data.sources.map((source, index) => {
          const key = ['sources', index]
          return (
            <div className="cfg-source" key={index}>
              <label className="field">
                类型
                <select value={source.kind} onChange={(e) => edit([...key, 'kind'], e.target.value)}>
                  <option value="rss">RSS / Atom</option>
                  <option value="dailyhot">热榜 API</option>
                  <option value="reddit">Reddit</option>
                </select>
              </label>
              <label className="field">
                所属平台
                <select value={source.platform ?? ''} onChange={(e) => edit([...key, 'platform'], e.target.value || undefined)}>
                  <option value="">自动识别</option>
                  {Object.entries(radarPlatforms).map(([id, name]) => (
                    <option key={id} value={id}>{name}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                来源名称
                <input
                  value={source.name}
                  placeholder="例如 少数派"
                  onChange={(e) => edit([...key, 'name'], e.target.value)}
                />
              </label>
              <label className="field cfg-url">
                {source.kind === 'rss' ? '订阅地址' : source.kind === 'reddit' ? 'Reddit JSON 地址' : 'DailyHotApi 地址'}
                <input
                  type="url"
                  value={source.url}
                  placeholder="https://"
                  onChange={(e) => edit([...key, 'url'], e.target.value)}
                />
              </label>
              <div className="cfg-source-actions">
                <label className="cfg-toggle">
                  <input
                    type="checkbox"
                    checked={source.enabled ?? true}
                    onChange={(e) => edit([...key, 'enabled'], e.target.checked)}
                  />
                  启用
                </label>
                <button
                  className="icon-btn"
                  aria-label={'移除' + (source.name || '新来源')}
                  title="移除来源"
                  onClick={() => edit(key)}
                >
                  <Trash2 size={16} />
                </button>
              </div>
            </div>
          )
        })}
        <button
          className="btn"
          onClick={() =>
            edit(['sources', data.sources.length], { kind: 'rss', name: '', url: '', enabled: true })
          }
        >
          <Plus size={16} />
          添加来源
        </button>
      </section>
      <section className="panel cfg-section">
        <h2>采集规则</h2>
        <div className="cfg-grid cfg-limits">
          {(
            [
              ['max_age_days', '新闻时效（天）'],
              ['limit_per_source', '每个来源最多采集（条）'],
              ['timeout_seconds', '请求超时（秒）'],
            ] as const
          ).map(([key, label]) => (
            <label key={key} className="field">
              {label}
              <input
                type="number"
                min={key === 'timeout_seconds' ? '0.1' : '1'}
                step={key === 'timeout_seconds' ? 'any' : '1'}
                value={data[key]}
                onChange={(e) => edit([key], e.target.value === '' ? '' : e.target.valueAsNumber)}
              />
            </label>
          ))}
        </div>
        <label className="cfg-toggle">
          <input
            type="checkbox"
            checked={data.extract_text}
            onChange={(e) => edit(['extract_text'], e.target.checked)}
          />
          <span>
            提取网页正文 <small>会逐条访问原文，仅在站点允许时使用</small>
          </span>
        </label>
      </section>
    </>
  )
}

function WordsForm({ words, edit }: { words: Rule[]; edit: Update }) {
  const [filter, setFilter] = useState('')
  const [query, setQuery] = useState('')
  const [index, setIndex] = useState<number>()
  const visible = words
    .map((rule, i) => ({ ...rule, i }))
    .filter(
      (rule) =>
        (!filter || rule.category === filter) &&
        [rule.word, rule.replacement || ''].some((s) =>
          s.toLowerCase().includes(query.trim().toLowerCase()),
        ),
    )

  return (
    <section className="panel cfg-section">
      <h2>
        <ShieldCheck />
        敏感词词库 <small>共 {words.length} 条</small>
      </h2>
      <p className="muted">
        本地词库按字面匹配，仅供人工审稿。添加、修改或移除后，请点击「保存配置」使改动生效。
      </p>
      <div className="cfg-word-tools">
        <input
          type="search"
          aria-label="搜索敏感词或推荐替换"
          placeholder="搜索敏感词或推荐替换"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <select aria-label="筛选风险分类" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">全部分类</option>
          {categories.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
        <button className="btn" onClick={() => setIndex(words.length)}>
          <Plus size={16} />
          添加敏感词
        </button>
      </div>
      <div className="cfg-word-list">
        {visible.length === 0 ? (
          <p className="empty">
            {words.length ? '没有匹配的词条，试试其他关键词或分类。' : '词库为空，可添加需要检查的词。'}
          </p>
        ) : (
          <div className="cfg-word cfg-word-head">
            <span>敏感词</span>
            <span>分类</span>
            <span>推荐替换</span>
            <span>操作</span>
          </div>
        )}
        {visible.map(({ i, word, replacement, category }) => (
          <div key={i} className="cfg-word">
            <strong>{word}</strong>
            <span>{category}</span>
            {replacement ? <span>→ {replacement}</span> : <small>仅提示</small>}
            <div>
              <button className="icon-btn" title={'编辑「' + word + '」'} onClick={() => setIndex(i)}>
                <Pencil size={15} />
              </button>
              <button
                className="icon-btn danger"
                title={'移除「' + word + '」'}
                onClick={() => edit(['words', i])}
              >
                <Trash2 size={16} />
              </button>
            </div>
          </div>
        ))}
      </div>
      {index !== undefined && (
        <Modal
          title={index === words.length ? '添加敏感词' : '编辑敏感词'}
          onClose={() => setIndex(undefined)}
        >
          <form
            className="cfg-word-form"
            onSubmit={(e) => {
              e.preventDefault()
              const entry = new FormData(e.currentTarget)
              const category = String(entry.get('category'))
              const word = String(entry.get('word')).trim()
              const replacement = String(entry.get('replacement')).trim()
              edit(['words', index], { word, category, replacement })
              setIndex(undefined)
              if (filter && filter !== category) setFilter('')
              setQuery(word)
            }}
          >
            <label className="field">
              敏感词
              <input name="word" defaultValue={words[index]?.word} required pattern=".*\S.*" />
            </label>
            <label className="field">
              风险分类
              <select name="category" defaultValue={words[index]?.category || filter || categories[0]}>
                {categories.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </label>
            <label className="field">
              推荐替换
              <input
                name="replacement"
                defaultValue={words[index]?.replacement}
                placeholder="留空时仅提示，需自行核对原意"
              />
            </label>
            <div>
              <button type="button" className="btn" onClick={() => setIndex(undefined)}>
                取消
              </button>
              <button type="submit" className="btn primary">
                应用到词库
              </button>
            </div>
          </form>
        </Modal>
      )}
    </section>
  )
}

function Editor({
  name,
  visible,
  onChange,
}: {
  name: ConfigName
  visible: boolean
  onChange: () => void
}) {
  const path = '/api/config/' + name
  const [file, setFile] = useState<Config>()
  const [doc, setDoc] = useState<ReturnType<typeof parseDocument>>()
  const [raw, setRaw] = useState(false)
  const [source, setSource] = useState('')
  const [error, setError] = useState('')
  const [dirty, setDirty] = useState(false)
  const [busy, setBusy] = useState(false)

  function load(value: Config, parsed: ReturnType<typeof parseDocument> = parseYaml(value.yaml)) {
    setFile(value)
    setSource(value.yaml)
    setDoc(parsed)
  }
  useEffect(() => {
    api<Config>(path)
      .then(load)
      .catch((e) => setError(e.message))
  }, [path])

  if (!visible) return null
  if (!file || !doc)
    return (
      <div className="panel empty cfg-loading" role="status">
        {error || '正在读取配置…'}
      </div>
    )

  const data = { ...file.data, ...doc.toJS() }
  const edit: Update = (keys, value) => {
    const next = doc.clone()
    if (keys[0] === 'schedule' && !next.has('schedule')) next.set('schedule', next.createNode({}))
    if (value === undefined) next.deleteIn(keys)
    else next.setIn(keys, typeof value === 'object' ? next.createNode(value) : value)
    setDoc(next)
    setDirty(true)
    setError('')
  }

  const submit = async (save: boolean) => {
    setError('')
    setBusy(true)
    try {
      const yaml = raw ? source : doc.toString({ lineWidth: 0 })
      if (!save && !raw) {
        setSource(yaml)
        setRaw(true)
        return
      }
      const parsed = raw ? parseYaml(yaml) : doc
      const result = await api<Config>(save ? path : path + '/validate', {
        method: save ? 'PUT' : 'POST',
        body: JSON.stringify({ yaml }),
      })
      load(result, parsed)
      if (save) {
        setDirty(false)
        toast(configNames[name] + '已保存')
        onChange()
      } else setRaw(false)
    } catch (e) {
      const message = (e as Error).message
      setError(message)
      toast(message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <fieldset className="cfg-editor" disabled={busy}>
      <div className="cfg-tools">
        <span className="cfg-name">
          {name}.yaml {dirty && <span>未保存</span>}
        </span>
        <div className="segmented">
          <button
            className={!raw ? 'active' : ''}
            aria-pressed={!raw}
            onClick={() => raw && submit(false)}
          >
            <LayoutList size={15} />
            表单
          </button>
          <button
            className={raw ? 'active' : ''}
            aria-pressed={raw}
            onClick={() => !raw && submit(false)}
          >
            <Braces size={15} />
            YAML 源码
          </button>
        </div>
        <button className="btn primary" onClick={() => submit(true)}>
          <Save size={16} />
          {busy ? '校验中…' : '保存配置'}
        </button>
      </div>
      {error && (
        <div className="cfg-error" role="alert">
          <AlertCircle size={17} />
          {error}
        </div>
      )}
      {raw ? (
        <textarea
          className="cfg-code"
          aria-label="YAML 源码"
          spellCheck={false}
          value={source}
          onChange={(e) => {
            setSource(e.target.value)
            setError('')
            setDirty(true)
          }}
        />
      ) : name === 'direction' ? (
        <DirectionForm data={data} edit={edit} />
      ) : name === 'sources' ? (
        <SourcesForm data={data} edit={edit} />
      ) : (
        <WordsForm words={data.words} edit={edit} />
      )}
    </fieldset>
  )
}

const tabNames: Record<SettingsTab, string> = {
  direction: '编辑方向',
  api: '模型与 API',
  sources: '采集来源',
  sensitive_words: '敏感词词库',
}

export default function Settings({
  onChange,
  showSources,
  initialTab,
}: {
  onChange: () => void
  showSources?: boolean
  initialTab?: string
}) {
  const defaultTab: SettingsTab =
    initialTab === 'api' || initialTab === 'sources' || initialTab === 'sensitive_words'
      ? initialTab
      : showSources
        ? 'sources'
        : 'direction'
  const [name, setName] = useState<SettingsTab>(defaultTab)
  return (
    <div className="cfg-root">
      <div className="cfg-nav" aria-label="配置文件">
        {(Object.keys(tabNames) as SettingsTab[]).map((id) => (
          <button key={id} aria-pressed={name === id} onClick={() => setName(id)}>
            {tabNames[id]}
          </button>
        ))}
      </div>
      <LlmSettingsPanel visible={name === 'api'} onChange={onChange} />
      {(Object.keys(configNames) as ConfigName[]).map((id) => (
        <Editor key={id} name={id} visible={name === id} onChange={onChange} />
      ))}
    </div>
  )
}
