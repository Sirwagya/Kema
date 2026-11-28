import type { ViewerRole } from '../types'

const ROLES: ViewerRole[] = ['External', 'Staff', 'Manager']

export function RoleSwitcher({ role, onChange }: { role: ViewerRole; onChange: (r: ViewerRole) => void }) {
  return (
    <div role="radiogroup" aria-label="Viewer role">
      {ROLES.map((r) => (
        <button
          key={r}
          role="radio"
          aria-checked={role === r}
          onClick={() => onChange(r)}
          style={role === r ? { fontWeight: 700 } : undefined}
        >
          {r}
        </button>
      ))}
    </div>
  )
}
