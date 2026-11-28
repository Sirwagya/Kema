import type { Answer } from '../types'
import { CitationChip } from './CitationChip'

export function AnswerCard({ answer }: { answer: Answer }) {
  if (answer.refused) return <RefusalCard message={answer.answer} />
  return (
    <section>
      <p>{answer.answer}</p>
      {answer.superseded_note && <p className="superseded-note">{answer.superseded_note}</p>}
      {answer.citations.map((c) => (
        <CitationChip key={c.id} citation={c} />
      ))}
      <footer>answered in {answer.latency_ms} ms</footer>
    </section>
  )
}

// Calm, no hints: the refusal says only what is allowed to be said.
export function RefusalCard({ message }: { message: string }) {
  return <section className="refusal">{message}</section>
}
