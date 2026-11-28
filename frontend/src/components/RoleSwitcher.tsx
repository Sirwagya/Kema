import type { ViewerRole } from '../types'

const ROLES: ViewerRole[] = ['External', 'Staff', 'Manager']

export function RoleSwitcher({ role, onChange }: { role: ViewerRole; onChange: (r: ViewerRole) => void }) {
  return (
    <div className="role-pills" role="radiogroup" aria-label="Viewer role">
      {ROLES.map((r) => (
        <button
          key={r}
          type="button"
          className={`role-pill${role === r ? ' active' : ''}`}
          role="radio"
          aria-checked={role === r}
          onClick={() => onChange(r)}
        >
          {r}
        </button>
      ))}
    </div>
  )
}
