// One isolated panel per platform document. No page scripts or external assets.
;(() => {
  if (globalThis.studioPanel) return
  globalThis.studioPanel = true
  const wx = location.hostname === 'mp.weixin.qq.com'
  const form = globalThis.studioForm
  const send = (msg) => chrome.runtime.sendMessage(msg)
  const host = document.createElement('aside')
  host.id = 'zhijian-sync'
  const shadow = host.attachShadow({ mode: 'open' })
  let waiting,
    timer,
    running = false

  function clear() {
    clearInterval(timer)
    waiting = null
    host.remove()
  }

  function show(heading, summary, details = [], images = [], retry) {
    shadow.innerHTML = `<style>
      :host { all:initial; position:fixed; right:18px; top:22px; z-index:2147483647;
        width:min(346px,calc(100vw - 36px)); color:#2a2822; font:14px/1.65 system-ui,"Microsoft YaHei",sans-serif; }
      section{padding:16px 19px 18px;border:1px solid #dad3c5;border-radius:15px;
        background:#fffdf8;box-shadow:0 12px 38px #28140424;overflow-wrap:anywhere}
      header,footer{display:flex;align-items:center;gap:8px}
      header{font-size:13px;color:#776d60}
      i{width:8px;height:8px;background:#ab452f;border-radius:2px;transform:rotate(45deg)}
      button,a{font:inherit;font-size:13px;cursor:pointer;text-decoration:none;color:#95402a}
      button{padding:6px 13px;border-radius:18px;border:0;background:#ac412d;color:white}
      #close{margin-left:auto;background:none;font:21px/1 system-ui;color:#716459;padding:0 3px}
      h3{font:600 18px/1.5 "Songti SC",serif;margin:10px 0 4px}
      p{margin:0;color:#5c574e} small{display:block;color:#9c422a;margin-top:5px;font-size:13px}
      footer{margin-top:14px;flex-wrap:wrap;gap:14px}footer:empty{display:none}
      a:hover{text-decoration:underline}button:hover{opacity:.85}
    </style>
    <section role="status"><header><i></i>纸间编辑室 · 仅填表<button id="close" aria-label="关闭">×</button></header>
      <h3></h3><p></p><div></div><footer></footer></section>`
    shadow.querySelector('h3').textContent = heading
    shadow.querySelector('p').textContent = summary
    for (const item of details) {
      const line = document.createElement('small')
      line.textContent = item
      shadow.querySelector('div').append(line)
    }
    const footer = shadow.querySelector('footer')
    if (retry) {
      const button = document.createElement('button')
      button.textContent = waiting ? '手动填入' : '重试填表'
      button.onclick = retry
      footer.append(button)
    }
    if (wx)
      images.forEach((src, i) => {
        const a = document.createElement('a')
        a.href = src
        a.download = i ? 'square.png' : 'lead.png'
        a.textContent = i ? '下载方图' : '下载头图'
        footer.append(a)
      })
    shadow.querySelector('#close').onclick = () => {
      if (waiting)
        send({
          type: 'STUDIO_FINISH',
          requestId: waiting,
          message: '已取消等待编辑页。',
          success: [],
          failed: ['已取消等待'],
        })
      clear()
    }
    if (!host.isConnected) document.documentElement.append(host)
  }

  async function check() {
    if (running) return
    running = true
    let requestId
    try {
      const job = await send({ type: 'STUDIO_CHECK', editor: form.isEditor() })
      if (!job) return clear()
      if (job.error) throw new Error(job.error)
      requestId = job.requestId
      clear()
      if (!job.payload) {
        waiting = requestId
        show(
          '纸间编辑室已就绪',
          '《' + job.title + '》',
          [
            wx
              ? '请点击「写新图文」。进入编辑页后将自动填入。'
              : '请先登录，进入「上传图文」页面后自动填入。',
            '等待 10 分钟，关闭此提示可取消。',
          ],
          [],
          check,
        )
        timer = setInterval(() => {
          if (Date.now() > job.expires) {
            clear()
            show('等待已结束', '请从扩展菜单重填，或回编辑室重新选择。')
          } else if (form.isEditor()) check()
        }, 800)
        return
      }
      show('正在填入…', '《' + job.payload.title + '》')
      const result = await form.fill(job.payload)
      const title = result.failed.length ? '还有内容待核对' : '纸间同步完成'
      const note = wx
        ? '请核对封面与排版，手动保存草稿或发表。'
        : '请核对图片上传状态、文字和话题，手动点击发布。'
      const summary = [...result.success, note].join(' · ')
      show(title, summary, result.failed, job.payload.images, async () => {
        const reply = await send({ type: 'STUDIO_RETRY', requestId })
        if (reply?.error) show('无法重填', reply.error)
      })
      const message = title + '。' + (result.failed.length ? result.failed.join('；') : summary)
      await send({ type: 'STUDIO_FINISH', requestId, ...result, message })
    } catch (e) {
      const message = e.message || '请刷新平台页面后重试。'
      show('未能完成填表', message, ['请回到纸间编辑室重新同步，或用扩展菜单重试。'])
      if (requestId)
        await send({ type: 'STUDIO_FINISH', requestId, message, success: [], failed: [message] })
    } finally {
      running = false
    }
  }

  chrome.runtime.onMessage.addListener((msg, sender, reply) => {
    if (msg.type === 'STUDIO_PROBE') return reply(form.isEditor())
    if (msg.type === 'STUDIO_DISMISS' && waiting === msg.requestId) clear()
    if (msg.type === 'STUDIO_WAKE') {
      reply({ ok: true })
      check()
    }
  })
  check()
})()
