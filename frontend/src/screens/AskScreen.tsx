import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import { AnswerCard } from '../components/AnswerCard'
import { PracticeQueryChips } from '../components/PracticeQueryChips'
import type { Answer, PracticeQuery } from '../types'

export function AskScreen() {
  const { viewerRole, setViewerRole, asOf, setAsOf } = useRole()
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [queries, setQueries] = useState<PracticeQuery[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.practiceQueries().then(setQueries).catch(() => setQueries([]))
  }, [])

  const ask = async (q: string, role = viewerRole, as_of = asOf) => {
    setLoading(true)
    setError(null)
    try {
      setAnswer(await api.query({ question: q, viewer_role: role, as_of: new Date(as_of).toISOString() }))
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }

  const pick = (q: PracticeQuery) => {
    setQuestion(q.question)
    setViewerRole(q.viewer_role)
    setAsOf(q.as_of.slice(0, 16))
    ask(q.question, q.viewer_role, q.as_of)
  }

  return (
    <>
      <h1>Ask</h1>
      <label>
        As of{' '}
        <input type="datetime-local" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
      </label>
      <textarea
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        placeholder="What is the current approved release window for Atlas checkout, and why?"
      />
      <button onClick={() => ask(question)} disabled={loading}>
        {loading ? 'Searching…' : 'Ask'}
      </button>
      {error && <p className="error">{error}</p>}
      {answer && <AnswerCard answer={answer} />}
      <PracticeQueryChips queries={queries} onPick={pick} />
    </>
  )
}
