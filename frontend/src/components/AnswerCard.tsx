import { useState } from 'react'
import type { Answer, ViewerRole } from '../types'
import { CitationChip } from './CitationChip'
import { MarkdownBody } from './MarkdownBody'
import { DiaSweep } from './DiaTextReveal'

interface Props {
  answer: Answer
  askedRole?: ViewerRole
  onRegenerate?: () => void
}

function copyText(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) return navigator.clipboard.writeText(text)
  const ta = document.createElement('textarea')
  ta.value = text
  document.body.appendChild(ta)
  ta.select()
  document.execCommand('copy')
  ta.remove()
  return Promise.resolve()
}

export function AnswerActions({ answer, onRegenerate }: { answer: Answer; onRegenerate?: () => void }) {
  const [copied, setCopied] = useState(false)
  const copy = () => {
    const ids = answer.citations.map((c) => c.id).join(', ')
    const text = !answer.refused && ids ? `${answer.answer}\n\nSources: ${ids}` : answer.answer
    void copyText(text).then(() => {
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    })
  }
  return (
    <div className="answer-actions" role="group" aria-label="Answer actions">
      <button type="button" className="action-btn" onClick={copy} aria-label="Copy answer">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          {copied ? <path d="M5 12.5l4.5 4.5L19 7.5" /> : (<><rect x="9" y="9" width="11" height="11" rx="2.5" /><path d="M5 15V6.5A2.5 2.5 0 0 1 7.5 4H15" /></>)}
        </svg>
        <span>{copied ? 'Copied' : 'Copy'}</span>
      </button>
      {onRegenerate && (
        <button type="button" className="action-btn" onClick={onRegenerate} aria-label="Regenerate answer">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M20 12a8 8 0 1 1-2.6-5.9" /><path d="M20 4v5h-5" />
          </svg>
          <span>Regenerate</span>
        </button>
      )}
    </div>
  )
}

export function AnswerCard({ answer, askedRole, onRegenerate }: Props) {
  const banners = (
    <>
      {answer.guardrail_flag && (
        <div className="banner-warn">
          Input guardrail flagged: this question looked like a prompt-injection attempt; answered from approved records only.
        </div>
      )}
      {answer.context_injection_flag && (
        <div className="banner-warn">
          Context guardrail flagged: retrieved record contained instruction-like text; treated strictly as data.
        </div>
      )}
    </>
  )

  if (answer.refused) {
    return (
      <section className="card answer-card">
        {banners}
        <RefusalCard message={answer.answer} />
        <footer className="meta-row muted">
          {askedRole ? `role: ${askedRole} · ` : ''}answered in {answer.latency_ms} ms
        </footer>
        <AnswerActions answer={answer} onRegenerate={onRegenerate} />
      </section>
    )
  }

  return (
    <section className="card answer-card">
      {banners}
      <DiaSweep className="markdown-body">
        <MarkdownBody content={answer.answer} />
      </DiaSweep>
      {answer.superseded_note && <p className="superseded-note">{answer.superseded_note}</p>}
      {answer.citations.length > 0 && (
        <div className="sources-section">
          {answer.citations.length > 4 ? (
            <details className="sources-details">
              <summary className="sources-label">
                Verified Sources ({answer.citations.length})
              </summary>
              <div className="chips">
                {answer.citations.map((c) => (
                  <CitationChip key={c.id} citation={c} />
                ))}
              </div>
            </details>
          ) : (
            <>
              <div className="sources-label">Verified Sources</div>
              <div className="chips">
                {answer.citations.map((c) => (
                  <CitationChip key={c.id} citation={c} />
                ))}
              </div>
            </>
          )}
        </div>
      )}
      <footer className="meta-row muted">
        {askedRole ? `role: ${askedRole} · ` : ''}answered in {answer.latency_ms} ms
      </footer>
      <AnswerActions answer={answer} onRegenerate={onRegenerate} />
    </section>
  )
}

// Calm, no hints: the refusal says only what is allowed to be said.
export function RefusalCard({ message }: { message: string }) {
  return <div className="refusal">{message}</div>
}
