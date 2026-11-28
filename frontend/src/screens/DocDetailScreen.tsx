import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import { StatusPill, VisibilityPill } from '../components/Pills'
import type { Doc, DocDetail } from '../types'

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

  useEffect(() => {
    if (!docId) return
    setDoc(null)
    setNotFound(false)
    api
      .document(docId, viewerRole)
      .then(setDoc)
      .catch(() => setNotFound(true))
  }, [docId, viewerRole])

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

      <h1>
        {doc.doc_id} — {doc.title} <StatusPill status={doc.status ?? undefined} />{' '}
        {viewerRole === 'Manager' && <VisibilityPill visibility={doc.visibility ?? undefined} />}
      </h1>

      <p className="muted">
        Project {doc.project_id ?? '—'} · Author: {doc.author ? doc.author.name : (doc.author_id ?? '—')} ·{' '}
        {doc.timestamp.slice(0, 10)}
      </p>

      <pre className="doc-body">{doc.body}</pre>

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
