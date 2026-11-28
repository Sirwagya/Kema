import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import { StatusPill, VisibilityPill } from '../components/Pills'
import type { Doc } from '../types'

export function LibraryScreen() {
  const { viewerRole } = useRole()
  const [docs, setDocs] = useState<Doc[]>([])
  const [project, setProject] = useState<string | undefined>()
  const [status, setStatus] = useState<string | undefined>()

  useEffect(() => {
    api.documents(viewerRole, { project_id: project, status })
      .then(setDocs)
      .catch(() => setDocs([]))
  }, [viewerRole, project, status])

  // Restricted rows never render for Staff/External - no "locked" teasers.
  return (
    <>
      <h1>Library</h1>
      <div className="filter-bar">
        <select value={project ?? ''} onChange={(e) => setProject(e.target.value || undefined)}>
          <option value="">All projects</option>
        </select>
        <select value={status ?? ''} onChange={(e) => setStatus(e.target.value || undefined)}>
          <option value="">All statuses</option>
          {['Approved', 'Draft', 'Unapproved', 'Reference'].map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
      </div>
      <table>
        <tbody>
          {docs.map((d) => (
            <tr key={d.doc_id}>
              <td>
                <Link to={`/documents/${d.doc_id}`}>{d.doc_id}</Link>
              </td>
              <td>{d.title}</td>
              <td><StatusPill status={d.status} /></td>
              <td><VisibilityPill visibility={d.visibility} /></td>
              <td>{d.author_id}</td>
              <td>{d.timestamp.slice(0, 16).replace('T', ' ')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
