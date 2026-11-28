// Thin client over the 12-endpoint API. All visibility filtering is server-side;
// the frontend renders only what the API returns.

import type { Answer, Doc, EvalReport, PracticeQuery, ViewerRole } from '../types'

async function get<T>(path: string, params: Record<string, string | undefined>): Promise<T> {
  const qs = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined) qs.set(k, v)
  })
  const res = await fetch(`${path}?${qs}`)
  if (!res.ok) throw new Error(`${res.status} ${path}`)
  return res.json() as Promise<T>
}

export const api = {
  health: () => get<{ status: string; row_counts: Record<string, number>; embedding_coverage: number }>('/api/health', {}),

  projects: (viewerRole: ViewerRole) =>
    get<{ project_id: string; project: string; doc_count: number }[]>('/api/projects', { viewer_role: viewerRole }),

  documents: (viewerRole: ViewerRole, filters: { project_id?: string; status?: string } = {}) =>
    get<Doc[]>('/api/documents', { viewer_role: viewerRole, ...filters }),

  document: (docId: string, viewerRole: ViewerRole) =>
    get<Doc>(`/api/documents/${docId}`, { viewer_role: viewerRole }),

  meetings: (viewerRole: ViewerRole, projectId?: string) =>
    get<unknown[]>('/api/meetings', { viewer_role: viewerRole, project_id: projectId }),

  people: () => get<{ person_id: string; name: string; team: string; role: string }[]>('/api/people', {}),

  practiceQueries: () => get<PracticeQuery[]>('/api/practice-queries', {}),

  graph: (projectId: string, viewerRole: ViewerRole) =>
    get<{ nodes: unknown[]; edges: unknown[] }>(`/api/graph/${projectId}`, { viewer_role: viewerRole }),

  query: async (body: { question: string; viewer_role: ViewerRole; as_of?: string }): Promise<Answer> => {
    const res = await fetch('/api/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (!res.ok) throw new Error(`query failed: ${res.status}`)
    return res.json() as Promise<Answer>
  },

  runEval: async (): Promise<EvalReport> => {
    const res = await fetch('/api/eval/run', { method: 'POST' })
    if (!res.ok) throw new Error(`eval failed: ${res.status}`)
    return res.json() as Promise<EvalReport>
  },

  evalRuns: () => get<unknown[]>('/api/eval/runs', {}),

  ingest: async (file: File): Promise<{ status: string; row_counts: Record<string, number> }> => {
    const form = new FormData()
    form.append('file', file)
    const res = await fetch('/api/ingest/dataset', { method: 'POST', body: form })
    if (!res.ok) throw new Error(`ingest failed: ${res.status}`)
    return res.json() as Promise<{ status: string; row_counts: Record<string, number> }>
  },
}
