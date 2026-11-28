// TypeScript models mirroring the PS01 dataset exactly (architecture plan section 3).

export type ViewerRole = 'External' | 'Staff' | 'Manager'
export type DocStatus = 'Draft' | 'Approved' | 'Unapproved' | 'Reference'
export type Visibility = 'Internal' | 'Restricted'

export interface Person {
  person_id: string
  name: string
  team: string
  role: 'Manager' | 'Contributor'
}

export interface Project {
  project_id: string
  project: string
}

export interface Doc {
  doc_id: string
  project_id: string
  title: string
  status: DocStatus
  timestamp: string
  author_id: string
  visibility: Visibility
  supersedes_doc: string | null
  body: string
}

export interface Citation {
  id: string
  kind: 'document' | 'meeting'
  title: string
  status?: DocStatus
  visibility: Visibility
}

export interface Answer {
  refused: boolean
  answer: string
  citations: Citation[]
  superseded_note?: string
  latency_ms: number
}

export interface PracticeQuery {
  query_id: string
  project_id: string
  viewer_role: ViewerRole
  question: string
  as_of: string
}

export interface EvalResult {
  query_id: string
  expected: 'ANSWER' | 'REFUSE'
  passed: boolean
  got: Answer
  notes: string
}

export interface EvalReport {
  run_id: number
  ran_at: string
  results: EvalResult[]
  passed_count: number
  total: number
}
