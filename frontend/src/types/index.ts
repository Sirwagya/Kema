// TypeScript models mirroring the backend schemas.

export type ViewerRole = 'External' | 'Staff' | 'Manager'
export type DocStatus = 'Draft' | 'Approved' | 'Unapproved' | 'Reference'
export type Visibility = 'Internal' | 'Restricted'

export interface Person {
  person_id: string
  name: string | null
  team: string | null
  role: 'Manager' | 'Contributor' | string | null
}

export interface ProjectSummary {
  project_id: string
  project: string | null
  doc_count: number
}

export interface Doc {
  doc_id: string
  project_id: string | null
  title: string | null
  status: DocStatus | string | null
  timestamp: string
  author_id: string | null
  visibility: Visibility | string | null
  supersedes_doc: string | null
  body: string | null
}

export interface Task {
  task_id: string
  project_id: string | null
  owner_id: string | null
  title: string | null
  status: string | null
  due_date: string | null
  source_doc: string | null
  visibility: Visibility | string | null
}

export interface Meeting {
  meeting_id: string
  project_id: string | null
  timestamp: string
  chair_id: string | null
  visibility: Visibility | string | null
  transcript_excerpt: string | null
}

export interface DocDetail extends Doc {
  author: Person | null
  chain: Doc[]
  is_superseded: boolean
  superseded_by: string[]
  project_documents: Doc[]
  related_tasks: Task[]
  meeting: Meeting | null
}

export interface Citation {
  id: string
  kind: 'document' | 'meeting'
  title: string
  status?: DocStatus | null
  visibility: Visibility
  author_id?: string | null
  chair_id?: string | null
  timestamp?: string | null
  url?: string | null
}

export interface ConversationTurn {
  role: 'user' | 'assistant'
  content: string
  cited_ids?: string[]
}

export interface Answer {
  refused: boolean
  answer: string
  citations: Citation[]
  superseded_note?: string | null
  guardrail_flag?: boolean
  context_injection_flag?: boolean
  latency_ms: number
  thread_id?: string | null
}

export interface ChatThreadSummary {
  thread_id: string
  viewer_role: ViewerRole
  title: string
  message_count: number
  created_at: string
  updated_at: string
}

export interface ChatMessage {
  msg_id: number
  thread_id: string
  sender: 'user' | 'assistant'
  content: string
  as_of?: string | null
  refused: boolean
  citations: Citation[]
  superseded_note?: string | null
  guardrail_flag: boolean
  context_injection_flag: boolean
  latency_ms?: number | null
  created_at: string
}

export interface ChatThreadDetail extends ChatThreadSummary {
  messages: ChatMessage[]
}

export interface PracticeQuery {
  query_id: string
  project_id: string | null
  viewer_role: ViewerRole
  question: string
  as_of: string
}

export interface EvalResult {
  query_id: string
  question?: string
  expected: 'ANSWER' | 'REFUSE'
  passed: boolean
  got: Answer
  notes: string
  expected_doc?: string | null
  expected_meeting?: string | null
  expected_value?: string | null
  expected_reason?: string | null
  checks?: Record<string, boolean> | null
}

export interface EvalReport {
  run_id: number
  ran_at: string
  results: EvalResult[]
  passed_count: number
  total: number
}

export interface EvalRunSummary {
  run_id: number
  ran_at: string
  passed_count: number
  total: number
}

export interface GraphNode {
  kind: 'project' | 'document' | 'message' | 'task' | 'meeting' | 'person'
  id: string
  label: string | null
  status?: string | null
  visibility?: string | null
  role?: string | null
  team?: string | null
  timestamp?: string | null
  author_id?: string | null
  owner_id?: string | null
  chair_id?: string | null
  source_doc?: string | null
  due_date?: string | null
  transcript_excerpt?: string | null
}

export interface GraphEdge {
  kind: string
  src: string
  dst: string
}

export interface GraphData {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

export interface GuardrailLogEntry {
  query_id: number
  question: string
  viewer_role: string
  as_of: string
  refused: boolean
  flagged_input: boolean
  flagged_context: boolean
  answer: string | null
  cited_ids: string[] | null
  latency_ms: number | null
  created_at: string | null
}

export interface DocumentAudit {
  audit_id: number
  doc_id: string
  actor: string
  actor_role: string
  changes: Record<string, { from?: string | null; to?: string | null; from_chars?: number; to_chars?: number }>
  created_at: string
}

export interface Analytics {
  total_queries: number
  last_24h: number
  refusal_rate: number
  flagged_rate: number
  p50_latency_ms: number | null
  p95_latency_ms: number | null
  by_role: Record<string, number>
  per_day: { day: string; count: number; refused: number }[]
  top_cited: { doc_id: string; count: number }[]
}
