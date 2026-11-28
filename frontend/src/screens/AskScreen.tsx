import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { BorderBeam } from 'border-beam'
import { DiaTextReveal } from '../components/DiaTextReveal'
import { api } from '../api/client'
import { useChat } from '../context/ChatContext'
import { useRole } from '../context/RoleContext'
import { AnswerCard } from '../components/AnswerCard'
import { AnimatedTurn } from '../components/AnimatedTurn'
import { Globe } from '../components/Globe'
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
  const { session, viewerRole, asOf, setAsOf } = useRole()
  const { activeThreadId, messages, loadingThread, appendExchange } = useChat()

  const [question, setQuestion] = useState('')
  const [queries, setQueries] = useState<PracticeQuery[]>([])
  const [loading, setLoading] = useState(false)
  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null)
  const [slowSearch, setSlowSearch] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showDatePicker, setShowDatePicker] = useState(false)

  const streamEndRef = useRef<HTMLDivElement | null>(null)
  const textareaRef = useRef<HTMLTextAreaElement | null>(null)

  const autoResize = () => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`
  }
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
    requestAnimationFrame(autoResize)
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

  const hour = new Date().getHours()
  const daypart = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'
  const firstName = session?.display_name?.split(' ')[0] ?? 'there'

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
              <Globe size={190} />
            </div>
            <h1 className="ask-greeting">
              <DiaTextReveal text={`${daypart}, ${firstName}.`} />
            </h1>
            <p className="ask-sub">Can I help you with anything?</p>
            {queries.length > 0 && (
              <div className="ask-cards">
                {queries.slice(0, 4).map((q) => (
                  <button
                    key={q.query_id}
                    type="button"
                    className="ask-card"
                    disabled={loading}
                    onClick={() => pick(q)}
                  >
                    <span className="ask-card-title">{q.question}</span>
                    <span className="ask-card-sub">{q.project_id ?? 'All projects'}</span>
                  </button>
                ))}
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
        <BorderBeam size="line" colorVariant="mono" staticColors duration={4.5} borderRadius={20} strength={0.7}>
        <div className="chat-composer">
          <textarea
            ref={textareaRef}
            rows={1}
            value={question}
            onChange={(e) => {
              setQuestion(e.target.value)
              autoResize()
            }}
            onKeyDown={handleKeyDown}
            placeholder="Message Kema…"
            disabled={loading}
          />
          <div className="composer-bar">
            <div className="composer-left">
              <button
                type="button"
                className="date-toggle-btn"
                title="Answer as of a past date"
                onClick={() => setShowDatePicker((v) => !v)}
              >
                {asOf ? `As of ${asOf.slice(0, 10)}` : 'As of: Latest'}
              </button>
              {showDatePicker && (
                <>
                  <input
                    type="datetime-local"
                    value={asOf}
                    onChange={(e) => setAsOf(e.target.value)}
                  />
                  {asOf && (
                    <button type="button" className="date-toggle-btn" onClick={() => setAsOf('')}>
                      Reset
                    </button>
                  )}
                </>
              )}
            </div>
            <button
              type="button"
              className="send-btn"
              aria-label="Send message"
              onClick={() => void sendMessage(question)}
              disabled={loading || !question.trim()}
            >
              <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path
                  d="M8 13V3M8 3L3.5 7.5M8 3l4.5 4.5"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>
          </div>
        </div>
        </BorderBeam>
      </div>
    </div>
  )
}
