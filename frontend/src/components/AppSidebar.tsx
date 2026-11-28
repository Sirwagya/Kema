import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useChat } from '../context/ChatContext'
import { useRole } from '../context/RoleContext'
import { ModeSwitcher } from './ModeSwitcher'
import type { ChatThreadSummary, ViewerRole } from '../types'

const ROLE_DESCRIPTIONS: Record<ViewerRole, string> = {
  Manager: 'Full & Restricted access',
  Staff: 'Internal employee access',
  External: 'Guest · zero corpus access',
}

export function AppSidebar() {
  const { session, viewerRole, signOut } = useRole()
  const { threads: allThreads, activeThreadId, selectThread, removeThread, startNewChat } = useChat()
  const [search, setSearch] = useState('')
  const [found, setFound] = useState<ChatThreadSummary[] | null>(null)
  const searchRef = useRef<HTMLInputElement>(null)
  const threads = search.trim() && found ? found : allThreads
  const navigate = useNavigate()
  const location = useLocation()

  const handleLogout = () => {
    void api.logout().finally(signOut)
  }

  // Pins are a per-user, client-side preference (no backend field for it).
  const pinKey = `kema.pinned.${session?.username ?? 'anon'}`
  const [pinned, setPinned] = useState<string[]>(() => {
    try {
      return JSON.parse(localStorage.getItem(pinKey) ?? '[]')
    } catch {
      return []
    }
  })
  const togglePin = (id: string) => {
    const next = pinned.includes(id) ? pinned.filter((x) => x !== id) : [...pinned, id]
    setPinned(next)
    localStorage.setItem(pinKey, JSON.stringify(next))
  }
  const orderedThreads = [
    ...threads.filter((t) => pinned.includes(t.thread_id)),
    ...threads.filter((t) => !pinned.includes(t.thread_id)),
  ]

  // Debounced server search over titles and message text (scoped to this role).
  useEffect(() => {
    const q = search.trim()
    if (!q) {
      setFound(null)
      return
    }
    const id = window.setTimeout(() => {
      api.threads(viewerRole, q).then(setFound).catch(() => setFound([]))
    }, 220)
    return () => window.clearTimeout(id)
  }, [search, viewerRole, allThreads.length])

  // Keyboard shortcuts: Ctrl/Cmd+K search chats, Ctrl/Cmd+Shift+O new chat, "/" focus the composer.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.metaKey || e.ctrlKey
      const target = e.target as HTMLElement | null
      const typing = !!target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable)
      if (mod && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        searchRef.current?.focus()
        searchRef.current?.select()
      } else if (mod && e.shiftKey && e.key.toLowerCase() === 'o') {
        e.preventDefault()
        startNewChat()
        if (location.pathname !== '/') navigate('/')
      } else if (e.key === '/' && !typing && !mod) {
        const ta = document.querySelector<HTMLTextAreaElement>('.chat-composer textarea')
        if (ta) {
          e.preventDefault()
          ta.focus()
        }
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [startNewChat, navigate, location.pathname])

  const handleSelectThread = (threadId: string) => {
    void selectThread(threadId)
    if (location.pathname !== '/') {
      navigate('/')
    }
  }

  return (
    <aside className="sidebar" aria-label="Workspace navigation and chat history">
      <div className="sidebar-top">
        <div className="brand-row">
          <span className="brand-mark">K</span>
          <span className="brand-name">Kema</span>
        </div>
        <ModeSwitcher />
      </div>

      <div className="sidebar-threads">
        <div className="sidebar-section-label">Chat history</div>
        <div className="thread-search">
          <svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><circle cx="7" cy="7" r="4.5" stroke="currentColor" strokeWidth="1.4" /><path d="M10.5 10.5L14 14" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" /></svg>
          <input
            ref={searchRef}
            type="search"
            value={search}
            placeholder="Search chats"
            aria-label="Search chats"
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                setSearch('')
                searchRef.current?.blur()
              }
            }}
          />
          <kbd>{navigator.platform.includes('Mac') ? '⌘K' : 'Ctrl K'}</kbd>
        </div>
        {threads.length === 0 ? (
          <p className="threads-empty">{search.trim() ? 'No chats match' : 'No chats yet'}</p>
        ) : (
          <ul className="thread-list">
            {orderedThreads.map((t) => {
              const isActive = activeThreadId === t.thread_id && location.pathname === '/'
              return (
                <li key={t.thread_id} className={`thread-row${isActive ? ' active' : ''}`}>
                  <button
                    type="button"
                    className="thread-btn"
                    title={t.title}
                    onClick={() => handleSelectThread(t.thread_id)}
                  >
                    {t.title}
                  </button>
                  <button
                    type="button"
                    className={`thread-pin${pinned.includes(t.thread_id) ? ' pinned' : ''}`}
                    aria-label={pinned.includes(t.thread_id) ? 'Unpin chat' : 'Pin chat'}
                    title={pinned.includes(t.thread_id) ? 'Unpin chat' : 'Pin chat'}
                    onClick={(e) => {
                      e.stopPropagation()
                      togglePin(t.thread_id)
                    }}
                  >
                    <svg viewBox="0 0 16 16" aria-hidden="true" fill={pinned.includes(t.thread_id) ? 'currentColor' : 'none'}>
                      <path d="M6 2h4l-.6 4.2L12 8.5V10H8.8V14H7.2V10H4V8.5l2.6-2.3z" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
                    </svg>
                  </button>
                  <button
                    type="button"
                    className="thread-delete"
                    aria-label={`Delete chat ${t.title}`}
                    title="Delete chat"
                    onClick={(e) => {
                      e.stopPropagation()
                      void removeThread(t.thread_id)
                    }}
                  >
                    <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
                      <path d="M3 4.5h10M6.5 4.5V3h3v1.5M5 4.5l.5 8.5h5l.5-8.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </div>

      <div className="account-dock">
        <div className="sidebar-section-label">Account</div>
        <div className="account-card">
          <div className="account-avatar">{session?.display_name?.[0] ?? '?'}</div>
          <div className="account-meta">
            <div className="account-name">{session?.display_name ?? 'Signed out'}</div>
            <div className="account-sub">{ROLE_DESCRIPTIONS[viewerRole]}</div>
          </div>
        </div>
        <button type="button" className="logout-btn" onClick={handleLogout}>
          Sign out
        </button>
      </div>
    </aside>
  )
}
