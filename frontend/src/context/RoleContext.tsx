import { createContext, useContext, useState, type ReactNode } from 'react'
import type { ViewerRole } from '../types'

interface RoleState {
  viewerRole: ViewerRole
  setViewerRole: (r: ViewerRole) => void
  asOf: string
  setAsOf: (v: string) => void
}

const RoleContext = createContext<RoleState | null>(null)

// viewer_role + as_of live in context; the switcher renders in the header.
export function RoleProvider({ children }: { children: ReactNode }) {
  const [viewerRole, setViewerRole] = useState<ViewerRole>('Staff')
  const [asOf, setAsOf] = useState<string>(() => new Date().toISOString().slice(0, 16))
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
