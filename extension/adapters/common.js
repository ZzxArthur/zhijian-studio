// 与平台脚本共享隔离世界，所有编辑操作都局限于指定控件。
;(() => {
  async function waitFor(find, timeout = 15000) {
    const end = Date.now() + timeout
    let value = find()
    while (!value && Date.now() < end) {
      await new Promise((resolve) => setTimeout(resolve, 180))
      value = find()
    }
    return value
  }

  function find(...selectors) {
    for (const selector of selectors) {
      for (const el of document.querySelectorAll(selector)) {
        if (!el.disabled && !el.readOnly && el.getClientRects().length) return el
      }
    }
  }

  function upload(input, images, cover = false) {
    const transfer = new DataTransfer()
    for (const [index, src] of images.entries()) {
      const binary = atob(src.slice(src.indexOf(',') + 1))
      const bytes = Uint8Array.from(binary, (ch) => ch.charCodeAt(0))
      const name = cover ? 'lead.png' : String(index + 1).padStart(2, '0') + '.png'
      transfer.items.add(new File([bytes], name, { type: 'image/png' }))
    }
    input.files = transfer.files
    if (input.files.length !== images.length) throw new Error('图片控件未接收全部文件')
    input.dispatchEvent(new Event('input', { bubbles: true }))
    input.dispatchEvent(new Event('change', { bubbles: true }))
  }

  const read = (el) => (el.value ?? el.textContent).replace(/[\s\u200b\ufeff]/g, '')

  function canReplace(fields) {
    const changed = fields.some(
      ([, el, value]) => el && value && read(el) && read(el) !== value.replace(/[\s\u200b\ufeff]/g, ''),
    )
    return !changed || window.confirm('当前编辑页已有不同内容，是否用纸间稿件替换对应字段？')
  }

  function paste(el, text, html) {
    const doc = el.ownerDocument
    const selection = doc.getSelection()
    selection.selectAllChildren(el)
    const clipboardData = new DataTransfer()
    clipboardData.setData('text/plain', text)
    if (html) clipboardData.setData('text/html', html)
    const previous = el.innerHTML
    const unhandled = el.dispatchEvent(
      new ClipboardEvent('paste', { clipboardData, bubbles: true, cancelable: true }),
    )
    if (unhandled && el.innerHTML === previous) {
      // 原生可编辑区域不会执行合成粘贴的默认行为。旧版 UEditor 需操作其自己的文档。
      selection.selectAllChildren(el)
      doc.execCommand(html ? 'insertHTML' : 'insertText', false, html || text)
    }
  }

  async function write(fields, result) {
    for (const [name, el, value, html] of fields) {
      if (!value) continue
      if (!el) {
        result.failed.push('未找到' + name + '输入区')
        continue
      }
      el.focus()
      if (el.matches('input, textarea')) {
        const prototype = el.matches('textarea')
          ? HTMLTextAreaElement.prototype
          : HTMLInputElement.prototype
        Object.getOwnPropertyDescriptor(prototype, 'value').set.call(el, value)
      } else {
        paste(el, value, html)
      }
      el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: value }))
      el.dispatchEvent(new Event('change', { bubbles: true }))
      el.blur()
      // 等待受控输入框完成回显。页面未接受的字段单独列出。
      const expected = value.replace(/[\s\u200b\ufeff]/g, '')
      if (await waitFor(() => read(el) === expected, 800)) result.success.push('已填入' + name)
      else result.failed.push(name + '未完整回显，请核对')
    }
    return result
  }

  globalThis.studioFields = { waitFor, find, upload, canReplace, write }
})()
