import { memo, type CSSProperties } from 'react'
import Markdown, { type Components } from 'react-markdown'
import { toast } from './shared'

export const themes = { magazine: '纸间杂志风', minimal: '极简黑灰', green: '墨绿专栏' }
export type Theme = keyof typeof themes

const sans = '-apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif'
const serif = '"Noto Serif CJK SC", "Songti SC", SimSun, serif'
const palette = {
  magazine: { ink: '#37322d', accent: '#a64129', paper: '#fbf3ec', line: '#e7ccbd' },
  minimal: { ink: '#323232', accent: '#171717', paper: '#f6f6f6', line: '#dadada' },
  green: { ink: '#253932', accent: '#22664f', paper: '#edf5ef', line: '#bdd9c9' },
}

// 用同一组内联样式排版预览和剪贴板，避免复制到微信后丢失页面的 CSS 规则。
export const WechatArticle = memo(function WechatArticle({
  body,
  theme,
}: {
  body: string
  theme: Theme
}) {
  const { ink, accent, paper, line } = palette[theme]
  const heading: CSSProperties = {
    margin: '1.5em 0 0.75em',
    lineHeight: 1.5,
    fontSize: '1.22em',
    fontFamily: theme === 'magazine' ? serif : sans,
    fontWeight: 700,
    color: accent,
    ...(theme === 'magazine'
      ? { paddingBottom: '0.42em', borderBottom: '1px solid ' + line }
      : theme === 'green'
        ? { padding: '0.32em 0.6em', borderLeft: '4px solid ' + accent, backgroundColor: paper }
        : {}),
  }
  const sub: CSSProperties = {
    color: accent,
    fontSize: '1.08em',
    fontWeight: 650,
    margin: '1.4em 0 0.65em',
    lineHeight: 1.6,
  }
  const list: CSSProperties = {
    paddingLeft: '1.55em',
    margin: '0 0 1.1em',
    listStylePosition: 'outside',
  }
  const components: Components = {
    h1: ({ children }) => <h1 style={{ ...heading, fontSize: '1.36em' }}>{children}</h1>,
    h2: ({ children }) => <h2 style={heading}>{children}</h2>,
    h3: ({ children }) => <h3 style={sub}>{children}</h3>,
    h4: ({ children }) => <h4 style={sub}>{children}</h4>,
    h5: ({ children }) => <h5 style={sub}>{children}</h5>,
    h6: ({ children }) => <h6 style={sub}>{children}</h6>,
    p: ({ children }) => <p style={{ margin: '0 0 1.12em', lineHeight: 'inherit' }}>{children}</p>,
    blockquote: ({ children }) => (
      <blockquote
        style={{
          color: theme === 'minimal' ? '#535353' : accent,
          margin: '1.3em 0',
          padding: '1em 1.1em 1px',
          fontSize: '0.95em',
          lineHeight: 1.85,
          backgroundColor: paper,
          borderLeft: '3px solid ' + line,
        }}
      >
        {children}
      </blockquote>
    ),
    hr: () => <hr style={{ border: 0, borderTop: '1px solid ' + line, margin: '1.7em 0' }} />,
    strong: ({ children }) => <strong style={{ color: accent, fontWeight: 700 }}>{children}</strong>,
    em: ({ children }) => <em style={{ fontStyle: 'italic' }}>{children}</em>,
    a: ({ href, children }) =>
      href ? (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          style={{ color: '#576b95', textDecoration: 'underline' }}
        >
          {children}
        </a>
      ) : (
        <>{children}</>
      ),
    ul: ({ children }) => <ul style={{ ...list, listStyleType: 'disc' }}>{children}</ul>,
    ol: ({ start, children }) => (
      <ol start={start} style={{ ...list, listStyleType: 'decimal' }}>
        {children}
      </ol>
    ),
    li: ({ children }) => <li style={{ marginBottom: '0.42em' }}>{children}</li>,
    code: ({ children }) => (
      <code style={{ fontFamily: 'monospace', fontSize: '0.9em', backgroundColor: paper }}>
        {children}
      </code>
    ),
    pre: ({ children }) => (
      <pre
        style={{
          margin: '1em 0',
          padding: '1em',
          whiteSpace: 'pre-wrap',
          backgroundColor: paper,
          overflowWrap: 'anywhere',
          lineHeight: 1.65,
        }}
      >
        {children}
      </pre>
    ),
  }
  return (
    <section
      data-wx-body={theme}
      style={{
        fontFamily: sans,
        fontSize: '16px',
        lineHeight: theme === 'minimal' ? 1.85 : 1.95,
        letterSpacing: '0.04em',
        textAlign: 'left',
        overflowWrap: 'anywhere',
        color: ink,
      }}
    >
      <Markdown skipHtml disallowedElements={['img']} components={components}>
        {body}
      </Markdown>
    </section>
  )
})

export function wechatContent(preview: HTMLDivElement) {
  const article = preview.querySelector<HTMLElement>('[data-wx-body]')
  if (!article?.textContent?.trim()) {
    toast('请先填写正文。', 'error')
    return
  }
  const copy = article.cloneNode(true) as HTMLElement
  copy.removeAttribute('data-wx-body')
  return { html: copy.outerHTML, body: article.innerText }
}

export async function copyWechat(preview: HTMLDivElement, platform = '公众号') {
  const content = wechatContent(preview)
  if (!content) return
  try {
    await navigator.clipboard.write([
      new ClipboardItem({
        'text/html': new Blob([content.html], { type: 'text/html' }),
        'text/plain': new Blob([content.body], { type: 'text/plain' }),
      }),
    ])
    toast('已复制' + platform + '富文本，可直接粘贴到编辑器')
  } catch {
    toast('浏览器未能写入富文本，请允许访问剪贴板或复制纯文本。', 'error')
  }
}
