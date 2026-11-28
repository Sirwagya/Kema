import { useEffect, useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useChat } from '../context/ChatContext'
import { useRole } from '../context/RoleContext'
import type { ViewerRole } from '../types'
import { RoleSwitcher } from './RoleSwitcher'

const ROLE_DESCRIPTIONS: Record<ViewerRole, string> = {
  Manager: 'Full & Restricted access',
  Staff: 'Internal employee access',
  External: 'Guest · zero corpus access',
}

export function AppSidebar() {
  const { viewerRole, setViewerRole } = useRole()
  const { threads, activeThreadId, startNewChat, selectThread, removeThread } = useChat()
  const [pendingRequestsCount, setPendingRequestsCount] = useState(0)
  const navigate = useNavigate()
  const location = useLocation()

  useEffect(() => {
    if (viewerRole !== 'Manager') {
      setPendingRequestsCount(0)
      return
    }
    let cancelled = false
    api
      .adminAccessRequests('Manager')
      .then((reqs) => {
        if (!cancelled) {
          setPendingRequestsCount(reqs.filter((r) => r.status === 'Pending').length)
        }
      })
      .catch(() => {
        if (!cancelled) setPendingRequestsCount(0)
      })
    return () => {
      cancelled = true
    }
  }, [viewerRole, location.pathname])

  const handleNewChat = () => {
    startNewChat()
    if (location.pathname !== '/') {
      navigate('/')
    }
  }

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
        <button type="button" className="new-chat-btn" onClick={handleNewChat}>
          + New chat
        </button>
      </div>

      <div className="sidebar-section">
        <div className="sidebar-section-label">Navigation</div>
        <nav className="sidebar-nav">
          <NavLink
            to="/"
            end
            className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
          >
            Chat
          </NavLink>
          {viewerRole !== 'External' && (
            <NavLink
              to="/library"
              className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
            >
              Documents
            </NavLink>
          )}
          {viewerRole === 'Manager' && (
            <>
              <NavLink
                to="/graph"
                className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
              >
                Graph
              </NavLink>
              <NavLink
                to="/eval"
                className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
              >
                Eval
              </NavLink>
              <NavLink
                to="/admin"
                className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
              >
                <span>Admin</span>
                {pendingRequestsCount > 0 && (
                  <span className="nav-badge">{pendingRequestsCount}</span>
                )}
              </NavLink>
            </>
          )}
        </nav>
      </div>

      <div className="sidebar-threads">
        <div className="sidebar-section-label">Chat history</div>
        {threads.length === 0 ? (
          <p className="threads-empty">No chats yet for {viewerRole}</p>
        ) : (
          <ul className="thread-list">
            {threads.map((t) => {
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
                    className="thread-delete"
                    aria-label={`Delete chat ${t.title}`}
                    title="Delete chat"
                    onClick={(e) => {
                      e.stopPropagation()
                      void removeThread(t.thread_id)
                    }}
                  >
                    ×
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
          <div className="account-avatar">{viewerRole[0]}</div>
          <div className="account-meta">
            <div className="account-name">{viewerRole}</div>
            <div className="account-sub">{ROLE_DESCRIPTIONS[viewerRole]}</div>
          </div>
        </div>
        <RoleSwitcher role={viewerRole} onChange={setViewerRole} />
      </div>
    </aside>
  )
}
