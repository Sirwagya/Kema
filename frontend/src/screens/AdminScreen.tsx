import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import { AuditTable } from '../components/AuditTable'
import type { DocumentAudit, GuardrailLogEntry } from '../types'

export function AdminScreen() {
  const { viewerRole } = useRole()

  const [health, setHealth] = useState<{ row_counts: Record<string, number>; embedding_coverage: number } | null>(null)
  const [log, setLog] = useState<GuardrailLogEntry[]>([])
  const [audit, setAudit] = useState<DocumentAudit[]>([])
  const [message, setMessage] = useState<string | null>(null)
  const [ingesting, setIngesting] = useState(false)

  const refreshSystem = useCallback(() => {
    api.health().then(setHealth).catch(() => setHealth(null))
    api.guardrailLog(viewerRole).then(setLog).catch(() => setLog([]))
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
          const total = Object.values(status.row_counts ?? {}).reduce((a, b) => a + b, 0)
          setMessage(`Ingested successfully (${total} total rows/chunks)`)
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

      <section className="card">
        <strong>Dataset Ingest (.xlsx)</strong>
        <div className="toolbar" style={{ marginTop: '0.6rem', marginBottom: 0 }}>
          <input
            type="file"
            accept=".xlsx"
            disabled={ingesting}
            onChange={(e) => e.target.files?.[0] && void upload(e.target.files[0])}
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
