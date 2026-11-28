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

const KIND_LABELS: Record<GraphNode['kind'], string> = {
  project: 'Project',
  document: 'Documents',
  meeting: 'Meetings',
  task: 'Tasks',
  person: 'People',
  message: 'Messages',
}

// Layered radial layout: project at the center, then rings outward by kind.
const RING_RADIUS: Partial<Record<GraphNode['kind'], number>> = {
  document: 120,
  meeting: 195,
  task: 195,
  person: 265,
  message: 320,
}
const NODE_RADIUS: Record<GraphNode['kind'], number> = {
  project: 26,
  document: 11,
  meeting: 9,
  task: 9,
  person: 9,
  message: 5,
}
const RING_ORDER: Array<Exclude<GraphNode['kind'], 'project'>> = [
  'document',
  'meeting',
  'task',
  'person',
  'message',
]

const CX = 420
const CY = 320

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
  const [hovered, setHovered] = useState<string | null>(null)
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
    const root = visibleNodes.find((n) => n.kind === 'project')
    if (root) map.set(root.id, { node: root, x: CX, y: CY })

    RING_ORDER.forEach((kind, ringIdx) => {
      const nodes = visibleNodes.filter((n) => n.kind === kind)
      if (nodes.length === 0) return
      const r = RING_RADIUS[kind] ?? 200
      // offset each ring so labels don't stack vertically across rings
      const offset = -Math.PI / 2 + ringIdx * 0.42
      nodes.forEach((node, idx) => {
        const angle = (2 * Math.PI * idx) / nodes.length + offset
        map.set(node.id, {
          node,
          x: CX + r * Math.cos(angle),
          y: CY + r * Math.sin(angle),
        })
      })
    })
    return map
  }, [visibleNodes])

  const visibleEdges = useMemo(() => {
    if (!data) return []
    return data.edges.filter((e) => positioned.has(e.src) && positioned.has(e.dst))
  }, [data, positioned])

  const focusId = hovered ?? selected?.id ?? null
  const focusedEdge = (src: string, dst: string) =>
    focusId !== null && (src === focusId || dst === focusId)

  const kindsPresent = RING_ORDER.filter((k) =>
    visibleNodes.some((n) => n.kind === k),
  )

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
            {visibleNodes.length} nodes · {visibleEdges.length} edges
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
            <div>
              <svg viewBox="0 0 840 640" className="graph-canvas">
                {visibleEdges.map((edge, idx) => {
                  const a = positioned.get(edge.src)
                  const b = positioned.get(edge.dst)
                  if (!a || !b) return null
                  const active = focusedEdge(edge.src, edge.dst)
                  const dimmed = focusId !== null && !active
                  return (
                    <line
                      key={`${edge.kind}-${edge.src}-${edge.dst}-${idx}`}
                      x1={a.x}
                      y1={a.y}
                      x2={b.x}
                      y2={b.y}
                      className={`graph-edge${active ? ' active' : ''}${dimmed ? ' dimmed' : ''}`}
                      strokeWidth={edge.kind === 'belongs_to' ? 1 : 1.6}
                    />
                  )
                })}
                {Array.from(positioned.values()).map(({ node, x, y }) => {
                  const isSelected = selected?.id === node.id
                  const isFocus = focusId === node.id
                  const dimmed =
                    focusId !== null &&
                    !isFocus &&
                    !visibleEdges.some(
                      (e) =>
                        focusedEdge(e.src, e.dst) &&
                        (e.src === node.id || e.dst === node.id),
                    )
                  const radius = NODE_RADIUS[node.kind]
                  return (
                    <g
                      key={node.id}
                      className={`graph-node${dimmed ? ' dimmed' : ''}`}
                      style={{ cursor: 'pointer' }}
                      onClick={() => setSelected(node)}
                      onMouseEnter={() => setHovered(node.id)}
                      onMouseLeave={() => setHovered(null)}
                    >
                      <circle
                        cx={x}
                        cy={y}
                        r={radius}
                        fill={NODE_COLORS[node.kind]}
                        stroke={isSelected ? '#ffffff' : isFocus ? '#e8eaee' : '#14161a'}
                        strokeWidth={isSelected || isFocus ? 2.5 : 1.5}
                      />
                      {node.kind === 'project' ? (
                        <text x={x} y={y + 4} textAnchor="middle" className="graph-label center">
                          {node.id}
                        </text>
                      ) : (
                        node.kind !== 'message' && (
                          <text
                            x={x}
                            y={y + radius + 13}
                            textAnchor="middle"
                            className="graph-label"
                          >
                            {node.id}
                          </text>
                        )
                      )}
                    </g>
                  )
                })}
              </svg>
              <div className="graph-legend">
                <span className="graph-legend-item">
                  <i style={{ background: NODE_COLORS.project }} /> {KIND_LABELS.project}
                </span>
                {kindsPresent.map((k) => (
                  <span key={k} className="graph-legend-item">
                    <i style={{ background: NODE_COLORS[k] }} /> {KIND_LABELS[k]}
                  </span>
                ))}
              </div>
            </div>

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
