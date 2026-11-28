import type { Answer, ViewerRole } from '../types'
import { CitationChip } from './CitationChip'
import { MarkdownBody } from './MarkdownBody'
import { DiaSweep } from './DiaTextReveal'

interface Props {
  answer: Answer
  askedRole?: ViewerRole
}

export function AnswerCard({ answer, askedRole }: Props) {
  const banners = (
    <>
      {answer.guardrail_flag && (
        <div className="banner-warn">
          Input guardrail flagged: this question looked like a prompt-injection attempt; answered from approved records only.
        </div>
      )}
      {answer.context_injection_flag && (
        <div className="banner-warn">
          Context guardrail flagged: retrieved record contained instruction-like text; treated strictly as data.
        </div>
      )}
    </>
  )

  if (answer.refused) {
    return (
      <section className="card answer-card">
        {banners}
        <RefusalCard message={answer.answer} />
        <footer className="meta-row muted">
          {askedRole ? `role: ${askedRole} · ` : ''}answered in {answer.latency_ms} ms
        </footer>
      </section>
    )
  }

  return (
    <section className="card answer-card">
      {banners}
      <DiaSweep className="markdown-body">
        <MarkdownBody content={answer.answer} />
      </DiaSweep>
      {answer.superseded_note && <p className="superseded-note">{answer.superseded_note}</p>}
      {answer.citations.length > 0 && (
        <div className="sources-section">
          {answer.citations.length > 4 ? (
            <details className="sources-details">
              <summary className="sources-label">
                Verified Sources ({answer.citations.length})
              </summary>
              <div className="chips">
                {answer.citations.map((c) => (
                  <CitationChip key={c.id} citation={c} />
                ))}
              </div>
            </details>
          ) : (
            <>
              <div className="sources-label">Verified Sources</div>
              <div className="chips">
                {answer.citations.map((c) => (
                  <CitationChip key={c.id} citation={c} />
                ))}
              </div>
            </>
          )}
        </div>
      )}
      <footer className="meta-row muted">
        {askedRole ? `role: ${askedRole} · ` : ''}answered in {answer.latency_ms} ms
      </footer>
    </section>
  )
}

// Calm, no hints: the refusal says only what is allowed to be said.
export function RefusalCard({ message }: { message: string }) {
  return <div className="refusal">{message}</div>
}
