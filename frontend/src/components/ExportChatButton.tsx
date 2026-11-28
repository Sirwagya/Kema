import { useChat } from '../context/ChatContext'

// Downloads the open conversation as a Markdown file (answers keep their cited ids).
export function ExportChatButton() {
  const { messages, threads, activeThreadId } = useChat()
  if (messages.length === 0) return null

  const title = threads.find((t) => t.thread_id === activeThreadId)?.title ?? 'Kema chat'
  const exportMd = () => {
    const lines = [`# ${title}`, '']
    for (const m of messages) {
      if (m.sender === 'user') {
        lines.push(`**You:** ${m.content}`, '')
      } else {
        lines.push(`**Kema:** ${m.content}`, '')
        const ids = m.citations.map((c) => c.id)
        if (ids.length) lines.push(`_Sources: ${ids.join(', ')}_`, '')
      }
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${title.replace(/[^\w-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 50) || 'kema-chat'}.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <button type="button" className="new-chat-icon export-chat" aria-label="Export chat as Markdown" title="Export chat (.md)" onClick={exportMd}>
      <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <path d="M8 2.5v7.5M5 7.5L8 10.5l3-3M3 12.5h10" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </button>
  )
}
