import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import { AuditTable } from '../components/AuditTable'
import type { Analytics, DocumentAudit, GuardrailLogEntry } from '../types'

export function AdminScreen() {
  const { viewerRole } = useRole()

  const [health, setHealth] = useState<{ row_counts: Record<string, number>; embedding_coverage: number } | null>(null)
  const [log, setLog] = useState<GuardrailLogEntry[]>([])
  const [stats, setStats] = useState<Analytics | null>(null)
  const [audit, setAudit] = useState<DocumentAudit[]>([])
  const [message, setMessage] = useState<string | null>(null)
  const [ingesting, setIngesting] = useState(false)

  const refreshSystem = useCallback(() => {
    api.health().then(setHealth).catch(() => setHealth(null))
    api.guardrailLog(viewerRole).then(setLog).catch(() => setLog([]))
    api.analytics(viewerRole).then(setStats).catch(() => setStats(null))
    api.documentAudit(viewerRole).then(setAudit).catch(() => setAudit([]))
  }, [viewerRole])

  useEffect(() => {
    refreshSystem()
  }, [refreshSystem])

  const upload = async (file: File) => {
    setIngesting(true)
    setMessage('Ingest queued…')
    try {
      const job = await api.ingest(file, viewerRole)
      // Poll the in-process job until it finishes.
      for (;;) {
        await new Promise((r) => setTimeout(r, 1500))
        const status = await api.ingestJob(job.job_id, viewerRole)
        if (status.status === 'done') {
          const { chunks = 0, ...counts } = status.row_counts ?? {}
          const total = Object.values(counts).reduce((a, b) => a + b, 0)
          setMessage(total === 0 ? 'No new rows to import.' : `Added ${total} new rows and indexed ${chunks} chunks.`)
          break
        }
        if (status.status === 'error') {
          setMessage(status.error ?? 'Ingest failed')
          break
        }
        setMessage('Ingesting…')
      }
      refreshSystem()
    } catch (e) {
      setMessage(String(e))
    } finally {
      setIngesting(false)
    }
  }

  return (
    <>
      <div className="toolbar" style={{ justifyContent: 'space-between' }}>
        <h1 style={{ margin: 0 }}>Admin</h1>
        <button type="button" onClick={refreshSystem}>Refresh</button>
      </div>

      {stats && (
        <section className="stat-strip" aria-label="Usage analytics">
          <div className="stat"><span className="stat-value">{stats.total_queries.toLocaleString()}</span><span className="stat-label">Queries · {stats.last_24h} in 24h</span></div>
          <div className="stat"><span className="stat-value">{(stats.refusal_rate * 100).toFixed(1)}%</span><span className="stat-label">Refusal rate</span></div>
          <div className="stat"><span className="stat-value">{(stats.flagged_rate * 100).toFixed(1)}%</span><span className="stat-label">Guardrail flagged</span></div>
          <div className="stat"><span className="stat-value">{stats.p50_latency_ms == null ? '—' : Math.round(stats.p50_latency_ms)} <small>ms</small></span><span className="stat-label">Median latency</span></div>
          <div className="stat"><span className="stat-value">{stats.p95_latency_ms == null ? '—' : Math.round(stats.p95_latency_ms)} <small>ms</small></span><span className="stat-label">p95 latency</span></div>
          <div className="stat stat-wide">
            <span className="stat-label">Last 7 days</span>
            <div className="stat-bars" role="img" aria-label="Queries per day, last 7 days">
              {stats.per_day.map((d) => {
                const max = Math.max(...stats.per_day.map((x) => x.count), 1)
                return (
                  <div key={d.day} className="stat-bar" title={`${d.day}: ${d.count} queries, ${d.refused} refused`}>
                    <div style={{ height: `${Math.max(6, (d.count / max) * 100)}%` }} />
                  </div>
                )
              })}
            </div>
          </div>
          <div className="stat stat-wide">
            <span className="stat-label">Most cited</span>
            <div className="chips">
              {stats.top_cited.length === 0 ? <span className="muted">No answers yet</span> : stats.top_cited.map((c) => (
                <span key={c.doc_id} className="pill pill-Internal">{c.doc_id} · {c.count}</span>
              ))}
            </div>
          </div>
        </section>
      )}

      <section className="card">
        <strong>Dataset Ingest (.xlsx)</strong>
        <p className="muted">Uploads add new records. If an existing ID has different data, the whole upload is rejected.</p>
        <div className="toolbar" style={{ marginTop: '0.6rem', marginBottom: 0 }}>
          <input
            type="file"
            accept=".xlsx"
            disabled={ingesting}
            onChange={(e) => {
              const file = e.currentTarget.files?.[0]
              e.currentTarget.value = ''
              if (file) void upload(file)
            }}
          />
          {message && <span className="muted">{message}</span>}
        </div>
      </section>

      {health && (
        <section className="card">
          <strong>Corpus Health & Embedding Coverage</strong>
          <p className="muted" style={{ marginBottom: '0.25rem' }}>
            Embedding coverage: {(health.embedding_coverage * 100).toFixed(1)}%
          </p>
          <div className="progress-bar">
            <div className="progress-fill" style={{ width: `${Math.min(100, health.embedding_coverage * 100)}%` }} />
          </div>
          <table>
            <thead>
              <tr>
                <th>Table</th>
                <th>Rows</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(health.row_counts).map(([table, n]) => (
                <tr key={table}>
                  <td>{table}</td>
                  <td>{n}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <h2>Document Edit Audit ({audit.length})</h2>
      <AuditTable rows={audit} showDoc />

      <h2>Guardrail & Refusal Log ({log.length})</h2>
      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>Role</th>
            <th>Flags</th>
            <th>Question</th>
            <th>Answer / Refusal</th>
            <th>Latency</th>
          </tr>
        </thead>
        <tbody>
          {log.length === 0 ? (
            <tr>
              <td colSpan={6} className="muted">No flagged or refused queries logged yet.</td>
            </tr>
          ) : (
            log.map((entry) => (
              <tr key={entry.query_id}>
                <td>#{entry.query_id}</td>
                <td>{entry.viewer_role}</td>
                <td>
                  <div className="chips">
                    {entry.flagged_input && <span className="pill pill-warn">input-injection</span>}
                    {entry.flagged_context && <span className="pill pill-warn">context-injection</span>}
                    {entry.refused && <span className="pill pill-fail">refused</span>}
                  </div>
                </td>
                <td>{entry.question}</td>
                <td>{entry.answer ?? '—'}</td>
                <td>{entry.latency_ms ?? 0} ms</td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </>
  )
}
