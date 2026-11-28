import { StrictMode, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'
import { RoleProvider, useRole } from './context/RoleContext'
import { ChatProvider } from './context/ChatContext'
import { AppSidebar } from './components/AppSidebar'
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

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <RoleProvider>
        <ChatProvider>
          <div className="app-shell">
            <AppSidebar />
            <div className="app-main">
              <main>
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
                  <Route
                    path="/graph"
                    element={
                      <RequireRole allow={['Manager']}>
                        <GraphScreen />
                      </RequireRole>
                    }
                  />
                  <Route
                    path="/eval"
                    element={
                      <RequireRole allow={['Manager']}>
                        <EvalScreen />
                      </RequireRole>
                    }
                  />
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
        </ChatProvider>
      </RoleProvider>
    </BrowserRouter>
  </StrictMode>,
)
