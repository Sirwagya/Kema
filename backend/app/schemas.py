"""API schemas (architecture plan section 3: TypeScript models, mirrored here)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ViewerRole = Literal["External", "Staff", "Manager"]
DocStatus = Literal["Draft", "Approved", "Unapproved", "Reference"]
Visibility = Literal["Internal", "Restricted"]


class ConversationTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=8000)
    cited_ids: list[str] = Field(default_factory=list, max_length=25)


class QueryRequest(BaseModel):
    question: str = Field(..., max_length=4000)
    viewer_role: ViewerRole = "External"
    as_of: datetime | None = None  # defaults to now server-side; inclusive comparisons
    thread_id: str | None = Field(default=None, max_length=64)
    history: list[ConversationTurn] = Field(default_factory=list, max_length=50)

    @field_validator("question")
    @classmethod
    def question_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("question must not be empty")
        return cleaned


class Citation(BaseModel):
    id: str
    kind: Literal["document", "meeting"]
    title: str
    status: DocStatus | None = None
    visibility: Visibility
    author_id: str | None = None
    chair_id: str | None = None
    timestamp: datetime | None = None
    url: str | None = None


class QueryResponse(BaseModel):
    refused: bool
    answer: str
    citations: list[Citation]
    superseded_note: str | None = None
    guardrail_flag: bool = False
    context_injection_flag: bool = False
    latency_ms: int
    thread_id: str | None = None


class ChatThreadCreateIn(BaseModel):
    title: str | None = None


class ChatThreadSummaryOut(BaseModel):
    thread_id: str
    viewer_role: ViewerRole
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime


class ChatMessageOut(BaseModel):
    msg_id: int
    thread_id: str
    sender: Literal["user", "assistant"]
    content: str
    as_of: datetime | None = None
    refused: bool = False
    citations: list[Citation] = []
    superseded_note: str | None = None
    guardrail_flag: bool = False
    context_injection_flag: bool = False
    latency_ms: int | None = None
    created_at: datetime


class ChatThreadDetailOut(ChatThreadSummaryOut):
    messages: list[ChatMessageOut] = []


class PracticeQueryOut(BaseModel):
    query_id: str
    project_id: str | None
    viewer_role: ViewerRole
    question: str
    as_of: datetime


class EvalResultOut(BaseModel):
    query_id: str
    question: str = ""
    expected: Literal["ANSWER", "REFUSE"]
    passed: bool
    got: QueryResponse
    notes: str
    expected_doc: str | None = None
    expected_meeting: str | None = None
    expected_value: str | None = None
    expected_reason: str | None = None
    checks: dict[str, bool] | None = None


class EvalReportOut(BaseModel):
    run_id: int
    ran_at: datetime
    results: list[EvalResultOut]
    passed_count: int
    total: int


class ProjectOut(BaseModel):
    project_id: str
    project: str | None
    doc_count: int


class DocumentOut(BaseModel):
    doc_id: str
    project_id: str | None
    title: str | None
    status: str | None
    timestamp: datetime
    author_id: str | None
    visibility: str | None
    supersedes_doc: str | None
    body: str | None


class DocumentUpdate(BaseModel):
    """Manager edit of a document. Only the fields sent are changed."""

    title: str | None = Field(default=None, min_length=1, max_length=300)
    body: str | None = Field(default=None, max_length=200_000)
    status: DocStatus | None = None
    visibility: Visibility | None = None


class DocumentAuditOut(BaseModel):
    audit_id: int
    doc_id: str
    actor: str
    actor_role: str
    changes: dict
    created_at: datetime


class PersonOut(BaseModel):
    person_id: str
    name: str | None
    team: str | None
    role: str | None


class TaskOut(BaseModel):
    task_id: str
    project_id: str | None
    owner_id: str | None
    title: str | None
    status: str | None
    due_date: date | None = None
    source_doc: str | None
    visibility: str | None


class MeetingOut(BaseModel):
    meeting_id: str
    project_id: str | None
    timestamp: datetime
    chair_id: str | None
    visibility: str | None
    transcript_excerpt: str | None


class DocumentDetailOut(DocumentOut):
    """Document detail (FR8): full record + author + supersede chain (both
    directions) + related tasks, project docs, and the project meeting."""

    author: PersonOut | None = None
    # Version lineage: oldest ancestor -> ... -> self -> latest successor.
    chain: list[DocumentOut] = []
    is_superseded: bool = False
    superseded_by: list[str] = []
    project_documents: list[DocumentOut] = []
    related_tasks: list[TaskOut] = []
    meeting: MeetingOut | None = None


class AnalyticsOut(BaseModel):
    total_queries: int
    last_24h: int
    refusal_rate: float
    flagged_rate: float
    p50_latency_ms: float | None
    p95_latency_ms: float | None
    by_role: dict[str, int]
    per_day: list[dict]
    top_cited: list[dict]


class GuardrailLogEntryOut(BaseModel):
    query_id: int
    question: str
    viewer_role: str
    as_of: datetime
    refused: bool
    flagged_input: bool
    flagged_context: bool = False
    answer: str | None
    cited_ids: list[str] | None = None
    latency_ms: int | None
    created_at: datetime | None


class HealthOut(BaseModel):
    status: str
    row_counts: dict[str, int]
    embedding_coverage: float
