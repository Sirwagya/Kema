import { useEffect, useState } from 'react'

// Shining-text thinking state (adapted from preetsuthar17's shimmering text
// pattern, re-done in plain CSS for the grey cinematic palette).
// The stage labels mirror the real backend pipeline order: guardrail screen,
// retrieval over approved records, then LLM composition. Timing is only a
// guide - the final stage holds until the answer actually arrives.
const STAGES: { label: string; holdMs: number }[] = [
  { label: 'Reading your question', holdMs: 1400 },
  { label: 'Searching approved records', holdMs: 3400 },
  { label: 'Composing answer with citations', holdMs: Number.POSITIVE_INFINITY },
]

export default function ThinkingIndicator({ slow }: { slow: boolean }) {
  const [stage, setStage] = useState(0)

  useEffect(() => {
    if (stage >= STAGES.length - 1) return
    const timer = setTimeout(() => setStage((s) => Math.min(s + 1, STAGES.length - 1)), STAGES[stage].holdMs)
    return () => clearTimeout(timer)
  }, [stage])

  const label = slow && stage === STAGES.length - 1
    ? 'Still verifying approved records'
    : STAGES[stage].label

  return (
    <span className="thinking-indicator" aria-live="polite">
      <span className="thinking-spark" aria-hidden="true">✦</span>
      <span key={label} className="shining-text">{label}</span>
    </span>
  )
}
