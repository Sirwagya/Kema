import { useState, type FormEvent } from 'react'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import { Globe } from '../components/Globe'
import type { ViewerRole } from '../types'

const DEMO_ACCOUNTS: Array<{ username: string; name: string; role: ViewerRole; blurb: string }> = [
  { username: 'manager', name: 'Ananya Iyer', role: 'Manager', blurb: 'Full & restricted corpus access' },
  { username: 'staff', name: 'Rahul Verma', role: 'Staff', blurb: 'Internal employee access' },
  { username: 'external', name: 'Priya Nair', role: 'External', blurb: 'Guest · zero corpus access' },
]
const DEMO_PASSWORD = 'kema2026'

export function LoginScreen() {
  const { signIn } = useRole()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const submit = async (e?: FormEvent) => {
    e?.preventDefault()
    if (!username.trim() || !password || loading) return
    setLoading(true)
    setError(null)
    try {
      signIn(await api.login(username.trim(), password))
    } catch (err) {
      setError(
        err instanceof TypeError
          ? 'Cannot reach the backend. Check it is running on port 8000.'
          : err instanceof Error
            ? err.message
            : 'Invalid username or password.',
      )
    } finally {
      setLoading(false)
    }
  }

  const fill = (u: string) => {
    setUsername(u)
    setPassword(DEMO_PASSWORD)
    setError(null)
  }

  return (
    <div className="login-wrap">
      <div className="login-card">
        <div className="login-hero">
          <Globe size={120} />
        </div>
        <div className="brand-row login-brand">
          <span className="brand-mark">K</span>
          <span className="brand-name">Kema</span>
        </div>
        <p className="muted login-sub">
          Cited, as-of, role-aware answers over your connected project knowledge.
        </p>

        <form className="login-form" onSubmit={(e) => void submit(e)}>
          <input
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="Username"
            autoComplete="username"
            autoFocus
          />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password"
            autoComplete="current-password"
          />
          {error && <p className="error login-error">{error}</p>}
          <button type="submit" className="primary login-submit" disabled={loading || !username.trim() || !password}>
            {loading ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        <div className="demo-creds">
          <div className="sidebar-section-label">Demo access · password {DEMO_PASSWORD}</div>
          <div className="demo-cred-grid">
            {DEMO_ACCOUNTS.map((a) => (
              <button
                key={a.username}
                type="button"
                className="demo-cred"
                onClick={() => fill(a.username)}
              >
                <span className="demo-cred-role">{a.role}</span>
                <span className="demo-cred-name">{a.name}</span>
                <span className="demo-cred-user">{a.username}</span>
                <span className="demo-cred-blurb">{a.blurb}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
