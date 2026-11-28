import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useRole } from '../context/RoleContext'
import type { GraphData, GraphNode, ProjectSummary } from '../types'

const NODE_COLORS: Record<GraphNode['kind'], string> = {
  project: '#4c8ee6',
  document: '#4fb97a',
  meeting: '#d49a3a',
  task: '#9f7be0',
  person: '#5ab8c9',
  message: '#6e7681',
}

interface PositionedNode {
  node: GraphNode
  x: number
  y: number
}

export function GraphScreen() {
  const { viewerRole } = useRole()
  const [projects, setProjects] = useState<ProjectSummary[]>([])
  const [projectId, setProjectId] = useState('P001')
  const [data, setData] = useState<GraphData | null>(null)
  const [selected, setSelected] = useState<GraphNode | null>(null)
  const [showMessages, setShowMessages] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = (pid: string = projectId) => {
    setError(null)
    setSelected(null)
    api
      .graph(pid.trim(), viewerRole)
      .then(setData)
      .catch((e) => {
        setData(null)
        setError(String(e))
      })
  }

  useEffect(() => {
    api.projects(viewerRole).then(setProjects).catch(() => setProjects([]))
  }, [viewerRole])

  useEffect(() => {
    load(projectId)
  }, [viewerRole, projectId])

  const visibleNodes = useMemo(() => {
    if (!data) return []
    return showMessages ? data.nodes : data.nodes.filter((n) => n.kind !== 'message')
  }, [data, showMessages])

  const positioned = useMemo(() => {
    const map = new Map<string, PositionedNode>()
    const cx = 360
    const cy = 240
    const root = visibleNodes.find((n) => n.kind === 'project')
    if (root) map.set(root.id, { node: root, x: cx, y: cy })

    const others = visibleNodes.filter((n) => n.kind !== 'project')
    const r = 175
    others.forEach((node, idx) => {
      const angle = (2 * Math.PI * idx) / Math.max(others.length, 1) - Math.PI / 2
      map.set(node.id, {
        node,
        x: cx + r * Math.cos(angle),
        y: cy + r * Math.sin(angle),
      })
    })
    return map
  }, [visibleNodes])

  const visibleEdges = useMemo(() => {
    if (!data) return []
    return data.edges.filter((e) => positioned.has(e.src) && positioned.has(e.dst))
  }, [data, positioned])

  return (
    <>
      <h1>Graph Explorer</h1>
      <div className="toolbar">
        <select
          value={projects.some((p) => p.project_id === projectId) ? projectId : ''}
          onChange={(e) => {
            if (e.target.value) setProjectId(e.target.value)
          }}
        >
          <option value="">Pick visible project…</option>
          {projects.map((p) => (
            <option key={p.project_id} value={p.project_id}>
              {p.project_id} — {p.project}
            </option>
          ))}
        </select>
        <input
          value={projectId}
          onChange={(e) => setProjectId(e.target.value.toUpperCase())}
          placeholder="e.g. P001 or P005"
          style={{ width: 110 }}
        />
        <button type="button" className="primary" onClick={() => load(projectId)}>
          Load
        </button>
        <label className="muted">
          <input
            type="checkbox"
            checked={showMessages}
            onChange={(e) => setShowMessages(e.target.checked)}
          />{' '}
          Show messages
        </label>
        {data && (
          <span className="muted">
            {data.nodes.length} nodes · {data.edges.length} edges
          </span>
        )}
      </div>

      {error && <p className="error">{error}</p>}

      {data && data.nodes.length === 0 ? (
        <div className="card refusal">
          No accessible graph nodes for project <strong>{projectId}</strong> with role{' '}
          <strong>{viewerRole}</strong>.
        </div>
      ) : (
        data && (
          <div className="graph-layout">
            <svg viewBox="0 0 720 480" className="graph-canvas">
              {visibleEdges.map((edge, idx) => {
                const a = positioned.get(edge.src)
                const b = positioned.get(edge.dst)
                if (!a || !b) return null
                return (
                  <line
                    key={`${edge.kind}-${edge.src}-${edge.dst}-${idx}`}
                    x1={a.x}
                    y1={a.y}
                    x2={b.x}
                    y2={b.y}
                    stroke="#363d4a"
                    strokeWidth={edge.kind === 'belongs_to' ? 1 : 1.8}
                  />
                )
              })}
              {Array.from(positioned.values()).map(({ node, x, y }) => {
                const isSelected = selected?.id === node.id
                const radius = node.kind === 'project' ? 20 : node.kind === 'message' ? 7 : 12
                return (
                  <g
                    key={node.id}
                    style={{ cursor: 'pointer' }}
                    onClick={() => setSelected(node)}
                  >
                    <circle
                      cx={x}
                      cy={y}
                      r={radius}
                      fill={NODE_COLORS[node.kind]}
                      stroke={isSelected ? '#ffffff' : '#14161a'}
                      strokeWidth={isSelected ? 2.5 : 1.5}
                    />
                    <text
                      x={x}
                      y={y + radius + 12}
                      textAnchor="middle"
                      fill="#cfd3da"
                      fontSize="10"
                    >
                      {node.id}
                    </text>
                  </g>
                )
              })}
            </svg>

            <aside className="card" style={{ marginTop: 0 }}>
              <strong>{selected ? `${selected.kind}: ${selected.id}` : 'Node Drawer'}</strong>
              {!selected ? (
                <p className="muted">Click any node in the graph to inspect its metadata and edges.</p>
              ) : (
                <div className="stack" style={{ marginTop: '0.6rem' }}>
                  <div>Label: {selected.label ?? '—'}</div>
                  {selected.status && <div>Status: {selected.status}</div>}
                  {selected.visibility && <div>Visibility: {selected.visibility}</div>}
                  {selected.role && <div>Role: {selected.role} ({selected.team ?? ''})</div>}
                  {selected.timestamp && <div className="muted">{selected.timestamp}</div>}
                  {selected.transcript_excerpt && <p style={{ margin: 0 }}>{selected.transcript_excerpt}</p>}
                  {selected.kind === 'document' && (
                    <Link to={`/documents/${selected.id}`}>Open document detail →</Link>
                  )}
                  <div className="muted">
                    Connected edges:{' '}
                    {data.edges
                      .filter((e) => e.src === selected.id || e.dst === selected.id)
                      .map((e) => `${e.src} —${e.kind}→ ${e.dst}`)
                      .join(' · ') || 'none'}
                  </div>
                </div>
              )}
            </aside>
          </div>
        )
      )}
    </>
  )
}
