import { useEffect, useState } from 'react'
import { api } from '../api/client'

export function AdminScreen() {
  const [health, setHealth] = useState<{ row_counts: Record<string, number>; embedding_coverage: number } | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  const refresh = () => api.health().then(setHealth).catch(() => setHealth(null))
  useEffect(() => {
    refresh()
  }, [])

  const upload = async (file: File) => {
    setMessage('Ingesting…')
    try {
      const res = await api.ingest(file)
      setMessage(`Ingested: ${Object.values(res.row_counts).reduce((a, b) => a + b, 0)} rows`)
      refresh()
    } catch (e) {
      setMessage(String(e))
    }
  }

  return (
    <>
      <h1>Admin</h1>
      <input type="file" accept=".xlsx" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
      {message && <p>{message}</p>}
      {health && (
        <>
          <table>
            <tbody>
              {Object.entries(health.row_counts).map(([table, n]) => (
                <tr key={table}>
                  <td>{table}</td>
                  <td>{n}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p>Embedding coverage: {(health.embedding_coverage * 100).toFixed(1)}%</p>
        </>
      )}
    </>
  )
}
