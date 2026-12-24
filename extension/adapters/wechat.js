;(() => {
  const { waitFor, find, upload, canReplace, write } = globalThis.studioFields
  let sentId

  function field(id) {
    const root = document.getElementById(id)
    if (root?.matches('input:not([type="hidden"]), textarea, [contenteditable="true"]')) return root
    return root?.querySelector('input:not([type="hidden"]), textarea, [contenteditable="true"]')
  }

  function bodyField() {
    const editor = find(
      '#js_editor [contenteditable="true"], #js_editor[contenteditable="true"]',
      '.ProseMirror[contenteditable="true"], #ueditor_0[contenteditable="true"]',
    )
    if (editor) return editor
    const frame = find(
      'iframe[id^="ueditor_"], .edui-editor-iframeholder iframe, iframe.edui-editor-iframe',
    )
    const body = frame?.contentDocument?.body
    if (body && (body.isContentEditable || body.ownerDocument.designMode === 'on')) return body
    return [...document.querySelectorAll('[contenteditable="true"]')].find(
      (el) => el.getClientRects().length && !el.closest('#title, #author, #js_description'),
    )
  }

  const isEditor = () => location.href.includes('appmsg') && Boolean(field('title') || bodyField())

  // 仅保留 WechatArticle 使用的排版标签与内联样式，不导入事件、脚本或外部素材。
  function article(html) {
    const template = document.createElement('template')
    template.innerHTML = html
    for (const el of template.content.querySelectorAll('*')) {
      if (
        !el.matches(
          'section, p, h1, h2, h3, h4, h5, h6, blockquote, hr, br, strong, em, a, ul, ol, li, code, pre',
        )
      ) {
        el.remove()
        continue
      }
      for (const attr of [...el.attributes]) {
        if (attr.name === 'style' && !/url\s*\(/i.test(attr.value)) continue
        if (attr.name === 'href' && /^https?:\/\//i.test(attr.value)) continue
        if (attr.name === 'start' && el.matches('ol')) continue
        el.removeAttribute(attr.name)
      }
    }
    return template.innerHTML
  }

  async function fill({ id, title, author, summary, body, html, images }) {
    const result = { success: [], failed: [] }
    if (!isEditor()) return { ...result, failed: ['请先在微信公众平台点击「写新图文」'] }
    await waitFor(() => field('title') && bodyField())
    await waitFor(() => (!author || field('author')) && (!summary || field('js_description')), 2400)
    const fields = [
      ['标题', field('title'), title],
      ['作者', field('author'), author],
      ['摘要', field('js_description'), summary],
      ['排版正文', bodyField(), body, article(html)],
    ]
    if (!canReplace(fields)) return { ...result, failed: ['已取消替换原稿'] }
    await write(fields, result)
    if (id && sentId === id) {
      result.success.push('已跳过本页重复选图')
      return result
    }

    const inputs = [...document.querySelectorAll('input[type="file"]:enabled')].filter(
      (el) =>
        (!el.accept || /image|\.png/i.test(el.accept)) &&
        (el.closest('#js_cover, #js_cover_area, .js_cover, .cover-upload, .appmsg_cover') ||
          /(?:^|[\s_-])cover|封面/i.test(
            [el.id, el.name, el.className, el.getAttribute('aria-label')].join(' '),
          )),
    )
    if (inputs.length === 1 && images[0]) {
      upload(inputs[0], [images[0]], true)
      sentId = id
      result.success.push('头图已传给封面控件')
    } else {
      result.failed.push('请手动选择封面图')
    }
    return result
  }

  globalThis.studioForm = { isEditor, fill }
})()
