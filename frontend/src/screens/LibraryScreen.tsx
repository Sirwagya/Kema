import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import { StatusPill, VisibilityPill } from '../components/Pills'
import type { Doc, DocStatus, ProjectSummary, Visibility } from '../types'

export function LibraryScreen() {
  const { viewerRole } = useRole()
  const [projects, setProjects] = useState<ProjectSummary[]>([])
  const [docs, setDocs] = useState<Doc[]>([])
  const [project, setProject] = useState('')
  const [status, setStatus] = useState('')
  const [visibility, setVisibility] = useState('')
  const [search, setSearch] = useState('')
  const [error, setError] = useState<string | null>(null)

  const [showAdd, setShowAdd] = useState(false)
  const [newProjectId, setNewProjectId] = useState('P001')
  const [newTitle, setNewTitle] = useState('')
  const [newStatus, setNewStatus] = useState<DocStatus>('Approved')
  const [newVisibility, setNewVisibility] = useState<Visibility>('Internal')
  const [newAuthorId, setNewAuthorId] = useState('U001')
  const [newSupersedes, setNewSupersedes] = useState('')
  const [newBody, setNewBody] = useState('')
  const [addMessage, setAddMessage] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const loadDocuments = () => {
    setError(null)
    api
      .documents(viewerRole, {
        project_id: project || undefined,
        status: status || undefined,
        visibility: viewerRole === 'Manager' ? visibility || undefined : undefined,
        q: search.trim() || undefined,
      })
      .then(setDocs)
      .catch((e) => {
        setDocs([])
        setError(String(e))
      })
  }

  useEffect(() => {
    if (viewerRole !== 'Manager') setVisibility('')
    api.projects(viewerRole).then(setProjects).catch(() => setProjects([]))
  }, [viewerRole])

  useEffect(() => {
    loadDocuments()
  }, [viewerRole, project, status, visibility, search])

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setAddMessage(null)
    try {
      const created = await api.createDocument(
        {
          project_id: newProjectId,
          title: newTitle,
          status: newStatus,
          visibility: newVisibility,
          author_id: newAuthorId.trim() || null,
          supersedes_doc: newSupersedes.trim() || null,
          body: newBody,
        },
        viewerRole,
      )
      setAddMessage(`Added ${created.doc_id}`)
      setNewTitle('')
      setNewSupersedes('')
      setNewBody('')
      loadDocuments()
    } catch (err) {
      setAddMessage(String(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <div className="toolbar" style={{ justifyContent: 'space-between' }}>
        <h1 style={{ margin: 0 }}>Documents</h1>
        {viewerRole === 'Manager' && (
          <button type="button" onClick={() => setShowAdd((v) => !v)}>
            {showAdd ? 'Close' : '+ New Document'}
          </button>
        )}
      </div>

      {viewerRole === 'Manager' && showAdd && (
        <form className="card stack" onSubmit={(e) => void handleCreate(e)}>
          <strong>New Document</strong>
          <div className="toolbar">
            <label>
              Project{' '}
              <input value={newProjectId} onChange={(e) => setNewProjectId(e.target.value)} style={{ width: 90 }} required />
            </label>
            <label>
              Title <input value={newTitle} onChange={(e) => setNewTitle(e.target.value)} required />
            </label>
            <label>
              Status{' '}
              <select value={newStatus} onChange={(e) => setNewStatus(e.target.value as DocStatus)}>
                {(['Approved', 'Draft', 'Unapproved', 'Reference'] as const).map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </label>
            <label>
              Visibility{' '}
              <select value={newVisibility} onChange={(e) => setNewVisibility(e.target.value as Visibility)}>
                <option value="Internal">Internal</option>
                <option value="Restricted">Restricted</option>
              </select>
            </label>
            <label>
              Author <input value={newAuthorId} onChange={(e) => setNewAuthorId(e.target.value)} style={{ width: 80 }} />
            </label>
            <label>
              Supersedes{' '}
              <input
                value={newSupersedes}
                onChange={(e) => setNewSupersedes(e.target.value)}
                placeholder="D003"
                style={{ width: 90 }}
              />
            </label>
          </div>
          <textarea
            value={newBody}
            onChange={(e) => setNewBody(e.target.value)}
            placeholder="Document body…"
            required
          />
          <div className="toolbar">
            <button type="submit" className="primary" disabled={saving}>
              {saving ? 'Saving…' : 'Save Document'}
            </button>
            {addMessage && <span className="muted">{addMessage}</span>}
          </div>
        </form>
      )}

      <div className="toolbar">
        <select value={project} onChange={(e) => setProject(e.target.value)}>
          <option value="">All projects ({projects.length})</option>
          {projects.map((p) => (
            <option key={p.project_id} value={p.project_id}>
              {p.project}
            </option>
          ))}
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          {['Approved', 'Draft', 'Unapproved', 'Reference'].map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
        {viewerRole === 'Manager' && (
          <select value={visibility} onChange={(e) => setVisibility(e.target.value)}>
            <option value="">All visibilities</option>
            <option value="Internal">Internal</option>
            <option value="Restricted">Restricted</option>
          </select>
        )}
        <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search documents…" />
        <span className="muted">{docs.length} shown</span>
      </div>

      {error && <p className="error">{error}</p>}

      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>Title</th>
            <th>Status</th>
            {viewerRole === 'Manager' && <th>Visibility</th>}
            <th>Updated</th>
          </tr>
        </thead>
        <tbody>
          {docs.length === 0 ? (
            <tr>
              <td colSpan={viewerRole === 'Manager' ? 5 : 4} className="muted">
                No documents match the current filters.
              </td>
            </tr>
          ) : (
            docs.map((d) => (
              <tr key={d.doc_id}>
                <td>
                  <Link to={`/documents/${d.doc_id}`}>{d.doc_id}</Link>
                </td>
                <td>{d.title}</td>
                <td><StatusPill status={d.status ?? undefined} /></td>
                {viewerRole === 'Manager' && <td><VisibilityPill visibility={d.visibility ?? undefined} /></td>}
                <td className="muted">{d.timestamp.slice(0, 10)}</td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </>
  )
}
