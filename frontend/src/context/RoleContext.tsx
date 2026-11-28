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
export function RoleProvider({ children }: { children: ReactNode }) {
  const [viewerRole, setViewerRole] = useState<ViewerRole>('Staff')
  const [asOf, setAsOf] = useState<string>('')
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
