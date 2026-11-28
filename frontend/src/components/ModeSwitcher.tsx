import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useRole } from '../context/RoleContext'

// Mode switcher at the top of the sidebar: every section (Chat,
// Documents, Graph, Eval, Admin) lives in this dropdown. The button
// names the current section so it stays truthful on any route.
const SECTION_LABELS: Array<{ match: (p: string) => boolean; label: string }> = [
  { match: (p) => p === '/', label: 'Chat' },
  { match: (p) => p.startsWith('/library') || p.startsWith('/documents'), label: 'Documents' },
  { match: (p) => p.startsWith('/graph'), label: 'Graph' },
  { match: (p) => p.startsWith('/eval'), label: 'Eval' },
  { match: (p) => p.startsWith('/admin'), label: 'Admin' },
]

export function ModeSwitcher() {
  const { viewerRole } = useRole()
  const navigate = useNavigate()
  const location = useLocation()
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement | null>(null)

  const current = SECTION_LABELS.find((s) => s.match(location.pathname))?.label ?? 'Chat'

  useEffect(() => {
    if (!open) return
    const onPointerDown = (e: PointerEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const modes = [
    { label: 'Chat', to: '/' },
    ...(viewerRole !== 'External' ? [{ label: 'Documents', to: '/library' }] : []),
    { label: 'Graph', to: '/graph' },
    { label: 'Eval', to: '/eval' },
    ...(viewerRole === 'Manager' ? [{ label: 'Admin', to: '/admin' }] : []),
  ]

  return (
    <div className="mode-switcher" ref={rootRef}>
      <button
        type="button"
        className="mode-switcher-btn"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <span>{current}</span>
        <svg
          className={`mode-chevron${open ? ' open' : ''}`}
          viewBox="0 0 12 12"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M3 4.5L6 7.5L9 4.5"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </button>
      {open && (
        <div className="mode-menu" role="menu">
          {modes.map((m) => {
            const active = current === m.label
            return (
              <button
                key={m.to}
                type="button"
                role="menuitem"
                className={`mode-menu-item${active ? ' active' : ''}`}
                onClick={() => {
                  setOpen(false)
                  if (location.pathname !== m.to) navigate(m.to)
                }}
              >
                <span className="mode-check" aria-hidden="true">
                  {active ? '✓' : ''}
                </span>
                {m.label}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
