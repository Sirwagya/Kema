import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { api } from '../api/client'
import { useChat } from '../context/ChatContext'
import { useRole } from '../context/RoleContext'
import { AnswerCard } from '../components/AnswerCard'
import { AnimatedTurn } from '../components/AnimatedTurn'
import { Globe } from '../components/Globe'
import { PracticeQueryChips } from '../components/PracticeQueryChips'
import type { Answer, ChatMessage, PracticeQuery, ViewerRole } from '../types'

function messageToAnswer(m: ChatMessage): Answer {
  return {
    refused: m.refused,
    answer: m.content,
    citations: m.citations,
    superseded_note: m.superseded_note ?? null,
    guardrail_flag: m.guardrail_flag,
    context_injection_flag: m.context_injection_flag,
    latency_ms: m.latency_ms ?? 0,
    thread_id: m.thread_id,
  }
}

export function AskScreen() {
  const { viewerRole, asOf, setAsOf } = useRole()
  const { activeThreadId, messages, loadingThread, appendExchange } = useChat()

  const [question, setQuestion] = useState('')
  const [queries, setQueries] = useState<PracticeQuery[]>([])
  const [loading, setLoading] = useState(false)
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null)
  const [slowSearch, setSlowSearch] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showDatePicker, setShowDatePicker] = useState(false)

  const streamEndRef = useRef<HTMLDivElement | null>(null)
  // Turns that already existed when a thread finished loading render without
  // entrance animation; only new exchanges animate in.
  const baselineRef = useRef(0)
  const wasLoadingRef = useRef(false)

  useEffect(() => {
    if (wasLoadingRef.current && !loadingThread) baselineRef.current = messages.length
    wasLoadingRef.current = loadingThread
  }, [loadingThread, messages.length])

  useEffect(() => {
    api.practiceQueries(viewerRole).then(setQueries).catch(() => setQueries([]))
  }, [viewerRole])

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

  return (
    <div className="chat-layout">
      <div className="chat-stream">
        {loadingThread ? (
          <p className="muted" style={{ paddingTop: '2rem', textAlign: 'center' }}>
            Loading conversation…
          </p>
        ) : isEmpty ? (
          <div className="chat-empty">
            <div className="ask-hero">
              <Globe size={250} />
            </div>
            <h1>Ask Kema</h1>
            <p className="muted">
              Ask about approved project decisions, policies, tasks, or follow up continuously within a thread.
            </p>
            {queries.length > 0 && (
              <div className="chat-suggestions">
                <PracticeQueryChips queries={queries.slice(0, 5)} onPick={pick} disabled={loading} />
              </div>
            )}
          </div>
        ) : (
          <div className="chat-messages">
            {messages.map((m, idx) => {
              const animate = idx >= baselineRef.current
              if (m.sender === 'user') {
                return (
                  <AnimatedTurn key={m.msg_id} animate={animate} className="user-turn">
                    <div className="user-bubble">
                      <div>{m.content}</div>
                      {m.as_of && (
                        <div className="user-asof">as of {m.as_of.slice(0, 10)}</div>
                      )}
                    </div>
                  </AnimatedTurn>
                )
              }
              return (
                <AnimatedTurn key={m.msg_id} animate={animate} stagger className="assistant-turn">
                  <AnswerCard
                    answer={messageToAnswer(m)}
                    askedRole={viewerRole}
                  />
                </AnimatedTurn>
              )
            })}

            {loading && pendingQuestion && (
              <>
                <AnimatedTurn className="user-turn">
                  <div className="user-bubble">{pendingQuestion}</div>
                </AnimatedTurn>
                <AnimatedTurn className="assistant-turn">
                  <div className="card answer-card searching-turn">
                    <span className="thinking-text">
                      {slowSearch ? 'Still searching the approved records' : 'Thinking and verifying approved records'}
                    </span>
                    <span className="thinking-dots" aria-hidden="true">
                      <span>.</span><span>.</span><span>.</span>
                    </span>
                  </div>
                </AnimatedTurn>
              </>
            )}
            <div ref={streamEndRef} />
          </div>
        )}
      </div>

      <div className="chat-composer-wrap">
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
