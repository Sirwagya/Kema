// HERO component: id + title + status pill + visibility pill. Click navigates to
// the document detail. Restricted pill only ever visible to Manager.

import type { DocStatus, Visibility } from '../types'

export function StatusPill({ status }: { status: DocStatus | string | undefined }) {
  if (!status) return null
  return <span className={`pill pill-${status}`}>{status}</span>
}

export function VisibilityPill({ visibility }: { visibility: Visibility | string | undefined }) {
  if (!visibility) return null
  return <span className={`pill pill-${visibility}`}>{visibility}</span>
}
