import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useChat } from '../context/ChatContext'
import { useRole } from '../context/RoleContext'
import { ModeSwitcher } from './ModeSwitcher'
import type { ViewerRole } from '../types'

const ROLE_DESCRIPTIONS: Record<ViewerRole, string> = {
  Manager: 'Full & Restricted access',
  Staff: 'Internal employee access',
  External: 'Guest · zero corpus access',
}

export function AppSidebar() {
  const { session, viewerRole, signOut } = useRole()
  const { threads, activeThreadId, selectThread, removeThread } = useChat()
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
        {threads.length === 0 ? (
          <p className="threads-empty">No chats yet</p>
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
