// Read the loaded page only on a user click. Never open related pages or expand comments.
;(() => {
  const site = location.hostname.replace(/^www\./, '')
  const inView = (el) => {
    if (!el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) return false
    const box = el.getBoundingClientRect()
    return box.bottom > 0 && box.top < innerHeight && box.left < innerWidth &&
      box.right > 0 && box.width > 0 && box.height > 0
  }
  const text = (root, selector) => {
    for (const el of root.querySelectorAll(selector)) {
      if (el.tagName === 'META') return el.content.trim()
      if (!el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue
      const value = (el.innerText || el.getAttribute('aria-label') || '').trim()
      if (value) return value
    }
    return ''
  }
  const comments = (root, selector) =>
    [...root.querySelectorAll(selector)]
      .map((el) => el.innerText.trim())
      .filter(Boolean)
      .slice(0, 8)
  function published(raw) {
    const match = raw.match(
      /(\d{4})[-年/.](\d{1,2})[-月/.](\d{1,2})日?(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?/,
    )
    if (!match) return null
    if (/(Z|[+-]\d\d:\d\d)$/.test(raw) && Number.isFinite(Date.parse(raw)))
      return new Date(raw).toISOString()
    const [, year, ...rest] = match
    const [month, day, hour, minute, second] = rest.map((v) => (v || '0').padStart(2, '0'))
    return year + '-' + month + '-' + day + 'T' + hour + ':' + minute + ':' + second + '+08:00'
  }
  function score(s) {
    const match = s.replace(/[,，]/g, '').match(/(\d+(?:\.\d+)?)\s*([亿万千kwm]?)/i)
    if (!match) return 0
    const factor = { 亿: 1e8, 万: 1e4, 千: 1e3, k: 1e3, w: 1e4, m: 1e6 }
    return Math.round(Number(match[1]) * (factor[match[2].toLowerCase()] || 1))
  }
  const votes = (el) =>
    text(el, '[itemprop="upvoteCount"]') || text(el, '.VoteButton--up,.VoteButton--upvote')
  const commentCount = (root) => score(text(root,
    '.ContentItem-action button[aria-label*="评论"],.ContentItem-action[aria-label*="评论"],[itemprop="commentCount"],.comment-count',
  ))
  const answerId = (el) =>
    el.dataset.answerId ||
    el.dataset.zop?.match(/"itemId"\s*:\s*"?(\d+)/)?.[1] ||
    text(el, 'meta[itemprop="url"]').match(/\/answer\/(\d+)/)?.[1] ||
    el.querySelector('a[href*="/answer/"]')?.pathname.match(/\/answer\/(\d+)/)?.[1]
  function extract(learning = false) {
    const { hostname, pathname, origin } = location
    const url = new URL(origin + pathname)
    if (hostname === 'mp.weixin.qq.com') {
      if (pathname === '/s') {
        const query = new URLSearchParams(location.search)
        for (const key of ['__biz', 'mid', 'idx', 'sn']) {
          if (query.has(key)) url.searchParams.set(key, query.get(key))
        }
      }
      const title = text(document, '#activity-name') || text(document, 'meta[property="og:title"]')
      const content = text(document, '#js_content')
      if (!content || !title) throw new Error('文章尚未加载，请等正文显示后重试。')
      if (learning) return [{
        platform: 'wechat', title, body: content, source_url: url.href,
        likes: score(text(document, '#likeNum,#like_num,#js_like_num,#js_like_num_new,#js_wow_num,#js_old_like_num,.like_num')),
        comments_count: score(text(document, '#js_comment_count,#commentNum,.comment_num')),
      }]
      return [
        {
          platform: 'wechat',
          source_name: text(document, '#js_name') || '微信公众号',
          title,
          content,
          url: url.href,
          published_at: published(text(document, '#publish_time')),
        },
      ]
    }
    if (site === 'zhihu.com') {
      const answers = [...document.querySelectorAll('.AnswerItem')]
      if (!answers.length)
        answers.push(
          ...document.querySelectorAll(
            '.RichContent--unescapable[data-answer-id],.QuestionAnswer-content',
          ),
        )
      const id = pathname.match(/\/answer\/(\d+)/)?.[1]
      const best = id
        ? answers.find((a) => answerId(a) === id) || answers.find((a) => !answerId(a))
        : answers.sort((a, b) => score(votes(b)) - score(votes(a)))[0]
      const title = text(document, '.QuestionHeader-title,h1')
      const content = best && text(best, '.RichContent-inner,.RichText.ztext,.RichText')
      if (!content || !title) throw new Error('请打开问题下的回答，展开全文后再收录。')
      const selectedId = answerId(best)
      if (!id && selectedId)
        url.pathname = pathname.match(/^\/question\/\d+/)[0] + '/answer/' + selectedId
      const count = votes(best).replace(/^赞同\s*/, '')
      if (learning) return [{
        platform: 'zhihu', title, body: content, source_url: url.href,
        likes: score(count), comments_count: commentCount(best),
      }]
      return [
        {
          platform: 'zhihu',
          source_name: '知乎回答',
          title,
          content,
          url: url.href,
          heat: count ? '赞同 ' + count : '',
          top_comments: comments(
            best.closest('.List-item') || best,
            '.CommentItem-content,.CommentItemV2-content,[data-testid="comment-content"]',
          ),
          published_at: published(text(best, '[itemprop="datePublished"],.ContentItem-time')),
        },
      ]
    }
    const note = pathname.match(/^\/(?:explore|discovery\/item|search_result)\/([a-zA-Z0-9_-]+)/)
    const base = { platform: 'xiaohongshu', source_name: '小红书' }
    if (note || text(document, '#detail-title,#detail-desc')) {
      const content = text(document, '#detail-desc,.note-content .desc')
      const title = text(document, '#detail-title,.note-content .title') || content.slice(0, 60)
      const id = note?.[1] || document.querySelector('#noteContainer')?.dataset.noteId
      if (!title || !id) throw new Error('请在笔记详情页加载完毕后重试。')
      const root = [...document.querySelectorAll('.note-detail-mask,#noteContainer')].find(inView) || document
      const likes = text(root, '.engage-bar .like-wrapper .count') || text(root, '.like-wrapper .count,.like-count')
      if (learning) return [{
        platform: 'xiaohongshu', title, body: content, source_url: origin + '/explore/' + id,
        likes: score(likes),
        comments_count: score(text(root, '.engage-bar .chat-wrapper .count,.engage-bar .comment-wrapper .count,.comments-container .total')),
      }]
      const saves = text(root, '.collect-wrapper .count,.collect-container .count')
      return [
        {
          ...base,
          title,
          content,
          url: origin + '/explore/' + id,
          heat: [likes && '赞 ' + likes, saves && '收藏 ' + saves].filter(Boolean).join(' · '),
          top_comments: comments(
            root,
            '.comment-item .content,.comment-inner-container .comment-content',
          ),
          published_at: published(text(root, '.note-content .date,.bottom-container .date')),
        },
      ]
    }
    const items = []
    for (const card of document.querySelectorAll('.note-item,[data-testid="note-item"]')) {
      if (!inView(card)) continue
      const link = card.querySelector(
        'a[href*="/explore/"],a[href*="/search_result/"],a[href*="/discovery/item/"]',
      )
      const id = link?.pathname.match(/\/(?:explore|search_result|discovery\/item)\/([\w-]+)/)?.[1]
      const title = text(card, '.title,.note-title') || card.querySelector('img')?.alt
      const count = text(card, '.like-wrapper .count,.like-count')
      if (!id || !title) continue
      const url = origin + '/explore/' + id
      items.push(learning
        ? { platform: 'xiaohongshu', title, body: '', source_url: url, likes: score(count), comments_count: 0 }
        : { ...base, title, url, heat: count && '赞 ' + count })
    }
    if (!items.length) throw new Error('没有找到可见笔记，滚动到笔记列表后重试。')
    return learning ? items : items.sort((a, b) => score(b.heat) - score(a.heat))
  }

  function douyinSamples() {
    const path = location.pathname.match(/^\/(video|note)\/(\d+)/)
    const modal = new URLSearchParams(location.search).get('modal_id')
    const id = path?.[2] || modal?.match(/^\d+$/)?.[0]
    const items = []
    const seen = new Set()
    const desc = '[data-e2e="video-desc"],[data-e2e="feed-video-desc"],.video-desc'
    const digg = '[data-e2e="video-player-digg"],[data-e2e="video-like"],[data-e2e="like-count"],.like-count,[aria-label*="点赞"]'
    const read = (root, type, videoId) => {
      if (!videoId || seen.has(videoId)) return
      const headline = text(root, 'h1,.video-title,[data-e2e="video-title"],[data-e2e="search-card-title"]')
      const body = text(root, desc) || headline || text(root, '.title')
      const title = headline || body.split('\n')[0] || root.querySelector('img[alt]')?.alt
      if (!title) return
      seen.add(videoId)
      let likes = text(root, digg)
      if (!likes && !id) {
        // 抖音部分列表用动态类名，赞数紧接在心形图标之后。
        likes = [...root.querySelectorAll('svg + span')].find((el) =>
          inView(el) && /^[\d,.]+[万亿kw]?\+?$/i.test(el.innerText.trim()),
        )?.innerText || ''
      }
      items.push({
        platform: 'douyin', title: title.slice(0, 120), body,
        source_url: 'https://www.douyin.com/' + type + '/' + videoId,
        likes: score(likes),
        comments_count: score(text(root, '[data-e2e="video-player-comment"],.comment-count')),
      })
    }
    if (id) {
      const active = [...document.querySelectorAll(
        '[data-e2e="feed-active-video"],[data-e2e="video-detail"],[role="dialog"]',
      )].find((node) => inView(node) && text(node, desc))
      read(active || document, path?.[1] || 'video', id)
    } else {
      for (const link of document.querySelectorAll('a[href*="/video/"],a[href*="/note/"]')) {
        const match = link.pathname.match(/^\/(video|note)\/(\d+)/)
        if (!match) continue
        const card = link.closest('li,article,[data-e2e="user-post-item"],[data-e2e="search-result-item"],.video-card') || link
        if (inView(card)) read(card, match[1], match[2])
      }
      for (const card of document.querySelectorAll('[data-aweme-id],[data-video-id]')) {
        if (inView(card)) read(card, 'video', card.dataset.awemeId || card.dataset.videoId)
      }
    }
    return items
  }

  function zhihuSamples() {
    const items = []
    const question = location.pathname.match(/^\/question\/(\d+)/)?.[1]
    if (site === 'zhuanlan.zhihu.com') {
      const title = text(document, '.Post-Title,h1')
      const body = text(document, '.Post-RichText,.RichText.ztext,.Post-content')
      if (title && body) items.push({
        platform: 'zhihu', title, body, source_url: location.origin + location.pathname,
        likes: score(votes(document)), comments_count: commentCount(document),
      })
      return items
    }
    for (const card of document.querySelectorAll('.AnswerItem,.ArticleItem,.ContentItem')) {
      if (!inView(card)) continue
      const link = card.querySelector('.ContentItem-title a[href],a[href*="/answer/"],a[href*="/p/"]')
      const title = text(card, '.ContentItem-title,h2') || (question && text(document, '.QuestionHeader-title,h1'))
      const path = link?.pathname || text(card, 'meta[itemprop="url"]')
      const qid = question || path.match(/\/question\/(\d+)/)?.[1]
      const aid = answerId(card)
      const article = path.match(/\/p\/(\d+)/)?.[1]
      if (!title || (!qid && !article)) continue
      items.push({
        platform: 'zhihu', title, body: text(card, '.RichContent-inner,.RichText.ztext,.RichText'),
        source_url: article ? 'https://zhuanlan.zhihu.com/p/' + article :
          'https://www.zhihu.com/question/' + qid + (aid ? '/answer/' + aid : ''),
        likes: score(votes(card)), comments_count: commentCount(card),
      })
    }
    return items
  }

  function samples() {
    let rows
    if (site === 'douyin.com') rows = douyinSamples()
    else if (site === 'zhuanlan.zhihu.com' || (site === 'zhihu.com' && !/\/answer\/\d+/.test(location.pathname))) {
      rows = zhihuSamples()
    } else rows = extract(true)
    if (!rows.length) throw new Error('没有找到可见样本。请滚动到作品卡片，或打开详情并展开正文后重试。')
    for (const row of rows) {
      const tags = (row.title + '\n' + row.body).match(/#[\p{L}\p{N}_]+/gu) || []
      row.tags = [...new Set(tags.map((tag) => tag.slice(1)))]
    }
    return rows.sort((a, b) => b.likes - a.likes)
  }

  const host = document.createElement('aside')
  const shadow = host.attachShadow({ mode: 'open' })
  shadow.innerHTML =
    '<style>:host{all:initial;position:fixed;bottom:52px;right:18px;z-index:2147483646;font:14px/1.55 system-ui,sans-serif;color:white}div{display:flex;background:#235c4b;box-shadow:0 4px 16px #0002;border-radius:24px;float:right;padding:3px}button{color:inherit;font:inherit;background:none;border:0;cursor:pointer;padding:6px 11px;border-radius:24px}button:hover{background:#ffffff24}button:disabled{opacity:.6}output{display:block;max-width:280px;background:#206648;border-radius:12px;padding:10px 16px;margin-bottom:10px}output:empty{display:none}</style>' +
    '<output role="status"></output><div><button>收进热点雷达</button><button title="按赞数收录屏幕内的作品，详情页收录已加载的正文">批量收进爆款学习库</button><button aria-label="收起收录工具">−</button></div>'
  const [clip, learn, fold] = shadow.querySelectorAll('button')
  const status = shadow.querySelector('output')
  fold.onclick = () => {
    learn.hidden = !learn.hidden
    clip.hidden = learn.hidden || !radar
    fold.textContent = learn.hidden ? '纸' : '−'
    fold.setAttribute('aria-label', learn.hidden ? '展开收录工具' : '收起收录工具')
  }
  let timer
  clip.onclick = learn.onclick = async (event) => {
    clearTimeout(timer)
    const learning = event.currentTarget === learn
    clip.disabled = learn.disabled = true
    status.style.background = '#206648'
    status.textContent = '正在收录…'
    try {
      const result = await chrome.runtime.sendMessage({
        type: learning ? 'STUDIO_SKILLS_IMPORT' : 'STUDIO_RADAR_INGEST',
        items: learning ? samples() : extract(),
      })
      if (result.error) throw new Error(result.error)
      status.textContent =
        (learning ? '爆款学习库 · 新增 ' : '已收进纸间热点雷达 · 新增 ') +
        result.added +
        (result.updated ? '，更新 ' + result.updated : '') +
        (result.duplicates ? '，已有 ' + result.duplicates : '')
    } catch (e) {
      status.style.background = '#a03726'
      status.textContent = /fetch|extension|context|receiving end/i.test(e.message)
        ? '连接失败，请启动本机纸间编辑室（8000）并刷新此页。'
        : e.message
    } finally {
      clip.disabled = learn.disabled = false
      timer = setTimeout(() => {
        status.textContent = ''
      }, 4500)
    }
  }
  // Single-page navigation can switch between lists and a note without reloading.
  let previousPath, radar
  function syncRoute() {
    const { pathname } = location
    if (previousPath === pathname) return
    previousPath = pathname
    const xhs = site === 'xiaohongshu.com'
    radar = xhs
      ? /^\/(explore|discovery\/item|search_result)(\/|$)/.test(pathname)
      : site === 'zhihu.com'
        ? /^\/question\/\d+/.test(pathname)
        : site === 'mp.weixin.qq.com' && /^\/s(\/|$)/.test(pathname)
    clip.hidden = !radar || learn.hidden
    const batch = xhs && /^\/(explore|search_result)\/?$/.test(pathname)
    clip.textContent = batch ? '收进热点雷达 · 批量' : '收进热点雷达'
    clip.title = batch
      ? '按点赞数收录屏幕内可见笔记，详情页可补充正文和评论'
      : '只收录已加载的正文与热评'
    document.body.append(host)
  }
  syncRoute()
  if (location.hostname !== 'mp.weixin.qq.com') setInterval(syncRoute, 750)
})()
