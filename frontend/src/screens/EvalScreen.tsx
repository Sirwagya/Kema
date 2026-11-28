import { useState } from 'react'
import { api } from '../api/client'
import type { EvalReport } from '../types'

// Reads like a test report: the 14/14 chip should land in two seconds.
export function EvalScreen() {
  const [report, setReport] = useState<EvalReport | null>(null)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const run = async () => {
    setRunning(true)
    setError(null)
    try {
      setReport(await api.runEval())
    } catch (e) {
      setError(String(e))
    } finally {
      setRunning(false)
    }
  }

  return (
    <>
      <h1>Eval</h1>
      <button onClick={run} disabled={running}>
        {running ? 'Running…' : 'Run all 14 practice queries'}
      </button>
      {report && (
        <>
          <p className="score-chip">
            {report.passed_count}/{report.total} pass
          </p>
          <table>
            <thead>
              <tr>
                <th>Query</th>
                <th>Expected</th>
                <th>Result</th>
                <th>Notes</th>
              </tr>
            </thead>
            <tbody>
              {report.results.map((r) => (
                <tr key={r.query_id}>
                  <td>{r.query_id}</td>
                  <td>{r.expected}</td>
                  <td>{r.passed ? 'PASS' : 'FAIL'}</td>
                  <td>{r.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      {error && <p className="error">{error}</p>}
    </>
  )
}
