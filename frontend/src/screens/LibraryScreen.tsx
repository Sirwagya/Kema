import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import { StatusPill, VisibilityPill } from '../components/Pills'
import type { Doc, ProjectSummary } from '../types'

export function LibraryScreen() {
  const { viewerRole } = useRole()
  const [projects, setProjects] = useState<ProjectSummary[]>([])
  const [docs, setDocs] = useState<Doc[]>([])
  const [project, setProject] = useState('')
  const [status, setStatus] = useState('')
  const [visibility, setVisibility] = useState('')
  const [search, setSearch] = useState('')
  const [error, setError] = useState<string | null>(null)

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

  return (
    <>
      <h1>Documents</h1>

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
            {viewerRole === 'Manager' && <th />}
          </tr>
        </thead>
        <tbody>
          {docs.length === 0 ? (
            <tr>
              <td colSpan={viewerRole === 'Manager' ? 6 : 4} className="muted">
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
                {viewerRole === 'Manager' && (
                  <td className="row-edit">
                    <Link to={`/documents/${d.doc_id}?edit=1`}>Edit</Link>
                  </td>
                )}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </>
  )
}
