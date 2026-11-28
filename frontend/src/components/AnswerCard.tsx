import { useState } from 'react'
import { api } from '../api/client'
import type { AccessRequestEmployee, Answer, ViewerRole } from '../types'
import { CitationChip } from './CitationChip'
import { MarkdownBody } from './MarkdownBody'

interface Props {
  answer: Answer
  askedRole?: ViewerRole
  askedQuestion?: string
  onAccessRequested?: (req: AccessRequestEmployee) => void
}

export function AnswerCard({ answer, askedRole, askedQuestion, onAccessRequested }: Props) {
  const [reqOpen, setReqOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [sending, setSending] = useState(false)
  const [reqResult, setReqResult] = useState<AccessRequestEmployee | null>(null)
  const [reqError, setReqError] = useState<string | null>(null)

  const submitPermissionRequest = async () => {
    if (!askedRole || askedRole === 'Manager' || !askedQuestion || sending) return
    setSending(true)
    setReqError(null)
    try {
      const created = await api.createAccessRequest(
        {
          question: askedQuestion,
          ...(reason.trim() ? { reason: reason.trim() } : {}),
          ...(answer.thread_id ? { thread_id: answer.thread_id } : {}),
        },
        askedRole,
      )
      setReqResult(created)
      setReqOpen(false)
      onAccessRequested?.(created)
    } catch (e) {
      setReqError(String(e))
    } finally {
      setSending(false)
    }
  }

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
    const showRequestAction =
      Boolean(askedRole && askedRole !== 'Manager' && askedQuestion) &&
      (answer.can_request_access ?? true)

    return (
      <section className="card answer-card">
        {banners}
        <RefusalCard message={answer.answer} />
        {showRequestAction && (
          <div className="access-req-box">
            {reqResult ? (
              <div className="access-req-sent">
                ✓ Request <strong>{reqResult.request_id}</strong> sent to {reqResult.approver_label} ·{' '}
                <span className={`pill pill-${reqResult.status === 'Approved' ? 'Approved' : 'warn'}`}>
                  {reqResult.status}
                </span>
              </div>
            ) : reqOpen ? (
              <div className="access-req-form">
                <input
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Optional reason for the document owner / Manager…"
                  disabled={sending}
                />
                <button
                  type="button"
                  className="primary"
                  onClick={() => void submitPermissionRequest()}
                  disabled={sending}
                >
                  {sending ? 'Sending…' : 'Send Request'}
                </button>
                <button type="button" onClick={() => setReqOpen(false)} disabled={sending}>
                  Cancel
                </button>
              </div>
            ) : (
              <button
                type="button"
                className="access-req-btn"
                onClick={() => setReqOpen(true)}
              >
                Request permission from document owner
              </button>
            )}
            {reqError && <p className="error" style={{ margin: '0.35rem 0 0' }}>{reqError}</p>}
          </div>
        )}
        <footer className="meta-row muted">
          {askedRole ? `role: ${askedRole} · ` : ''}answered in {answer.latency_ms} ms
        </footer>
      </section>
    )
  }

  return (
    <section className="card answer-card">
      {banners}
      <div className="markdown-body">
        <MarkdownBody content={answer.answer} />
      </div>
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
    </section>
  )
}

// Calm, no hints: the refusal says only what is allowed to be said.
export function RefusalCard({ message }: { message: string }) {
  return <div className="refusal">{message}</div>
}
