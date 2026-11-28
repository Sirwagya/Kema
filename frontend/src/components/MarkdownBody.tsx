import { useRef, useState, type ReactNode } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import { Link } from 'react-router-dom'
import remarkGfm from 'remark-gfm'

interface Props {
  content: string
}

export function preprocessMarkdown(raw: string): string {
  // Clean HTML <br> tags inside Markdown table cells (which CommonMark leaves literal).
  const normalizedLines = raw.replace(/\r\n/g, '\n').split('\n').map((line) =>
    line.trim().startsWith('|') ? line.replace(/<br\s*\/?>/gi, ' · ') : line,
  )
  let text = normalizedLines.join('\n')

  // Convert model-emitted lenticular citations like 【D003】 or 【N001】 outside code spans.
  text = text.replace(
    /(`[^`]*`)|【(D\d{3}|FIXTURE\d+)(?:[^】]*)】|【(N\d{3})(?:[^】]*)】/g,
    (full, codeSpan: string | undefined, docId: string | undefined, meetingId: string | undefined) => {
      if (codeSpan) return full
      if (docId) return ` ([${docId}](/documents/${docId}))`
      if (meetingId) return ` ([${meetingId}](/library?meeting=${meetingId}))`
      return full
    },
  )

  // Normalize model-emitted "(D003)(/documents/D003)" citations (parens, no
  // Markdown brackets - a common LLM slip) into proper compact links.
  text = text.replace(
    /\((D\d{3}|FIXTURE\d+|N\d{3})\)\s*\((\/(?:documents\/[A-Za-z0-9_-]+|library\?meeting=[A-Za-z0-9]+))\)/g,
    '[$1]($2)',
  )

  // Bare parenthesized record refs like (D003) or (N001) become compact links.
  text = text.replace(
    /(`[^`]*`|\[[^\]]*\]\([^)]*\))|\((D\d{3}|N\d{3}|FIXTURE\d+)\)(?!\()/g,
    (full, wrapped: string | undefined, bareId: string | undefined) => {
      if (wrapped) return full
      if (!bareId) return full
      const href = bareId.startsWith('N') ? `/library?meeting=${bareId}` : `/documents/${bareId}`
      return `([${bareId}](${href}))`
    },
  )

  // Auto-link bare /documents/<id> paths not already wrapped in code or Markdown links.
  text = text.replace(
    /(`[^`]*`|\[[^\]]*\]\([^)]*\))|(\/documents\/[A-Za-z0-9_-]+)/g,
    (full, wrapped: string | undefined, bareDoc: string | undefined) =>
      wrapped ? full : `[${bareDoc}](${bareDoc})`,
  )

  return text
}

const components: Components = {
  a: ({ href, children }) => {
    if (href && href.startsWith('/')) {
      return (
        <Link className="md-link" to={href}>
          {children}
        </Link>
      )
    }
    return (
      <a className="md-link" href={href} target="_blank" rel="noreferrer">
        {children}
      </a>
    )
  },
  h1: ({ children }) => <h3 className="md-heading">{children}</h3>,
  h2: ({ children }) => <h3 className="md-heading">{children}</h3>,
  h3: ({ children }) => <h4 className="md-subheading">{children}</h4>,
  h4: ({ children }) => <h4 className="md-subheading">{children}</h4>,
  p: ({ children }) => <p className="md-p">{children}</p>,
  ul: ({ children }) => <ul className="md-list">{children}</ul>,
  ol: ({ children }) => <ol className="md-list">{children}</ol>,
  blockquote: ({ children }) => <blockquote className="md-quote">{children}</blockquote>,
  hr: () => <hr className="md-hr" />,
  pre: ({ children }) => <CodeBlock>{children}</CodeBlock>,
  code: ({ children }) => <code className="md-code">{children}</code>,
  // Greshake et al. (arXiv:2302.12173): a remote image in model output is a
  // silent data-exfiltration channel (the browser fetches it automatically).
  // Answers never need images, so render them as inert text.
  img: ({ alt, src }) => <span className="md-img-blocked">[image omitted: {alt || src}]</span>,
  table: ({ children }) => (
    <div className="md-table-wrap">
      <table className="md-table">{children}</table>
    </div>
  ),
}

function CodeBlock({ children }: { children?: ReactNode }) {
  const ref = useRef<HTMLPreElement>(null)
  const [copied, setCopied] = useState(false)
  const copy = () => {
    const text = ref.current?.innerText ?? ''
    void navigator.clipboard?.writeText(text).then(() => {
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    })
  }
  return (
    <div className="md-pre-wrap">
      <button type="button" className="md-copy" onClick={copy} aria-label="Copy code">
        {copied ? 'Copied' : 'Copy'}
      </button>
      <pre className="md-pre" ref={ref}>{children}</pre>
    </div>
  )
}

export function MarkdownBody({ content }: Props) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
      {preprocessMarkdown(content)}
    </ReactMarkdown>
  )
}
