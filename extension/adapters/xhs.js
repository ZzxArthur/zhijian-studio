;(() => {
  const { waitFor, find, upload, canReplace, write } = globalThis.studioFields
  const isEditor = () => /^\/publish(?:\/|$)/.test(location.pathname)
  const selected = '.active, .selected, [aria-selected="true"]'
  let sentId

  function imageTab() {
    const tabs = document.querySelectorAll('[role="tab"], .creator-tab, .tab, button, span')
    for (const el of tabs) {
      if (!el.getClientRects().length || el.textContent.trim() !== '上传图文') continue
      const button = el.closest('button')
      if (button?.type === 'submit' && (button.form || button.hasAttribute('type'))) continue
      const tab = button || el.closest('[role="tab"], .creator-tab, .tab') || el
      if (tab.textContent.trim() === '上传图文') return tab
    }
  }

  function fileInput() {
    const files = [...document.querySelectorAll('input[type="file"]:enabled')]
    const images = files.filter((el) => /image|\.png|\.jpe?g|\.webp/i.test(el.accept))
    const generic = files.filter((el) => !el.accept || el.accept === '*/*')
    return (
      images.find((el) => el.multiple) ||
      images[0] ||
      generic.find((el) => el.multiple) ||
      (generic.length === 1 ? generic[0] : null)
    )
  }

  const titleField = () =>
    find(
      'input[placeholder*="标题"], textarea[placeholder*="标题"]',
      'input[maxlength="20"], textarea[maxlength="20"]',
    )
  const bodyField = () =>
    find(
      '.tiptap[contenteditable="true"], .ql-editor[contenteditable="true"], .ProseMirror[contenteditable="true"]',
      '[contenteditable="true"]:not([data-placeholder*="标题"])',
      '.ql-editor, .tiptap',
      'textarea[placeholder*="正文"], textarea[placeholder*="描述"]',
      'textarea:not([placeholder*="标题"]):not([maxlength="20"])',
    )

  async function fill({ id, images, title, body, hashtags = [] }) {
    const result = { success: [], failed: [] }
    if (!isEditor()) return { ...result, failed: ['请先进入小红书图文创作页'] }
    const text = [body, hashtags.join(' ')].filter(Boolean).join('\n\n')
    const fields = () => [
      ['标题', titleField(), [...title].slice(0, 20).join('')],
      [hashtags.length ? '正文和话题' : '正文', bodyField(), text],
    ]

    await waitFor(() => imageTab() || fileInput() || titleField(), 4000)
    const tab = imageTab()
    if (tab && (!id || sentId !== id) && !tab.matches(selected)) {
      tab.click()
    }

    const cancelled = '已取消替换原稿'
    const existing = fields()
    if (!canReplace(existing)) return { ...result, failed: [cancelled] }
    if (id && id === sentId) {
      result.success.push('已跳过本页重复选图')
    } else {
      const input = await waitFor(fileInput, 5000)
      if (input && images.length) {
        upload(input, images)
        sentId = id
        result.success.push('已向上传控件传入 ' + images.length + ' 张图')
      } else {
        result.failed.push('未找到图片或上传控件，请手动拖入卡片')
      }
    }

    await waitFor(() => titleField() && bodyField())
    const current = fields()
    if (!canReplace(current.filter(([, el], i) => el !== existing[i][1]))) {
      result.failed.push(cancelled)
      return result
    }
    return write(current, result)
  }

  globalThis.studioForm = { isEditor, fill }
})()
