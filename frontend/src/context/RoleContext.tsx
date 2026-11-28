import { createContext, useContext, useState, type ReactNode } from 'react'
import type { ViewerRole } from '../types'

interface RoleState {
  viewerRole: ViewerRole
  setViewerRole: (r: ViewerRole) => void
  asOf: string
  setAsOf: (v: string) => void
}

const RoleContext = createContext<RoleState | null>(null)

export function toLocalInputValue(isoOrDate: string | Date): string {
  const d = typeof isoOrDate === 'string' ? new Date(isoOrDate) : isoOrDate
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

// viewer_role + as_of live in context; empty asOf = Latest (current server time).
// viewerRole persists to localStorage so a reload keeps the demo role.
const ROLE_KEY = 'kema.viewerRole'

function initialRole(): ViewerRole {
  try {
    const saved = localStorage.getItem(ROLE_KEY)
    if (saved === 'External' || saved === 'Staff' || saved === 'Manager') return saved
  } catch { /* storage unavailable */ }
  return 'Staff'
}

export function RoleProvider({ children }: { children: ReactNode }) {
  const [viewerRole, setViewerRoleState] = useState<ViewerRole>(initialRole)
  const [asOf, setAsOf] = useState<string>('')
  const setViewerRole = (r: ViewerRole) => {
    setViewerRoleState(r)
    try { localStorage.setItem(ROLE_KEY, r) } catch { /* storage unavailable */ }
  }
  return (
    <RoleContext.Provider value={{ viewerRole, setViewerRole, asOf, setAsOf }}>
      {children}
    </RoleContext.Provider>
  )
}

export function useRole(): RoleState {
  const ctx = useContext(RoleContext)
  if (!ctx) throw new Error('useRole must be used inside RoleProvider')
  return ctx
}
