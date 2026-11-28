import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import { StatusPill, VisibilityPill } from '../components/Pills'
import type { Doc } from '../types'

export function DocDetailScreen() {
  const { docId } = useParams()
  const { viewerRole } = useRole()
  const [doc, setDoc] = useState<Doc | null>(null)
  const [notFound, setNotFound] = useState(false)

  useEffect(() => {
    if (!docId) return
    api.document(docId, viewerRole)
      .then(setDoc)
      .catch(() => setNotFound(true))
  }, [docId, viewerRole])

  if (notFound) return <p>Not found.</p>
  if (!doc) return null

  // TODO(version timeline): walk supersedes_doc both directions; label Working
  // note as "not approved" and Handover guide as "stale" in the timeline.
  return (
    <>
      <h1>
        {doc.doc_id} <StatusPill status={doc.status} /> <VisibilityPill visibility={doc.visibility} />
      </h1>
      <dl>
        <dt>Title</dt>
        <dd>{doc.title}</dd>
        <dt>Author</dt>
        <dd>{doc.author_id}</dd>
        <dt>Timestamp</dt>
        <dd>{doc.timestamp}</dd>
        <dt>Project</dt>
        <dd>{doc.project_id}</dd>
        <dt>Supersedes</dt>
        <dd>{doc.supersedes_doc ?? '—'}</dd>
      </dl>
      <pre>{doc.body}</pre>
    </>
  )
}
