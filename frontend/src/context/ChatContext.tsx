import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import { useRole } from './RoleContext'
import type { Answer, ChatMessage, ChatThreadSummary } from '../types'

interface ChatState {
  threads: ChatThreadSummary[]
  activeThreadId: string | null
  messages: ChatMessage[]
  loadingThread: boolean
  startNewChat: () => void
  selectThread: (threadId: string) => Promise<void>
  removeThread: (threadId: string) => Promise<void>
  refreshThreads: () => Promise<void>
  appendExchange: (question: string, asOfIso: string | undefined, answer: Answer) => void
}

const ChatContext = createContext<ChatState | null>(null)

export function ChatProvider({ children }: { children: ReactNode }) {
  const { viewerRole } = useRole()
  const [threads, setThreads] = useState<ChatThreadSummary[]>([])
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [loadingThread, setLoadingThread] = useState(false)

  const refreshThreads = useCallback(async () => {
    try {
      const list = await api.threads(viewerRole)
      setThreads(list)
    } catch {
      setThreads([])
    }
  }, [viewerRole])

  // Switch active account cleanly: clear open thread and reload role-isolated history.
  useEffect(() => {
    let cancelled = false
    setActiveThreadId(null)
    setMessages([])
    api
      .threads(viewerRole)
      .then((list) => {
        if (!cancelled) setThreads(list)
      })
      .catch(() => {
        if (!cancelled) setThreads([])
      })
    return () => {
      cancelled = true
    }
  }, [viewerRole])

  const startNewChat = useCallback(() => {
    setActiveThreadId(null)
    setMessages([])
  }, [])

  const selectThread = useCallback(
    async (threadId: string) => {
      setActiveThreadId(threadId)
      setLoadingThread(true)
      try {
        const detail = await api.thread(threadId, viewerRole)
        setMessages(detail.messages)
      } catch {
        setMessages([])
      } finally {
        setLoadingThread(false)
      }
    },
    [viewerRole],
  )

  const removeThread = useCallback(
    async (threadId: string) => {
      await api.deleteThread(threadId, viewerRole)
      setThreads((prev) => prev.filter((t) => t.thread_id !== threadId))
      if (activeThreadId === threadId) {
        setActiveThreadId(null)
        setMessages([])
      }
    },
    [activeThreadId, viewerRole],
  )

  const appendExchange = useCallback(
    (question: string, asOfIso: string | undefined, answer: Answer) => {
      const tid = answer.thread_id ?? activeThreadId ?? 'local'
      if (answer.thread_id && answer.thread_id !== activeThreadId) {
        setActiveThreadId(answer.thread_id)
      }
      const nowIso = new Date().toISOString()
      const baseId = Date.now()
      const userMsg: ChatMessage = {
        msg_id: baseId,
        thread_id: tid,
        sender: 'user',
        content: question,
        as_of: asOfIso ?? null,
        refused: false,
        citations: [],
        guardrail_flag: false,
        context_injection_flag: false,
        created_at: nowIso,
      }
      const assistantMsg: ChatMessage = {
        msg_id: baseId + 1,
        thread_id: tid,
        sender: 'assistant',
        content: answer.answer,
        as_of: asOfIso ?? null,
        refused: answer.refused,
        citations: answer.citations,
        superseded_note: answer.superseded_note ?? null,
        guardrail_flag: Boolean(answer.guardrail_flag),
        context_injection_flag: Boolean(answer.context_injection_flag),
        latency_ms: answer.latency_ms,
        created_at: nowIso,
      }
      setMessages((prev) => [...prev, userMsg, assistantMsg])
      void refreshThreads()
    },
    [activeThreadId, refreshThreads],
  )

  return (
    <ChatContext.Provider
      value={{
        threads,
        activeThreadId,
        messages,
        loadingThread,
        startNewChat,
        selectThread,
        removeThread,
        refreshThreads,
        appendExchange,
      }}
    >
      {children}
    </ChatContext.Provider>
  )
}

export function useChat(): ChatState {
  const ctx = useContext(ChatContext)
  if (!ctx) throw new Error('useChat must be used inside ChatProvider')
  return ctx
}
