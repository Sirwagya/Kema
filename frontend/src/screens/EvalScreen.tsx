import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import { CitationChip } from '../components/CitationChip'
import type { EvalReport, EvalRunSummary } from '../types'

// Reads like a test report: the 14/14 chip should land in two seconds.
function percentile(sorted: number[], p: number): number {
  if (sorted.length === 0) return 0
  const idx = Math.min(sorted.length - 1, Math.ceil((p / 100) * sorted.length) - 1)
  return sorted[idx]
}

export function EvalScreen() {
  const { viewerRole } = useRole()
  const [report, setReport] = useState<EvalReport | null>(null)
  const [history, setHistory] = useState<EvalRunSummary[]>([])
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const refreshHistory = () => {
    api.evalRuns(viewerRole).then(setHistory).catch(() => setHistory([]))
  }

  useEffect(() => {
    refreshHistory()
  }, [viewerRole])

  const run = async () => {
    setRunning(true)
    setError(null)
    try {
      const res = await api.runEval(viewerRole)
      setReport(res)
      refreshHistory()
    } catch (e) {
      setError(String(e))
    } finally {
      setRunning(false)
    }
  }

  const replay = async (runId: number) => {
    setError(null)
    try {
      setReport(await api.evalRun(runId, viewerRole))
    } catch (e) {
      setError(String(e))
    }
  }

  const latencyStats = report
    ? (() => {
        const lat = report.results.map((r) => r.got.latency_ms).sort((a, b) => a - b)
        return { p50: percentile(lat, 50), p95: percentile(lat, 95) }
      })()
    : null

  return (
    <>
      <h1>Eval Dashboard</h1>
      <div className="toolbar">
        <button type="button" className="primary" onClick={() => void run()} disabled={running}>
          {running ? 'Running 14 queries…' : 'Run all 14 practice queries'}
        </button>
        {report && (
          <span className={`score-chip ${report.passed_count === report.total ? '' : 'partial'}`}>
            Run #{report.run_id}: {report.passed_count}/{report.total} pass
          </span>
        )}
        {latencyStats && (
          <span className="muted">
            latency p50 {latencyStats.p50} ms · p95 {latencyStats.p95} ms
          </span>
        )}
      </div>

      {error && <p className="error">{error}</p>}

      {report && (
        <table>
          <thead>
            <tr>
              <th>Query</th>
              <th>Expected</th>
              <th>Result</th>
              <th>Citations</th>
              <th>Latency</th>
              <th>Notes</th>
            </tr>
          </thead>
          <tbody>
            {report.results.map((r) => (
              <tr key={r.query_id}>
                <td>
                  <strong>{r.query_id}</strong>
                  {r.question && <div className="muted eval-question">{r.question}</div>}
                </td>
                <td>{r.expected}</td>
                <td>
                  <span className={`pill ${r.passed ? 'pill-pass' : 'pill-fail'}`}>
                    {r.passed ? 'PASS' : 'FAIL'}
                  </span>
                </td>
                <td>
                  <div className="chips">
                    {r.got.citations.length > 0
                      ? r.got.citations.map((c) => <CitationChip key={c.id} citation={c} />)
                      : <span className="muted">—</span>}
                  </div>
                </td>
                <td>{r.got.latency_ms} ms</td>
                <td>
                  <div>{r.notes}</div>
                  {r.expected_value && (
                    <div className="muted">
                      expected: {r.expected_value} ({r.expected_doc})
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h2>Past Eval Runs ({history.length})</h2>
      <table>
        <thead>
          <tr>
            <th>Run ID</th>
            <th>Ran At</th>
            <th>Score</th>
            <th>Replay</th>
          </tr>
        </thead>
        <tbody>
          {history.length === 0 ? (
            <tr>
              <td colSpan={4} className="muted">No saved eval runs yet.</td>
            </tr>
          ) : (
            history.map((h) => (
              <tr key={h.run_id}>
                <td>#{h.run_id}</td>
                <td>{h.ran_at.slice(0, 19).replace('T', ' ')}</td>
                <td>{h.passed_count}/{h.total}</td>
                <td>
                  <button type="button" onClick={() => void replay(h.run_id)}>
                    Load report
                  </button>
                </td>
              </tr>
            ))
          )}
        </tbody>
      </table>
    </>
  )
}
