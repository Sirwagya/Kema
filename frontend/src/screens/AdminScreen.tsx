import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import { StatusPill, VisibilityPill } from '../components/Pills'
import type {
  AccessRequestAdmin,
  AdminDocAccess,
  GuardrailLogEntry,
  ViewerRole,
  Visibility,
} from '../types'

type AdminTab = 'access' | 'system'

export function AdminScreen() {
  const { viewerRole } = useRole()
  const [tab, setTab] = useState<AdminTab>('access')

  const [requests, setRequests] = useState<AccessRequestAdmin[]>([])
  const [selectedDocByReq, setSelectedDocByReq] = useState<Record<string, string>>({})
  const [docAccessList, setDocAccessList] = useState<AdminDocAccess[]>([])
  const [docSearch, setDocSearch] = useState('')
  const [docVisFilter, setDocVisFilter] = useState('')
  const [accessNotice, setAccessNotice] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)

  const [health, setHealth] = useState<{ row_counts: Record<string, number>; embedding_coverage: number } | null>(null)
  const [log, setLog] = useState<GuardrailLogEntry[]>([])
  const [message, setMessage] = useState<string | null>(null)
  const [ingesting, setIngesting] = useState(false)

  const refreshAccessControl = useCallback(() => {
    api.adminAccessRequests(viewerRole).then(setRequests).catch(() => setRequests([]))
    api
      .adminDocsAccess(viewerRole, {
        visibility: docVisFilter || undefined,
        q: docSearch.trim() || undefined,
      })
      .then(setDocAccessList)
      .catch(() => setDocAccessList([]))
  }, [viewerRole, docVisFilter, docSearch])

  const refreshSystem = useCallback(() => {
    api.health().then(setHealth).catch(() => setHealth(null))
    api.guardrailLog(viewerRole).then(setLog).catch(() => setLog([]))
  }, [viewerRole])

  const refreshAll = () => {
    refreshAccessControl()
    refreshSystem()
  }

  useEffect(() => {
    refreshAccessControl()
  }, [refreshAccessControl])

  useEffect(() => {
    refreshSystem()
  }, [refreshSystem])

  const decide = async (
    req: AccessRequestAdmin,
    action: 'approve' | 'deny' | 'revoke',
  ) => {
    setBusyId(req.request_id)
    setAccessNotice(null)
    try {
      const chosenDoc = selectedDocByReq[req.request_id] || req.target_doc_id || undefined
      const updated = await api.decideAccessRequest(
        req.request_id,
        { action, ...(chosenDoc ? { doc_id: chosenDoc } : {}) },
        viewerRole,
      )
      setAccessNotice(
        `${updated.request_id}: ${updated.status}` +
          (updated.target_doc_id ? ` (${updated.target_doc_id})` : ''),
      )
      refreshAccessControl()
    } catch (e) {
      setAccessNotice(String(e))
    } finally {
      setBusyId(null)
    }
  }

  const changeVisibility = async (doc: AdminDocAccess, visibility: Visibility) => {
    setBusyId(doc.doc_id)
    setAccessNotice(null)
    try {
      await api.updateDocAccess(doc.doc_id, { visibility }, viewerRole)
      setAccessNotice(`Updated ${doc.doc_id} visibility to ${visibility}`)
      refreshAccessControl()
    } catch (e) {
      setAccessNotice(String(e))
    } finally {
      setBusyId(null)
    }
  }

  const toggleRoleGrant = async (doc: AdminDocAccess, targetRole: ViewerRole) => {
    setBusyId(`${doc.doc_id}-${targetRole}`)
    setAccessNotice(null)
    const hasGrant = doc.granted_roles.includes(targetRole)
    const nextGrants = hasGrant
      ? doc.granted_roles.filter((r) => r !== targetRole)
      : [...doc.granted_roles, targetRole]
    try {
      await api.updateDocAccess(doc.doc_id, { grant_roles: nextGrants }, viewerRole)
      setAccessNotice(
        `${hasGrant ? 'Revoked' : 'Granted'} ${targetRole} access on ${doc.doc_id}`,
      )
      refreshAccessControl()
    } catch (e) {
      setAccessNotice(String(e))
    } finally {
      setBusyId(null)
    }
  }

  const upload = async (file: File) => {
    setIngesting(true)
    setMessage('Ingesting…')
    try {
      const res = await api.ingest(file, viewerRole)
      const total = Object.values(res.row_counts).reduce((a, b) => a + b, 0)
      setMessage(`Ingested successfully (${total} total rows/chunks)`)
      refreshAll()
    } catch (e) {
      setMessage(String(e))
    } finally {
      setIngesting(false)
    }
  }

  const pendingCount = requests.filter((r) => r.status === 'Pending').length

  return (
    <>
      <div className="toolbar" style={{ justifyContent: 'space-between' }}>
        <h1 style={{ margin: 0 }}>Admin</h1>
        <div className="toolbar" style={{ marginBottom: 0 }}>
          <button
            type="button"
            className={tab === 'access' ? 'primary' : ''}
            onClick={() => setTab('access')}
          >
            Access Control {pendingCount > 0 ? `(${pendingCount})` : ''}
          </button>
          <button
            type="button"
            className={tab === 'system' ? 'primary' : ''}
            onClick={() => setTab('system')}
          >
            System & Audit
          </button>
          <button type="button" onClick={refreshAll}>Refresh</button>
        </div>
      </div>

      {tab === 'access' ? (
        <>
          {accessNotice && <div className="card" style={{ marginTop: 0 }}>{accessNotice}</div>}

          <section className="card">
            <div className="toolbar" style={{ justifyContent: 'space-between', marginBottom: '0.5rem' }}>
              <strong>Permission Requests ({requests.length})</strong>
              <span className="muted">
                Pending requests from lower roles appear first; approving grants the requester role access to the document.
              </span>
            </div>
            <table>
              <thead>
                <tr>
                  <th>Request</th>
                  <th>Requester</th>
                  <th>Target Document</th>
                  <th>Owner / Approver</th>
                  <th>Question & Reason</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {requests.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="muted">
                      No permission requests submitted yet.
                    </td>
                  </tr>
                ) : (
                  requests.map((r) => {
                    const chosenDoc = selectedDocByReq[r.request_id] ?? r.target_doc_id ?? ''
                    return (
                      <tr key={r.request_id}>
                        <td><strong>{r.request_id}</strong></td>
                        <td><span className="pill pill-Internal">{r.requester_role}</span></td>
                        <td>
                          {r.target_doc_id ? (
                            <>
                              <Link to={`/documents/${r.target_doc_id}`}>
                                <strong>{r.target_doc_id}</strong>
                              </Link>
                              <div className="muted">
                                {r.target_project_id} · {r.target_project_name ?? r.target_doc_title}
                              </div>
                            </>
                          ) : (
                            <select
                              value={chosenDoc}
                              onChange={(e) =>
                                setSelectedDocByReq((prev) => ({
                                  ...prev,
                                  [r.request_id]: e.target.value,
                                }))
                              }
                            >
                              <option value="">Select document…</option>
                              {docAccessList.map((d) => (
                                <option key={d.doc_id} value={d.doc_id}>
                                  {d.doc_id} ({d.project_id}) · {d.title}
                                </option>
                              ))}
                            </select>
                          )}
                        </td>
                        <td>{r.approver_name ? `${r.approver_name} (${r.approver_person_id})` : 'Manager'}</td>
                        <td>
                          <div>{r.question}</div>
                          {r.reason && <div className="muted">Reason: {r.reason}</div>}
                        </td>
                        <td>
                          <span
                            className={`pill ${
                              r.status === 'Approved'
                                ? 'pill-Approved'
                                : r.status === 'Pending'
                                  ? 'pill-warn'
                                  : 'pill-fail'
                            }`}
                          >
                            {r.status}
                          </span>
                        </td>
                        <td>
                          <div className="chips">
                            {r.status === 'Pending' && (
                              <>
                                <button
                                  type="button"
                                  className="primary"
                                  disabled={busyId === r.request_id || !chosenDoc}
                                  onClick={() => void decide(r, 'approve')}
                                >
                                  Approve
                                </button>
                                <button
                                  type="button"
                                  disabled={busyId === r.request_id}
                                  onClick={() => void decide(r, 'deny')}
                                >
                                  Deny
                                </button>
                              </>
                            )}
                            {r.status === 'Approved' && (
                              <button
                                type="button"
                                disabled={busyId === r.request_id}
                                onClick={() => void decide(r, 'revoke')}
                              >
                                Revoke
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    )
                  })
                )}
              </tbody>
            </table>
          </section>

          <section className="card">
            <div className="toolbar" style={{ justifyContent: 'space-between' }}>
              <strong>Document Access Control ({docAccessList.length})</strong>
              <div className="toolbar" style={{ marginBottom: 0 }}>
                <select value={docVisFilter} onChange={(e) => setDocVisFilter(e.target.value)}>
                  <option value="">All visibilities</option>
                  <option value="Restricted">Restricted</option>
                  <option value="Internal">Internal</option>
                </select>
                <input
                  value={docSearch}
                  onChange={(e) => setDocSearch(e.target.value)}
                  placeholder="Filter by ID, project, title…"
                />
              </div>
            </div>
            <table>
              <thead>
                <tr>
                  <th>Doc</th>
                  <th>Project</th>
                  <th>Title</th>
                  <th>Status</th>
                  <th>Owner</th>
                  <th>Base Visibility</th>
                  <th>Extra Role Grants</th>
                </tr>
              </thead>
              <tbody>
                {docAccessList.map((d) => {
                  const staffGranted = d.granted_roles.includes('Staff')
                  const extGranted = d.granted_roles.includes('External')
                  return (
                    <tr key={d.doc_id}>
                      <td>
                        <Link to={`/documents/${d.doc_id}`}><strong>{d.doc_id}</strong></Link>
                      </td>
                      <td>
                        <strong>{d.project_id}</strong>{' '}
                        <span className="muted">{d.project_name}</span>
                      </td>
                      <td>{d.title}</td>
                      <td><StatusPill status={d.status ?? undefined} /></td>
                      <td className="muted">{d.author_name ?? d.author_id ?? '—'}</td>
                      <td>
                        <select
                          value={d.visibility}
                          disabled={busyId === d.doc_id}
                          onChange={(e) => void changeVisibility(d, e.target.value as Visibility)}
                        >
                          <option value="Internal">Internal</option>
                          <option value="Restricted">Restricted</option>
                        </select>
                      </td>
                      <td>
                        <div className="chips">
                          {d.visibility === 'Restricted' && (
                            <button
                              type="button"
                              className={staffGranted ? 'primary' : ''}
                              disabled={busyId === `${d.doc_id}-Staff`}
                              onClick={() => void toggleRoleGrant(d, 'Staff')}
                            >
                              {staffGranted ? 'Staff ✓' : '+ Staff'}
                            </button>
                          )}
                          <button
                            type="button"
                            className={extGranted ? 'primary' : ''}
                            disabled={busyId === `${d.doc_id}-External`}
                            onClick={() => void toggleRoleGrant(d, 'External')}
                          >
                            {extGranted ? 'External ✓' : '+ External'}
                          </button>
                          {d.visibility === 'Internal' && !extGranted && (
                            <VisibilityPill visibility="Internal" />
                          )}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </section>
        </>
      ) : (
        <>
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
      )}
    </>
  )
}
