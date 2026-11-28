import { useState } from 'react'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'

// TODO(graph explorer): force-directed layout. Scaffold lists nodes/edges as
// data so the API contract is testable before the visual layer lands.
export function GraphScreen() {
  const { viewerRole } = useRole()
  const [projectId, setProjectId] = useState('P001')
  const [data, setData] = useState<{ nodes: unknown[]; edges: unknown[] } | null>(null)

  const load = () => {
    api.graph(projectId, viewerRole).then(setData).catch(() => setData(null))
  }

  return (
    <>
      <h1>Graph explorer</h1>
      <input value={projectId} onChange={(e) => setProjectId(e.target.value)} />
      <button onClick={load}>Load</button>
      {data && (
        <pre>{JSON.stringify(data, null, 2)}</pre>
      )}
    </>
  )
}
