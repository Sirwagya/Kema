import { StrictMode, useEffect, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'
import { RoleProvider, useRole } from './context/RoleContext'
import { ChatProvider } from './context/ChatContext'
import { api } from './api/client'
import { AppSidebar } from './components/AppSidebar'
import { NewChatButton } from './components/NewChatButton'
import { ExportChatButton } from './components/ExportChatButton'
import { Velaris } from './components/Velaris'
import { LoginScreen } from './screens/LoginScreen'
import { AskScreen } from './screens/AskScreen'
import { LibraryScreen } from './screens/LibraryScreen'
import { DocDetailScreen } from './screens/DocDetailScreen'
import { GraphScreen } from './screens/GraphScreen'
import { EvalScreen } from './screens/EvalScreen'
import { AdminScreen } from './screens/AdminScreen'
import type { ViewerRole } from './types'
import './index.css'

function RequireRole({ allow, children }: { allow: ViewerRole[]; children: ReactNode }) {
  const { viewerRole } = useRole()
  if (!allow.includes(viewerRole)) {
    const needed = allow.length === 1 ? allow[0] : allow.join(' or ')
    return (
      <section className="card">
        <p className="refusal">This view requires {needed} access.</p>
        <Link to="/">Back to Chat</Link>
      </section>
    )
  }
  return <>{children}</>
}

function AppShell() {
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">Skip to content</a>
      <AppSidebar />
      <div className="app-main">
        <header className="topbar">
          <ExportChatButton />
          <NewChatButton />
        </header>
        <main id="main" tabIndex={-1}>
          <Routes>
            <Route path="/" element={<AskScreen />} />
            <Route
              path="/library"
              element={
                <RequireRole allow={['Staff', 'Manager']}>
                  <LibraryScreen />
                </RequireRole>
              }
            />
            <Route
              path="/documents/:docId"
              element={
                <RequireRole allow={['External', 'Staff', 'Manager']}>
                  <DocDetailScreen />
                </RequireRole>
              }
            />
            <Route path="/graph" element={<GraphScreen />} />
            <Route path="/eval" element={<EvalScreen />} />
            <Route
              path="/admin"
              element={
                <RequireRole allow={['Manager']}>
                  <AdminScreen />
                </RequireRole>
              }
            />
          </Routes>
        </main>
      </div>
    </div>
  )
}

// Signed out → login screen. Signed in → validate the stored token once per
// load, then mount the app with chat state scoped to the signed-in user.
function AuthGate() {
  const { session, signOut } = useRole()

  useEffect(() => {
    if (!session) return
    api.me().catch(() => signOut())
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session?.token])

  if (!session) return <LoginScreen />
  return (
    <ChatProvider key={session.username}>
      <AppShell />
    </ChatProvider>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <RoleProvider>
        <Velaris className="velaris-bg" />
        <AuthGate />
      </RoleProvider>
    </BrowserRouter>
  </StrictMode>,
)
