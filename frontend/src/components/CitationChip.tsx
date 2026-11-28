// CitationChip is the trust surface: always shows status, visibility, and
// document address. Click opens doc detail.

import { Link } from 'react-router-dom'
import type { Citation } from '../types'
import { StatusPill, VisibilityPill } from './Pills'

export function CitationChip({ citation }: { citation: Citation }) {
  const to = citation.url || (citation.kind === 'document' ? `/documents/${citation.id}` : `/library?meeting=${citation.id}`)
  return (
    <Link to={to} className="citation-chip" title={citation.title ? `${citation.id} — ${citation.title}` : citation.id}>
      <strong>{citation.id}</strong>
      <span className="chip-sep">·</span>
      <span>{citation.title}</span>
      {citation.status && <StatusPill status={citation.status} />}
      {citation.visibility === 'Restricted' && <VisibilityPill visibility={citation.visibility} />}
    </Link>
  )
}
