const local = 'http://127.0.0.1:8000'
const studioOrigins = [local, 'http://localhost:8000']
const destinations = {
  xiaohongshu: 'https://creator.xiaohongshu.com/publish/publish',
  wechat: 'https://mp.weixin.qq.com/',
}

// Keep fetches in the worker, confined to the two types of generated PNGs.
async function readImage(path) {
  const url = new URL(path, local)
  if (
    !studioOrigins.includes(url.origin) ||
    !/^\/outputs\/\d{4}-\d{2}-\d{2}\/(?:versions\/\d{6}-\d{6}\/)?(?:cards\/\d+|wechat\/(?:lead|square))\.png$/.test(
      url.pathname,
    )
  ) {
    throw new Error('只能读取本机归档中的卡片或公众号封面。')
  }
  const name = url.pathname.split('/').pop()
  const response = await fetch(local + url.pathname + url.search, {
    credentials: 'omit',
    redirect: 'error',
    signal: AbortSignal.timeout(15000),
  }).catch(() => {
    throw new Error('无法读取 ' + name + '，请检查本机 8000 端口的纸间服务。')
  })
  if (!response.ok || !response.headers.get('Content-Type')?.startsWith('image/png')) {
    throw new Error(name + ' 读取失败，请刷新归档并检查图片。')
  }
  const blob = await response.blob()
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(new Error('图片读取失败：' + name))
    reader.readAsDataURL(blob)
  })
}

async function report(task, message, result) {
  const { requestId, platform, source } = task
  // The editor might have closed while the author was signing in.
  await chrome.tabs
    .sendMessage(source, {
      type: result ? 'STUDIO_SYNC_RESULT' : 'STUDIO_SYNC_PROGRESS',
      requestId,
      platform,
      message,
      ...result,
    })
    .catch(() => {})
}

async function start(job, preferred) {
  const { requestId, platform, payload, source } = job
  const entry = destinations[platform]
  const origin = new URL(entry).origin
  await report(job, '正在读取本地图片…')
  const images = job.files || (await Promise.all(payload.images.map(readImage)))
  // Normal archives fit in local storage. For larger sets, retain the original
  // ordered URLs and read them on demand instead of requesting unlimitedStorage.
  job.files = images
  if (new Blob([JSON.stringify(job)]).size > chrome.storage.local.QUOTA_BYTES - 1024) delete job.files
  await chrome.storage.local.set({ last: job })

  const tabs = (await chrome.tabs.query({ url: origin + '/*' })).filter(
    tab => !/^\/s(?:\/|$)/.test(new URL(tab.url).pathname),
  )
  tabs.sort((a, b) => b.lastAccessed - a.lastAccessed)
  const wx = platform === 'wechat'
  const editor = (tab) => (wx ? tab.url.includes('appmsg') : tab.url.startsWith(origin + '/publish/'))
  let target = tabs.find((t) => t.id === preferred)
  // 微信的图文列表和编辑器均可能包含 appmsg，优先激活已就绪的编辑器。
  if (wx && !target) {
    for (const tab of tabs.filter(editor)) {
      const ready = await chrome.tabs.sendMessage(tab.id, { type: 'STUDIO_PROBE' }).catch(() => false)
      if (ready) {
        target = tab
        break
      }
    }
  }
  target ||= tabs.find(editor) || tabs[0]
  const navigate = !target || (!wx && !editor(target))
  if (!target) target = await chrome.tabs.create({ url: 'about:blank', active: true })
  const task = { platform, requestId, source, target: target.id, expires: Date.now() + 600000 }
  // Store the destination before navigating. A new document checks in at idle.
  await chrome.storage.session.set({ pending: task })
  await report(job, '正在打开' + (wx ? '微信公众号' : '小红书') + '编辑页…')
  await chrome.tabs.update(target.id, navigate ? { active: true, url: entry } : { active: true })
  await chrome.windows.update(target.windowId, { focused: true })
  if (navigate) return

  // A tab opened before installation may not have a content script yet.
  try {
    await chrome.tabs.sendMessage(target.id, { type: 'STUDIO_WAKE' })
  } catch {
    const scripts = chrome.runtime
      .getManifest()
      .content_scripts.find((s) => s.matches.includes(origin + '/*'))
    await chrome.scripting.executeScript({ target: { tabId: target.id }, files: scripts.js })
  }
}

async function handle(msg, sender) {
  const origin = new URL(sender.url).origin
  const samples = msg.type === 'STUDIO_SKILLS_IMPORT'
  if (samples || msg.type === 'STUDIO_RADAR_INGEST') {
    const allowed = [
      'https://www.xiaohongshu.com', 'https://xiaohongshu.com',
      'https://www.zhihu.com', 'https://zhihu.com', 'https://mp.weixin.qq.com',
    ]
    if (samples) allowed.push('https://www.douyin.com', 'https://douyin.com', 'https://zhuanlan.zhihu.com')
    if (!allowed.includes(origin)) throw new Error('请在支持的内容页收录。')
    const response = await fetch(local + (samples ? '/api/skills/samples/import' : '/api/radar/ingest'), {
      method: 'POST', credentials: 'omit', redirect: 'error',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(msg.items),
    })
    if (!response.ok) {
      const error = await response.json().catch(() => null)
      throw new Error(error?.detail || '收录失败（' + response.status + '），请检查纸间编辑室版本和页面内容。')
    }
    return response.json()
  }
  if (msg.type === 'STUDIO_SYNC_PUBLISH' && studioOrigins.includes(origin)) {
    const { requestId, platform, payload } = msg
    if (
      !Object.hasOwn(destinations, platform) ||
      !payload?.title?.trim() ||
      !Array.isArray(payload.images)
    ) {
      throw new Error('缺少平台、标题或图片列表，请刷新后重试。')
    }
    await start({ requestId, platform, source: sender.tab.id, payload })
    return { ok: true }
  }
  if (msg.type === 'STUDIO_RETRY') {
    const { last } = await chrome.storage.local.get('last')
    if (!last || (msg.requestId && last.requestId !== msg.requestId)) {
      throw new Error('这份稿件已不在最近一次同步中，请回纸间编辑室重新选择。')
    }
    await start(last, sender.tab?.id)
    return { ok: true }
  }

  const { pending } = await chrome.storage.session.get('pending')
  if (!pending || new URL(destinations[pending.platform]).origin !== origin) return null
  if (Date.now() > pending.expires) {
    await chrome.storage.session.remove('pending')
    return null
  }
  const { platform, requestId, target, expires } = pending
  const sameTab = sender.tab.id === target
  // WeChat opens “写新图文” either in place or in a fresh tab with its own URL.
  if (
    !sameTab &&
    !(
      platform === 'wechat' &&
      pending.waiting &&
      sender.url.includes('appmsg') &&
      msg.type === 'STUDIO_CHECK'
    )
  )
    return null
  if (msg.type === 'STUDIO_CHECK') {
    const { last } = await chrome.storage.local.get('last')
    if (!last || requestId !== last.requestId) return null
    if (!msg.editor) {
      if (!pending.waiting || !sameTab) {
        await chrome.storage.session.set({
          pending: { ...pending, target: sender.tab.id, waiting: true },
        })
        await report(
          pending,
          platform === 'wechat'
            ? '请在微信后台点击「写新图文」，进入编辑页后自动填入。'
            : '请登录并进入小红书图文编辑页。',
          { waiting: true, success: [], failed: [] },
        )
      }
      return { requestId, platform, expires, title: last.payload.title }
    }
    await chrome.storage.session.set({ pending: { ...pending, target: sender.tab.id, waiting: false } })
    await report(pending, '正在写入图片和文案，请在平台页核对…')
    const images =
      last.files ||
      (await Promise.all(last.payload.images.map(readImage)).catch(async (error) => {
        await chrome.storage.session.remove('pending')
        await report(pending, error.message, { success: [], failed: [error.message] })
        throw error
      }))
    return { requestId, platform, payload: { ...last.payload, images, id: requestId } }
  }
  if (msg.requestId !== requestId) return null
  if (msg.type === 'STUDIO_FINISH') {
    await chrome.storage.session.remove('pending')
    const { success, failed, message } = msg
    await report(pending, message, { success, failed, waiting: false })
  }
  return { ok: true }
}

// Session storage is private to the worker. Dismiss the old page when a new tab takes over.
chrome.storage.session.onChanged.addListener(({ pending }) => {
  const previous = pending?.oldValue
  if (previous?.waiting && previous.target !== pending.newValue?.target) {
    chrome.tabs.sendMessage(previous.target, {
      type: 'STUDIO_DISMISS',
      requestId: previous.requestId,
    }).catch(() => {})
  }
})

chrome.runtime.onMessage.addListener((msg, sender, respond) => {
  handle(msg, sender).then(respond, (e) => respond({ error: e.message }))
  return true
})
