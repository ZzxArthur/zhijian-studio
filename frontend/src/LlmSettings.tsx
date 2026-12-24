import { useEffect, useState } from 'react'
import { AlertCircle, CheckCircle2, Cpu, Image as ImageIcon, RefreshCw, Save } from 'lucide-react'
import { api, toast } from './shared'

type ProviderId = 'deepseek' | 'openai' | 'custom'

type LlmSettings = {
  provider: ProviderId
  base_url: string
  api_key: string
  api_key_masked: string
  has_api_key: boolean
  model: string
  reasoning_effort: '' | 'low' | 'medium' | 'high'
  max_tokens: number
  json_mode: boolean
  polish: boolean
  image_base_url: string
  image_api_key: string
  image_api_key_masked: string
  has_image_api_key: boolean
  image_model: string
}

type LlmPayload = {
  settings: LlmSettings
  presets: {
    providers: Record<ProviderId, { label: string; base_url: string; models: string[] }>
    image_models: string[]
  }
}

export default function LlmSettingsPanel({ visible, onChange }: { visible: boolean; onChange: () => void }) {
  const [data, setData] = useState<LlmPayload>()
  const [remoteModels, setRemoteModels] = useState<string[]>([])
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [fetching, setFetching] = useState(false)
  const [error, setError] = useState('')
  const [testResult, setTestResult] = useState('')

  useEffect(() => {
    api<LlmPayload>('/api/llm')
      .then((res) => {
        setData(res)
        setError('')
      })
      .catch((e) => setError((e as Error).message))
  }, [])

  if (!visible) return null
  if (!data) {
    return (
      <div className="panel empty cfg-loading" role="status">
        {error || '正在读取模型与 API 配置…'}
      </div>
    )
  }

  const { settings, presets } = data

  function patch(updater: (draft: LlmSettings) => void) {
    setData((prev) => {
      if (!prev) return prev
      const next = structuredClone(prev)
      updater(next.settings)
      return next
    })
    setDirty(true)
    setError('')
  }

  function switchProvider(provider: ProviderId) {
    const preset = presets.providers[provider]
    patch((s) => {
      s.provider = provider
      if (preset?.base_url) s.base_url = preset.base_url
      if (preset?.models.length) s.model = preset.models[0]
    })
    setRemoteModels([])
    setTestResult('')
  }

  async function save() {
    setSaving(true)
    setError('')
    try {
      const res = await api<{ settings: LlmSettings }>('/api/llm', {
        method: 'PUT',
        body: JSON.stringify(settings),
      })
      setData((prev) => (prev ? { ...prev, settings: res.settings } : prev))
      setDirty(false)
      toast('模型与 API 配置已写入 .env 并立即生效（无需重启）')
      onChange()
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      toast(msg, 'error')
    } finally {
      setSaving(false)
    }
  }

  async function fetchModels() {
    setFetching(true)
    setError('')
    try {
      const res = await api<{ models: string[] }>('/api/llm/models', {
        method: 'POST',
        body: JSON.stringify({ base_url: settings.base_url, api_key: settings.api_key }),
      })
      setRemoteModels(res.models)
      toast(`已拉取 ${res.models.length} 个可用模型`)
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      toast(msg, 'error')
    } finally {
      setFetching(false)
    }
  }

  async function testConnection() {
    setTesting(true)
    setError('')
    setTestResult('')
    try {
      const res = await api<{ ok: boolean; model: string; reply: string }>('/api/llm/test', {
        method: 'POST',
        body: JSON.stringify({
          base_url: settings.base_url,
          api_key: settings.api_key,
          model: settings.model,
          reasoning_effort: settings.reasoning_effort,
        }),
      })
      const msg = `连通成功 · ${res.model} 回复：${res.reply}`
      setTestResult(msg)
      toast(msg)
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      toast(msg, 'error')
    } finally {
      setTesting(false)
    }
  }

  const presetModels = presets.providers[settings.provider]?.models || []
  const modelChoices = Array.from(new Set([settings.model, ...remoteModels, ...presetModels].filter(Boolean)))

  return (
    <fieldset className="cfg-editor" disabled={saving}>
      <div className="cfg-tools">
        <span className="cfg-name">
          .env {dirty && <span>未保存</span>}
        </span>
        <button type="button" className="btn" disabled={fetching} onClick={() => void fetchModels()}>
          <RefreshCw size={15} className={fetching ? 'animate-spin' : ''} />
          {fetching ? '拉取中…' : '拉取可用模型'}
        </button>
        <button type="button" className="btn" disabled={testing} onClick={() => void testConnection()}>
          <CheckCircle2 size={15} />
          {testing ? '测试中…' : '测试连通性'}
        </button>
        <button type="button" className="btn primary" onClick={() => void save()}>
          <Save size={16} />
          {saving ? '保存中…' : '保存配置'}
        </button>
      </div>

      {error && (
        <div className="cfg-error" role="alert">
          <AlertCircle size={17} />
          {error}
        </div>
      )}
      {testResult && (
        <div className="cfg-ok" role="status">
          <CheckCircle2 size={17} />
          {testResult}
        </div>
      )}

      <section className="panel cfg-section">
        <h2>
          <Cpu />
          写稿大模型 API <small>保存后同步写入 .env 并立即生效，无需重启服务</small>
        </h2>
        <div className="cfg-provider-tabs" role="group" aria-label="模型服务商预设">
          {(['deepseek', 'openai', 'custom'] as const).map((id) => (
            <button
              key={id}
              type="button"
              className={'btn small ' + (settings.provider === id ? 'primary' : '')}
              onClick={() => switchProvider(id)}
            >
              {presets.providers[id].label}
            </button>
          ))}
        </div>

        <div className="cfg-grid">
          <label className="field">
            API Base URL
            <input
              type="url"
              value={settings.base_url}
              placeholder="https://api.deepseek.com/v1"
              onChange={(e) => patch((s) => { s.base_url = e.target.value })}
            />
          </label>
          <label className="field">
            <span>
              API Key{' '}
              {settings.has_api_key && <small className="cfg-saved">已保存：{settings.api_key_masked}</small>}
            </span>
            <input
              type="password"
              value={settings.api_key}
              placeholder={settings.has_api_key ? '留空继续使用已保存密钥' : '粘贴 sk-... 密钥'}
              onChange={(e) => patch((s) => { s.api_key = e.target.value })}
            />
          </label>
          <label className="field">
            选择模型（预设 + 远程拉取）
            <select
              value={settings.model}
              onChange={(e) => patch((s) => { s.model = e.target.value })}
            >
              {modelChoices.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            手动填写模型 ID
            <input
              type="text"
              value={settings.model}
              placeholder="例如 deepseek-flash / gpt-4.1"
              onChange={(e) => patch((s) => { s.model = e.target.value })}
            />
          </label>
        </div>

        <div className="cfg-grid cfg-limits" style={{ marginTop: 20 }}>
          <label className="field">
            <span>
              推理强度 <small>reasoning_effort</small>
            </span>
            <select
              value={settings.reasoning_effort}
              onChange={(e) =>
                patch((s) => {
                  s.reasoning_effort = e.target.value as '' | 'low' | 'medium' | 'high'
                })
              }
            >
              <option value="low">low（推荐 · 出稿快且不易超限）</option>
              <option value="medium">medium（均衡 · 耗时较长）</option>
              <option value="high">high（深度推理 · 最慢）</option>
              <option value="">不传（非推理模型 / 通用接口）</option>
            </select>
          </label>
          <label className="field">
            <span>
              最大输出 Token <small>含推理思考，建议 ≥ 16384</small>
            </span>
            <input
              type="number"
              min={1024}
              max={65536}
              step={1024}
              value={settings.max_tokens}
              onChange={(e) => patch((s) => { s.max_tokens = e.target.valueAsNumber || 16384 })}
            />
          </label>
          <label className="field">
            JSON 严格输出模式
            <select
              value={settings.json_mode ? 'on' : 'off'}
              onChange={(e) => patch((s) => { s.json_mode = e.target.value === 'on' })}
            >
              <option value="on">开启（推荐）</option>
              <option value="off">关闭（部分中转兼容）</option>
            </select>
          </label>
        </div>

        <label className="cfg-toggle">
          <input
            type="checkbox"
            checked={settings.polish}
            onChange={(e) => patch((s) => { s.polish = e.target.checked })}
          />
          <span>
            开启二轮「去 AI 味」润色 <small>额外调用一次模型精修口吻，会增加耗时与 Token 消耗</small>
          </span>
        </label>
      </section>

      <section className="panel cfg-section">
        <h2>
          <ImageIcon />
          可选生图 API <small>仅在「编辑方向」勾选「生成额外插图」时使用，留空沿用上方密钥</small>
        </h2>
        <div className="cfg-grid cfg-limits">
          <label className="field">
            生图 Base URL（选填）
            <input
              type="url"
              value={settings.image_base_url}
              placeholder="留空沿用上方 LLM 地址"
              onChange={(e) => patch((s) => { s.image_base_url = e.target.value })}
            />
          </label>
          <label className="field">
            <span>
              生图 API Key{' '}
              {settings.has_image_api_key && (
                <small className="cfg-saved">已保存：{settings.image_api_key_masked}</small>
              )}
            </span>
            <input
              type="password"
              value={settings.image_api_key}
              placeholder="留空沿用上方 LLM 密钥"
              onChange={(e) => patch((s) => { s.image_api_key = e.target.value })}
            />
          </label>
          <label className="field">
            生图模型 ID（选填）
            <input
              type="text"
              list="image-model-presets"
              value={settings.image_model}
              placeholder="例如 gpt-image-1（留空关闭）"
              onChange={(e) => patch((s) => { s.image_model = e.target.value })}
            />
            <datalist id="image-model-presets">
              {presets.image_models.map((m) => (
                <option key={m} value={m} />
              ))}
            </datalist>
          </label>
        </div>
      </section>
    </fieldset>
  )
}
