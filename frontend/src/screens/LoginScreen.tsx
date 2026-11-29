import { useState, type FormEvent } from 'react'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import type { ViewerRole } from '../types'

const DEMO_ACCOUNTS: Array<{ username: string; role: ViewerRole }> = [
  { username: 'staff', role: 'Staff' },
  { username: 'manager', role: 'Manager' },
  { username: 'external', role: 'External' },
]
const DEMO_PASSWORD = 'kema2026'

export function LoginScreen() {
  const { signIn } = useRole()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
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

  const fill = (demoUsername: string) => {
    setUsername(demoUsername)
    setPassword(DEMO_PASSWORD)
    setError(null)
  }

  return (
    <main className="login-wrap">
      <div className="login-card">
        <section className="login-roles" aria-labelledby="login-roles-title">
          <div className="brand-row login-brand">
            <span className="brand-mark" aria-hidden="true">K</span>
            <span className="brand-name">Kema</span>
          </div>
          <div className="login-role-list">
            <h2 id="login-roles-title">Choose a demo account</h2>
            <div className="login-role-options" role="group" aria-labelledby="login-roles-title">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.username}
                  type="button"
                  className="login-role"
                  aria-pressed={username === account.username && password === DEMO_PASSWORD}
                  disabled={loading}
                  onClick={() => fill(account.username)}
                >
                  {account.role}
                  <span className="login-role-indicator" aria-hidden="true" />
                </button>
              ))}
            </div>
          </div>
        </section>

        <section className="login-panel" aria-labelledby="login-title">
          <form className="login-form" onSubmit={(e) => void submit(e)}>
            <h1 id="login-title">Sign in to Kema</h1>
            <label className="login-field">
              Username
              <input
                name="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                readOnly={loading}
                required
              />
            </label>
            <label className="login-field">
              Password
              <input
                name="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                readOnly={loading}
                required
              />
            </label>
            {error && <p className="error login-error" role="alert">{error}</p>}
            <button type="submit" className="login-submit" disabled={loading || !username.trim() || !password}>
              {loading ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        </section>
      </div>
    </main>
  )
}
