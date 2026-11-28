import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useChat } from '../context/ChatContext'
import { useRole } from '../context/RoleContext'
import { AnswerCard } from '../components/AnswerCard'
import { PracticeQueryChips } from '../components/PracticeQueryChips'
import type { AccessRequestEmployee, Answer, ChatMessage, PracticeQuery, ViewerRole } from '../types'

function messageToAnswer(m: ChatMessage, viewerRole: ViewerRole): Answer {
  return {
    refused: m.refused,
    answer: m.content,
    citations: m.citations,
    superseded_note: m.superseded_note ?? null,
    guardrail_flag: m.guardrail_flag,
    context_injection_flag: m.context_injection_flag,
    latency_ms: m.latency_ms ?? 0,
    thread_id: m.thread_id,
    can_request_access: m.refused && viewerRole !== 'Manager',
  }
}

export function AskScreen() {
  const { viewerRole, asOf, setAsOf } = useRole()
  const { activeThreadId, messages, loadingThread, appendExchange } = useChat()

  const [question, setQuestion] = useState('')
  const [queries, setQueries] = useState<PracticeQuery[]>([])
  const [myRequests, setMyRequests] = useState<AccessRequestEmployee[]>([])
  const [loading, setLoading] = useState(false)
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null)
  const [slowSearch, setSlowSearch] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showDatePicker, setShowDatePicker] = useState(false)

  const streamEndRef = useRef<HTMLDivElement | null>(null)

  const loadMyRequests = useCallback(() => {
    if (viewerRole === 'Manager') {
      setMyRequests([])
      return
    }
    api.myAccessRequests(viewerRole).then(setMyRequests).catch(() => setMyRequests([]))
  }, [viewerRole])

  useEffect(() => {
    api.practiceQueries(viewerRole).then(setQueries).catch(() => setQueries([]))
    loadMyRequests()
  }, [viewerRole, loadMyRequests])

  useEffect(() => {
    streamEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, pendingQuestion])

  const sendMessage = async (
    q: string,
    role: ViewerRole = viewerRole,
    asOfRaw: string = asOf,
  ) => {
    const trimmed = q.trim()
    if (!trimmed || loading) return

    setQuestion('')
    setPendingQuestion(trimmed)
    setLoading(true)
    setSlowSearch(false)
    setError(null)
    const slowTimer = window.setTimeout(() => setSlowSearch(true), 10000)

    try {
      const isoAsOf = asOfRaw ? new Date(asOfRaw).toISOString() : undefined
      const res = await api.query({
        question: trimmed,
        viewer_role: role,
        thread_id: activeThreadId ?? 'new',
        ...(isoAsOf ? { as_of: isoAsOf } : {}),
      })
      appendExchange(trimmed, isoAsOf, res)
      if (res.access_request_id) {
        loadMyRequests()
      }
    } catch (e) {
      setQuestion(trimmed)
      setError(String(e))
    } finally {
      window.clearTimeout(slowTimer)
      setPendingQuestion(null)
      setLoading(false)
      setSlowSearch(false)
    }
  }

  const pick = (q: PracticeQuery) => {
    void sendMessage(q.question, viewerRole, asOf || q.as_of)
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      void sendMessage(question)
    }
  }

  const isEmpty = messages.length === 0 && !pendingQuestion && !loadingThread
  const approvedGrants = myRequests.filter((r) => r.status === 'Approved' && r.granted_doc_id)
  const pendingRequests = myRequests.filter((r) => r.status === 'Pending')

  return (
    <div className="chat-layout">
      <div className="chat-stream">
        {loadingThread ? (
          <p className="muted" style={{ paddingTop: '2rem', textAlign: 'center' }}>
            Loading conversation…
          </p>
        ) : isEmpty ? (
          <div className="chat-empty">
            <span className="pill pill-Approved">{viewerRole}</span>
            <h1>Ask Kema</h1>
            <p className="muted">
              Ask about approved project decisions, policies, tasks, or follow up continuously within a thread.
            </p>
            {queries.length > 0 && (
              <div className="chat-suggestions">
                <div className="sidebar-section-label">Suggested questions</div>
                <PracticeQueryChips queries={queries} onPick={pick} disabled={loading} />
              </div>
            )}
          </div>
        ) : (
          <div className="chat-messages">
            {messages.map((m, idx) => {
              if (m.sender === 'user') {
                return (
                  <div key={m.msg_id} className="user-turn">
                    <div className="user-bubble">
                      <div>{m.content}</div>
                      {m.as_of && (
                        <div className="user-asof">as of {m.as_of.slice(0, 10)}</div>
                      )}
                    </div>
                  </div>
                )
              }
              const prevUser =
                idx > 0 && messages[idx - 1].sender === 'user' ? messages[idx - 1].content : undefined
              return (
                <div key={m.msg_id} className="assistant-turn">
                  <AnswerCard
                    answer={messageToAnswer(m, viewerRole)}
                    askedRole={viewerRole}
                    askedQuestion={prevUser}
                    onAccessRequested={loadMyRequests}
                  />
                </div>
              )
            })}

            {loading && pendingQuestion && (
              <>
                <div className="user-turn">
                  <div className="user-bubble">{pendingQuestion}</div>
                </div>
                <div className="assistant-turn">
                  <div className="card answer-card searching-turn">
                    {slowSearch ? 'Still searching 770 records…' : 'Thinking and verifying approved records…'}
                  </div>
                </div>
              </>
            )}
            <div ref={streamEndRef} />
          </div>
        )}
      </div>

      <div className="chat-composer-wrap">
        {(approvedGrants.length > 0 || pendingRequests.length > 0) && (
          <div className="access-status-bar">
            {approvedGrants.length > 0 && (
              <div className="chips" style={{ alignItems: 'center' }}>
                <span className="muted">Unlocked access:</span>
                {approvedGrants.map((g) => (
                  <Link
                    key={g.request_id}
                    to={`/documents/${g.granted_doc_id}`}
                    className="pill pill-Approved"
                    style={{ textDecoration: 'none' }}
                  >
                    {g.granted_doc_id} · {g.granted_doc_title}
                  </Link>
                ))}
              </div>
            )}
            {pendingRequests.length > 0 && (
              <span className="muted">
                {pendingRequests.length} permission request{pendingRequests.length > 1 ? 's' : ''} pending Manager approval
              </span>
            )}
          </div>
        )}
        {error && <p className="error" style={{ margin: '0 0 0.5rem' }}>{error}</p>}
        <div className="chat-composer">
          <textarea
            rows={2}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Message Kema… (Enter to send, Shift+Enter for new line)"
            disabled={loading}
          />
          <div className="composer-bar">
            <div className="composer-left">
              <button
                type="button"
                className="date-toggle-btn"
                onClick={() => setShowDatePicker((v) => !v)}
              >
                As-of: {asOf ? asOf.slice(0, 10) : 'Latest'}
              </button>
              {showDatePicker && (
                <>
                  <input
                    type="datetime-local"
                    value={asOf}
                    onChange={(e) => setAsOf(e.target.value)}
                  />
                  {asOf && (
                    <button type="button" onClick={() => setAsOf('')}>
                      Reset
                    </button>
                  )}
                </>
              )}
            </div>
            <button
              type="button"
              className="primary"
              onClick={() => void sendMessage(question)}
              disabled={loading || !question.trim()}
            >
              {loading ? 'Sending…' : 'Send'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
