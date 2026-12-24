const studio = 'http://127.0.0.1:8000'
const byId = (id) => document.getElementById(id)
const retry = byId('retry')

async function load() {
  const { last } = await chrome.storage.local.get('last')
  if (last) {
    byId('previous').hidden = false
    byId('platform').textContent = '上次填表 · ' + (last.platform === 'wechat' ? '微信公众号' : '小红书')
    byId('cached').textContent = last.payload.title
    retry.disabled = false
    retry.onclick = async () => {
      retry.disabled = true
      const response = await chrome.runtime.sendMessage({
        type: 'STUDIO_RETRY',
        requestId: last.requestId,
      })
      if (response?.error) {
        byId('hint').textContent = response.error
        retry.disabled = false
      } else window.close()
    }
  }
  try {
    const response = await fetch(studio + '/api/outputs', { signal: AbortSignal.timeout(4000) })
    if (!response.ok) throw new Error()
    const [latest] = await response.json()
    byId('status').textContent = '已连接'
    byId('status').className = 'online'
    byId('latest').textContent = latest ? latest.topic : '暂时没有稿件'
    if (latest) {
      const detail = await fetch(studio + '/api/outputs/' + latest.id)
      if (detail.ok) {
        const { draft } = await detail.json()
        byId('latest').textContent = draft.xhs.titles[0]
      }
    }
  } catch {
    byId('status').textContent = '未连接'
    byId('latest').textContent = '请先在本机启动 pipeline serve。'
  }
}

byId('open').onclick = async () => {
  const [tab] = await chrome.tabs.query({ url: [studio + '/*', 'http://localhost:8000/*'] })
  if (tab) {
    await chrome.tabs.update(tab.id, { active: true })
    await chrome.windows.update(tab.windowId, { focused: true })
  } else await chrome.tabs.create({ url: studio + '/#archive' })
  window.close()
}
load()
