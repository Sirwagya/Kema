// CitationChip is the trust surface: always shows status and visibility, so
// "why is this the right answer" is visible at a glance. Click opens doc detail.

import { Link } from 'react-router-dom'
import type { Citation } from '../types'
import { StatusPill, VisibilityPill } from './Pills'

export function CitationChip({ citation }: { citation: Citation }) {
  const to = citation.kind === 'document' ? `/documents/${citation.id}` : '/library'
  return (
    <Link to={to} className="citation-chip">
      <strong>{citation.id}</strong> {citation.title} <StatusPill status={citation.status} />{' '}
      <VisibilityPill visibility={citation.visibility} />
    </Link>
  )
}
