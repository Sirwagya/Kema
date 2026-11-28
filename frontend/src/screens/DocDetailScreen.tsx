import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import { StatusPill, VisibilityPill } from '../components/Pills'
import { AuditTable } from '../components/AuditTable'
import type { Doc, DocDetail, DocumentAudit } from '../types'

function docLabel(d: Doc, headApprovedId: string | undefined): string {
  if (d.status === 'Draft' || d.status === 'Unapproved') return 'Not approved'
  if (d.status === 'Reference') return 'Reference'
  if (d.status === 'Approved') return d.doc_id === headApprovedId ? 'Current' : 'Superseded'
  return ''
}

export function DocDetailScreen() {
  const { docId } = useParams()
  const { viewerRole } = useRole()
  const [doc, setDoc] = useState<DocDetail | null>(null)
  const [notFound, setNotFound] = useState(false)
  const [params, setParams] = useSearchParams()
  const [draft, setDraft] = useState({ title: '', body: '', status: 'Draft', visibility: 'Internal' })
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [audit, setAudit] = useState<DocumentAudit[]>([])
  const isManager = viewerRole === 'Manager'
  const editing = isManager && params.get('edit') === '1'

  useEffect(() => {
    if (!docId) return
    setDoc(null)
    setNotFound(false)
    api
      .document(docId, viewerRole)
      .then(setDoc)
      .catch(() => setNotFound(true))
  }, [docId, viewerRole])

  useEffect(() => {
    if (doc && editing) {
      setDraft({
        title: doc.title ?? '',
        body: doc.body ?? '',
        status: doc.status ?? 'Draft',
        visibility: doc.visibility ?? 'Internal',
      })
      setSaveError(null)
    }
  }, [doc?.doc_id, editing])

  useEffect(() => {
    if (docId && isManager) api.documentAudit(viewerRole, docId).then(setAudit).catch(() => setAudit([]))
    else setAudit([])
  }, [docId, isManager, viewerRole, doc?.title, doc?.status, doc?.visibility, doc?.body])

  const setEditing = (on: boolean) => {
    const next = new URLSearchParams(params)
    if (on) next.set('edit', '1')
    else next.delete('edit')
    setParams(next, { replace: true })
  }

  const save = async () => {
    if (!doc) return
    setSaving(true)
    setSaveError(null)
    try {
      const patch: Record<string, string> = {}
      if (draft.title.trim() !== (doc.title ?? '')) patch.title = draft.title.trim()
      if (draft.body !== (doc.body ?? '')) patch.body = draft.body
      if (draft.status !== doc.status) patch.status = draft.status
      if (draft.visibility !== doc.visibility) patch.visibility = draft.visibility
      if (Object.keys(patch).length > 0) setDoc(await api.updateDocument(doc.doc_id, patch))
      setEditing(false)
      setSaved(true)
      window.setTimeout(() => setSaved(false), 2500)
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : 'Could not save')
    } finally {
      setSaving(false)
    }
  }

  if (notFound) {
    return (
      <section className="card">
        <p className="refusal">Document not found or not accessible.</p>
        <Link to="/library">← Back to Documents</Link>
      </section>
    )
  }
  if (!doc) return <p className="muted">Loading…</p>

  const headApprovedId = doc.chain.filter((d) => d.status === 'Approved').slice(-1)[0]?.doc_id
  const historyDocs = doc.project_documents.length > 0 ? doc.project_documents : doc.chain

  return (
    <>
      <p style={{ margin: '0 0 0.75rem' }}>
        <Link to="/library">← Back to Documents</Link>
      </p>

      <div className="doc-title-row">
        <h1>
          {doc.doc_id} — {doc.title} <StatusPill status={doc.status ?? undefined} />{' '}
          {isManager && <VisibilityPill visibility={doc.visibility ?? undefined} />}
        </h1>
        {isManager && !editing && (
          <button type="button" className="doc-edit-btn" onClick={() => setEditing(true)}>
            Edit
          </button>
        )}
        {saved && <span className="muted doc-saved">Saved</span>}
      </div>

      <p className="muted">
        Project {doc.project_id ?? '—'} · Author: {doc.author ? doc.author.name : (doc.author_id ?? '—')} ·{' '}
        {doc.timestamp.slice(0, 10)}
      </p>

      {editing ? (
        <form
          className="doc-edit"
          onSubmit={(e) => {
            e.preventDefault()
            void save()
          }}
        >
          <label>
            <span>Title</span>
            <input value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} required />
          </label>
          <div className="doc-edit-row">
            <label>
              <span>Status</span>
              <select value={draft.status} onChange={(e) => setDraft({ ...draft, status: e.target.value })}>
                {['Draft', 'Approved', 'Unapproved', 'Reference'].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
            <label>
              <span>Access</span>
              <select value={draft.visibility} onChange={(e) => setDraft({ ...draft, visibility: e.target.value })}>
                <option value="Internal">Internal (staff and managers)</option>
                <option value="Restricted">Restricted (managers only)</option>
              </select>
            </label>
          </div>
          <label>
            <span>Content</span>
            <textarea
              className="doc-edit-body"
              value={draft.body}
              onChange={(e) => setDraft({ ...draft, body: e.target.value })}
            />
          </label>
          {saveError && <p className="error">{saveError}</p>}
          <div className="doc-edit-actions">
            <button type="submit" className="primary" disabled={saving || !draft.title.trim()}>
              {saving ? 'Saving…' : 'Save changes'}
            </button>
            <button type="button" onClick={() => setEditing(false)} disabled={saving}>
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <pre className="doc-body">{doc.body}</pre>
      )}

      <h2>Project Documents & Lineage</h2>
      <div className="stack">
        {historyDocs.map((p) => (
          <div key={p.doc_id} className={`timeline-item ${p.doc_id === doc.doc_id ? 'active' : ''}`}>
            <Link to={`/documents/${p.doc_id}`}><strong>{p.doc_id}</strong></Link>
            <span>{p.title}</span>
            <StatusPill status={p.status ?? undefined} />
            <span className="pill pill-Internal">{docLabel(p, headApprovedId)}</span>
            <span className="muted">{p.timestamp.slice(0, 10)}</span>
          </div>
        ))}
      </div>

      {isManager && audit.length > 0 && (
        <>
          <h2>Edit history</h2>
          <AuditTable rows={audit} />
        </>
      )}

      {doc.related_tasks.length > 0 && (
        <>
          <h2>Related Tasks</h2>
          <table>
            <thead>
              <tr>
                <th>Task</th>
                <th>Title</th>
                <th>Status</th>
                <th>Due</th>
              </tr>
            </thead>
            <tbody>
              {doc.related_tasks.map((t) => (
                <tr key={t.task_id}>
                  <td><strong>{t.task_id}</strong></td>
                  <td>{t.title}</td>
                  <td>{t.status}</td>
                  <td className="muted">{t.due_date ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {doc.meeting && (
        <>
          <h2>Meeting Note ({doc.meeting.meeting_id})</h2>
          <p className="card" style={{ marginTop: 0 }}>{doc.meeting.transcript_excerpt}</p>
        </>
      )}
    </>
  )
}
