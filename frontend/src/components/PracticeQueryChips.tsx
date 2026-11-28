import type { PracticeQuery, ViewerRole } from '../types'

interface Props {
  queries: PracticeQuery[]
  onPick: (q: PracticeQuery) => void
  disabled?: boolean
}

export function PracticeQueryChips({ queries, onPick, disabled }: Props) {
  return (
    <div className="chips">
      {queries.map((q) => (
        <button
          key={q.query_id}
          type="button"
          className="chip-btn"
          disabled={disabled}
          onClick={() => onPick(q)}
        >
          {q.question}
        </button>
      ))}
    </div>
  )
}

export type { PracticeQuery, ViewerRole }
