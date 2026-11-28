// Thin client over the backend API. All visibility filtering and RBAC are
// enforced server-side; a Bearer session token is authoritative for the role.

import { clearStoredSession, currentToken, type Session } from '../context/RoleContext'

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

import type {
  Answer,
  ChatThreadDetail,
  ChatThreadSummary,
  ConversationTurn,
  Analytics,
  Doc,
  DocumentAudit,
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
} from '../types'

function authHeaders(headers: Record<string, string> = {}): Record<string, string> {
  const token = currentToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  return headers
}

// An expired session should drop the user back to the login screen.
function handleUnauthorized(res: Response) {
  if (res.status === 401 && currentToken()) {
    clearStoredSession()
    window.location.reload()
  }
}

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
  const res = await fetch(query ? `${API_BASE}${path}?${query}` : `${API_BASE}${path}`, {
    headers: authHeaders(headers),
  })
  handleUnauthorized(res)
  if (!res.ok) throw new Error(`${res.status} ${path}`)
  return res.json() as Promise<T>
}

export const api = {
  login: async (username: string, password: string): Promise<Session> => {
    const res = await fetch(`${API_BASE}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    })
    if (res.status === 401) throw new Error('Invalid username or password.')
    if (res.status === 429) throw new Error('Too many sign-in attempts. Wait a minute and try again.')
    if (!res.ok) {
      throw new Error(`Sign-in failed (server error ${res.status}). Check the backend is running the latest code and schema.`)
    }
    return res.json() as Promise<Session>
  },

  me: async (): Promise<Session> => {
    const res = await fetch(`${API_BASE}/api/auth/me`, { headers: authHeaders() })
    if (!res.ok) throw new Error('not signed in')
    return res.json() as Promise<Session>
  },

  logout: async (): Promise<void> => {
    await fetch(`${API_BASE}/api/auth/logout`, { method: 'POST', headers: authHeaders() }).catch(() => {})
  },
  updateDocument: async (
    docId: string,
    patch: { title?: string; body?: string; status?: string; visibility?: string },
  ): Promise<DocDetail> => {
    const res = await fetch(`${API_BASE}/api/documents/${encodeURIComponent(docId)}`, {
      method: 'PATCH',
      headers: authHeaders({ 'Content-Type': 'application/json', 'X-Viewer-Role': 'Manager' }),
      body: JSON.stringify(patch),
    })
    handleUnauthorized(res)
    if (!res.ok) {
      const detail = await res.json().then((j) => j?.detail).catch(() => null)
      throw new Error(typeof detail === 'string' ? detail : `Could not save (${res.status})`)
    }
    return res.json() as Promise<DocDetail>
  },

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
      headers: authHeaders({
        'Content-Type': 'application/json',
        'X-Viewer-Role': body.viewer_role,
      }),
      body: JSON.stringify(body),
    })
    handleUnauthorized(res)
    if (!res.ok) {
      const detail = await res.text()
      throw new Error(`query failed (${res.status}): ${detail}`)
    }
    return res.json() as Promise<Answer>
  },

  threads: (viewerRole: ViewerRole, q?: string) =>
    get<ChatThreadSummary[]>('/api/threads', { q }, viewerRole),

  createThread: async (viewerRole: ViewerRole, title?: string): Promise<ChatThreadSummary> => {
    const res = await fetch(`${API_BASE}/api/threads`, {
      method: 'POST',
      headers: authHeaders({
        'Content-Type': 'application/json',
        'X-Viewer-Role': viewerRole,
      }),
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
      headers: authHeaders({ 'X-Viewer-Role': viewerRole }),
    })
    if (!res.ok) throw new Error(`delete thread failed: ${res.status}`)
    return res.json() as Promise<{ deleted: string }>
  },

  runEval: async (viewerRole: ViewerRole): Promise<EvalReport> => {
    const res = await fetch(`${API_BASE}/api/eval/run`, {
      method: 'POST',
      headers: authHeaders({ 'X-Viewer-Role': viewerRole }),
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

  analytics: (viewerRole: ViewerRole) => get<Analytics>('/api/admin/analytics', {}, viewerRole),

  documentAudit: (viewerRole: ViewerRole, docId?: string) =>
    docId
      ? get<DocumentAudit[]>(`/api/documents/${encodeURIComponent(docId)}/audit`, {}, viewerRole)
      : get<DocumentAudit[]>('/api/admin/document-audit', {}, viewerRole),

  ingest: async (
    file: File,
    viewerRole: ViewerRole,
  ): Promise<{ job_id: string; status: string }> => {
    const form = new FormData()
    form.append('file', file)
    const res = await fetch(`${API_BASE}/api/ingest/dataset`, {
      method: 'POST',
      headers: authHeaders({ 'X-Viewer-Role': viewerRole }),
      body: form,
    })
    if (!res.ok) throw new Error(`ingest failed: ${res.status}`)
    return res.json() as Promise<{ job_id: string; status: string }>
  },

  ingestJob: (jobId: string, viewerRole: ViewerRole) =>
    get<{ job_id: string; status: string; row_counts?: Record<string, number> | null; error?: string | null }>(
      `/api/ingest/jobs/${jobId}`,
      {},
      viewerRole,
    ),

}
