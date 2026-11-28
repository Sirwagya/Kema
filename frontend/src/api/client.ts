// Thin client over the backend API. All visibility filtering and RBAC are
// enforced server-side via X-Viewer-Role and Postgres RLS.

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

import type {
  AccessRequestAdmin,
  AccessRequestEmployee,
  AdminDocAccess,
  Answer,
  ChatThreadDetail,
  ChatThreadSummary,
  ConversationTurn,
  Doc,
  DocCreateInput,
  DocDetail,
  EvalReport,
  EvalRunSummary,
  GraphData,
  GuardrailLogEntry,
  Meeting,
  Person,
  PracticeQuery,
  ProjectSummary,
  ViewerRole,
  Visibility,
} from '../types'

async function get<T>(
  path: string,
  params: Record<string, string | undefined>,
  viewerRole?: ViewerRole,
): Promise<T> {
  const qs = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== '') qs.set(k, v)
  })
  const query = qs.toString()
  const headers: Record<string, string> = {}
  if (viewerRole) headers['X-Viewer-Role'] = viewerRole
  const res = await fetch(query ? `${API_BASE}${path}?${query}` : `${API_BASE}${path}`, { headers })
  if (!res.ok) throw new Error(`${res.status} ${path}`)
  return res.json() as Promise<T>
}

export const api = {
  health: () =>
    get<{ status: string; row_counts: Record<string, number>; embedding_coverage: number }>('/api/health', {}),

  projects: (viewerRole: ViewerRole) =>
    get<ProjectSummary[]>('/api/projects', { viewer_role: viewerRole }, viewerRole),

  documents: (
    viewerRole: ViewerRole,
    filters: { project_id?: string; status?: string; visibility?: string; q?: string } = {},
  ) => get<Doc[]>('/api/documents', { viewer_role: viewerRole, ...filters }, viewerRole),

  document: (docId: string, viewerRole: ViewerRole) =>
    get<DocDetail>(`/api/documents/${docId}`, { viewer_role: viewerRole }, viewerRole),

  createDocument: async (body: DocCreateInput, viewerRole: ViewerRole): Promise<Doc> => {
    const res = await fetch(`${API_BASE}/api/documents`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Viewer-Role': viewerRole,
      },
      body: JSON.stringify(body),
    })
    if (!res.ok) {
      const detail = await res.text()
      throw new Error(`create document failed (${res.status}): ${detail}`)
    }
    return res.json() as Promise<Doc>
  },

  meetings: (viewerRole: ViewerRole, projectId?: string) =>
    get<Meeting[]>('/api/meetings', { viewer_role: viewerRole, project_id: projectId }, viewerRole),

  people: (viewerRole: ViewerRole = 'Staff') =>
    get<Person[]>('/api/people', { viewer_role: viewerRole }, viewerRole),

  practiceQueries: (viewerRole: ViewerRole = 'Staff') =>
    get<PracticeQuery[]>('/api/practice-queries', { viewer_role: viewerRole }, viewerRole),

  graph: (projectId: string, viewerRole: ViewerRole) =>
    get<GraphData>(`/api/graph/${projectId}`, { viewer_role: viewerRole }, viewerRole),

  query: async (body: {
    question: string
    viewer_role: ViewerRole
    as_of?: string
    thread_id?: string
    history?: ConversationTurn[]
  }): Promise<Answer> => {
    const res = await fetch(`${API_BASE}/api/query`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Viewer-Role': body.viewer_role,
      },
      body: JSON.stringify(body),
    })
    if (!res.ok) {
      const detail = await res.text()
      throw new Error(`query failed (${res.status}): ${detail}`)
    }
    return res.json() as Promise<Answer>
  },

  threads: (viewerRole: ViewerRole) =>
    get<ChatThreadSummary[]>('/api/threads', {}, viewerRole),

  createThread: async (viewerRole: ViewerRole, title?: string): Promise<ChatThreadSummary> => {
    const res = await fetch(`${API_BASE}/api/threads`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Viewer-Role': viewerRole,
      },
      body: JSON.stringify(title ? { title } : {}),
    })
    if (!res.ok) throw new Error(`create thread failed: ${res.status}`)
    return res.json() as Promise<ChatThreadSummary>
  },

  thread: (threadId: string, viewerRole: ViewerRole) =>
    get<ChatThreadDetail>(`/api/threads/${threadId}`, {}, viewerRole),

  deleteThread: async (threadId: string, viewerRole: ViewerRole): Promise<{ deleted: string }> => {
    const res = await fetch(`${API_BASE}/api/threads/${threadId}`, {
      method: 'DELETE',
      headers: { 'X-Viewer-Role': viewerRole },
    })
    if (!res.ok) throw new Error(`delete thread failed: ${res.status}`)
    return res.json() as Promise<{ deleted: string }>
  },

  runEval: async (viewerRole: ViewerRole): Promise<EvalReport> => {
    const res = await fetch(`${API_BASE}/api/eval/run`, {
      method: 'POST',
      headers: { 'X-Viewer-Role': viewerRole },
    })
    if (!res.ok) throw new Error(`eval failed: ${res.status}`)
    return res.json() as Promise<EvalReport>
  },

  evalRuns: (viewerRole: ViewerRole) =>
    get<EvalRunSummary[]>('/api/eval/runs', {}, viewerRole),

  evalRun: (runId: number, viewerRole: ViewerRole) =>
    get<EvalReport>(`/api/eval/runs/${runId}`, {}, viewerRole),

  guardrailLog: (viewerRole: ViewerRole, limit = 50) =>
    get<GuardrailLogEntry[]>('/api/admin/guardrail-log', { limit: String(limit) }, viewerRole),

  ingest: async (
    file: File,
    viewerRole: ViewerRole,
  ): Promise<{ status: string; row_counts: Record<string, number> }> => {
    const form = new FormData()
    form.append('file', file)
    const res = await fetch(`${API_BASE}/api/ingest/dataset`, {
      method: 'POST',
      headers: { 'X-Viewer-Role': viewerRole },
      body: form,
    })
    if (!res.ok) throw new Error(`ingest failed: ${res.status}`)
    return res.json() as Promise<{ status: string; row_counts: Record<string, number> }>
  },

  createAccessRequest: async (
    body: { question: string; reason?: string; thread_id?: string | null },
    viewerRole: ViewerRole,
  ): Promise<AccessRequestEmployee> => {
    const res = await fetch(`${API_BASE}/api/access-requests`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Viewer-Role': viewerRole,
      },
      body: JSON.stringify(body),
    })
    if (!res.ok) throw new Error(`access request failed (${res.status})`)
    return res.json() as Promise<AccessRequestEmployee>
  },

  myAccessRequests: (viewerRole: ViewerRole) =>
    get<AccessRequestEmployee[]>('/api/access-requests', {}, viewerRole),

  adminAccessRequests: (viewerRole: ViewerRole) =>
    get<AccessRequestAdmin[]>('/api/admin/access-requests', {}, viewerRole),

  decideAccessRequest: async (
    requestId: string,
    body: { action: 'approve' | 'deny' | 'revoke'; doc_id?: string | null; decision_note?: string },
    viewerRole: ViewerRole,
  ): Promise<AccessRequestAdmin> => {
    const res = await fetch(`${API_BASE}/api/admin/access-requests/${requestId}/decide`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Viewer-Role': viewerRole,
      },
      body: JSON.stringify(body),
    })
    if (!res.ok) {
      const detail = await res.text()
      throw new Error(`decision failed (${res.status}): ${detail}`)
    }
    return res.json() as Promise<AccessRequestAdmin>
  },

  adminDocsAccess: (
    viewerRole: ViewerRole,
    filters: { project_id?: string; visibility?: string; q?: string } = {},
  ) => get<AdminDocAccess[]>('/api/admin/documents-access', filters, viewerRole),

  updateDocAccess: async (
    docId: string,
    body: { visibility?: Visibility; grant_roles?: ViewerRole[] },
    viewerRole: ViewerRole,
  ): Promise<AdminDocAccess> => {
    const res = await fetch(`${API_BASE}/api/admin/documents/${docId}/access`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        'X-Viewer-Role': viewerRole,
      },
      body: JSON.stringify(body),
    })
    if (!res.ok) {
      const detail = await res.text()
      throw new Error(`update access failed (${res.status}): ${detail}`)
    }
    return res.json() as Promise<AdminDocAccess>
  },
}
