// Fills question + role + as_of from /api/practice-queries when clicked.

import type { PracticeQuery, ViewerRole } from '../types'

interface Props {
  queries: PracticeQuery[]
  onPick: (q: PracticeQuery) => void
}

export function PracticeQueryChips({ queries, onPick }: Props) {
  return (
    <div className="chips">
      {queries.map((q) => (
        <button
          key={q.query_id}
          onClick={() => onPick(q)}
          title={`${q.viewer_role} / ${q.project_id} / as_of ${q.as_of}`}
        >
          {q.query_id}: {q.question}
        </button>
      ))}
    </div>
  )
}

export type { PracticeQuery, ViewerRole }
