import { createContext, useContext, useState, type ReactNode } from 'react'
import type { ViewerRole } from '../types'

export interface Session {
  token: string
  username: string
  display_name: string
  role: ViewerRole
}

interface RoleState {
  session: Session | null
  viewerRole: ViewerRole
  asOf: string
  setAsOf: (v: string) => void
  signIn: (s: Session) => void
  signOut: () => void
}

const RoleContext = createContext<RoleState | null>(null)

// The signed-in session persists to localStorage so a reload keeps you logged in.
// viewerRole always comes from the session; the server derives it from the token.
const SESSION_KEY = 'kema.session'

function initialSession(): Session | null {
  try {
    const raw = localStorage.getItem(SESSION_KEY)
    if (!raw) return null
    const s = JSON.parse(raw) as Session
    return s && typeof s.token === 'string' && s.token ? s : null
  } catch {
    return null
  }
}

export function RoleProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(initialSession)
  const [asOf, setAsOf] = useState<string>('')

  const signIn = (s: Session) => {
    setSession(s)
    try { localStorage.setItem(SESSION_KEY, JSON.stringify(s)) } catch { /* storage unavailable */ }
  }
  const signOut = () => {
    setSession(null)
    try { localStorage.removeItem(SESSION_KEY) } catch { /* storage unavailable */ }
  }

  const viewerRole: ViewerRole = session?.role ?? 'Staff'
  return (
    <RoleContext.Provider value={{ session, viewerRole, asOf, setAsOf, signIn, signOut }}>
      {children}
    </RoleContext.Provider>
  )
}

export function useRole(): RoleState {
  const ctx = useContext(RoleContext)
  if (!ctx) throw new Error('useRole must be used inside RoleProvider')
  return ctx
}

// Token accessor for the API client (kept outside React so client.ts stays framework-free).
export function currentToken(): string | null {
  try {
    const raw = localStorage.getItem(SESSION_KEY)
    if (!raw) return null
    return (JSON.parse(raw) as Session).token ?? null
  } catch {
    return null
  }
}

export function clearStoredSession() {
  try { localStorage.removeItem(SESSION_KEY) } catch { /* storage unavailable */ }
}
