// Only the local editor can start a transfer. Platform scripts never see its messages.
;(() => {
  const origin = location.origin
  if (!['http://127.0.0.1:8000', 'http://localhost:8000'].includes(origin)) return
  const ready = { type: 'STUDIO_SYNC_READY', version: chrome.runtime.getManifest().version }
  const post = (data) => window.postMessage(data, origin)

  chrome.runtime.onMessage.addListener((message) => {
    if (['STUDIO_SYNC_PROGRESS', 'STUDIO_SYNC_RESULT'].includes(message.type)) post(message)
  })
  window.addEventListener('message', async (event) => {
    if (event.source !== window || event.origin !== origin || !event.data) return
    const { type, requestId, platform, payload } = event.data
    if (type === 'STUDIO_SYNC_PING' && chrome.runtime.id) post(ready)
    if (type !== 'STUDIO_SYNC_PUBLISH') return
    try {
      const reply = await chrome.runtime.sendMessage({ type, requestId, platform, payload })
      if (reply?.error) throw new Error(reply.error)
    } catch (e) {
      const message = chrome.runtime.id ? e.message : '扩展已更新，请刷新纸间编辑室后重试。'
      post({ type: 'STUDIO_SYNC_RESULT', requestId, platform, message, success: [], failed: [message] })
    }
  })
  post(ready)
})()
